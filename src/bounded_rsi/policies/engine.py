import logging
import time
from concurrent.futures import ThreadPoolExecutor
from pydantic import BaseModel,ConfigDict,Field
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.storage import digest
from .models import PolicyContext,PolicyCandidate,PolicyOutcome,RouterConfiguration,PolicyRef,ResourceEstimate
from .router import DeterministicRouter,ContextualBanditRouter

log=logging.getLogger('bounded_rsi.policies')
ALLOWED={'prompt','retrieval_k','strategy','workflow'}

class PolicyCeilings(BaseModel):
    model_config=ConfigDict(extra='forbid',frozen=True)
    max_generation_units: int=Field(default=16,ge=1,le=128)
    max_candidates: int=Field(default=4,ge=1,le=8)
    max_experiments: int=Field(default=4,ge=1,le=8)
    max_width: int=Field(default=4,ge=1,le=4)
    max_depth: int=Field(default=2,ge=1,le=3)
    max_meta_trials: int=Field(default=4096,ge=1,le=16384)


def validate_settings(settings,registry,ceilings):
    settings=RouterConfiguration.model_validate(settings)
    if len(set(settings.policy_order))!=len(settings.policy_order): raise ValueError('duplicate policies')
    for name in settings.policy_order: registry.get(name)
    if (settings.width>ceilings.max_width or settings.candidate_limit>ceilings.max_candidates
        or settings.experiment_budget>ceilings.max_experiments):
        raise PermissionError('router exceeds external ceilings')
    return settings

class PolicyEngine:
    def __init__(self,registry,ceilings=PolicyCeilings()): self.registry,self.ceilings=registry,ceilings
    def _generate(self,name,context,estimate,estimate_error=False):
        started=time.monotonic()
        policy=self.registry.get(name)
        reference=self.registry.reference(policy)
        try:
            if estimate_error: raise ValueError('invalid policy estimate')
            proposals=policy.propose(context.model_copy(deep=True))
            if not isinstance(proposals,list) or len(proposals)>context.max_candidates:
                raise ValueError('policy exceeded declared candidate count')
            checked=[]
            for raw in proposals:
                item=PolicyCandidate.model_validate(raw)
                if item.policy!=reference or item.parent_digest!=context.baseline_digest:
                    raise PermissionError('policy identity or parent mismatch')
                if item.target!=context.target: raise PermissionError('policy target mismatch')
                if item.target=='harness':
                    from bounded_rsi.harness.validation import validate_graph
                    from bounded_rsi.harness.models import HarnessSettings
                    if set(item.diff)!={'graph'} or not context.harness: raise PermissionError('invalid graph proposal')
                    validate_graph(item.diff['graph'],context.harness['graph'],HarnessSettings.model_validate(context.harness['settings']))
                    checked.append(item);continue
                if not item.diff or set(item.diff)-ALLOWED: raise PermissionError('protected policy diff')
                config=AgentConfig.model_validate({**context.configuration.model_dump(mode='json'),**item.diff})
                if config.tools!=context.configuration.tools: raise PermissionError('tool permission modification')
                if config==context.configuration: continue
                checked.append(item)
            return checked,{'policy':reference.model_dump(),'status':'SUCCEEDED','generation_units':estimate.generation_units,
                'elapsed_seconds':time.monotonic()-started}
        except Exception as exc:
            log.warning('policy_generation_failed policy=%s error_type=%s',name,type(exc).__name__)
            return [],{'policy':reference.model_dump(),'status':'FAILED','error_type':type(exc).__name__,
                'generation_units':estimate.generation_units,'elapsed_seconds':time.monotonic()-started}

    def plan(self,context,settings,outcomes=(),seen=()):
        context=PolicyContext.model_validate(context)
        settings=validate_settings(settings,self.registry,self.ceilings)
        outcomes=[PolicyOutcome.model_validate(o) for o in outcomes]
        router=ContextualBanditRouter() if settings.mode=='bandit' else DeterministicRouter()
        decision=router.route(context,self.registry,settings,outcomes)
        selected=decision['selected']
        if context.target=='harness' and settings.composition!='parallel':
            raise PermissionError('graph generations require separate independent gates')
        baseline=context.harness['graph'] if context.target=='harness' else context.configuration.model_dump(mode='json')
        charges=0
        def reserve(name,ctx):
            nonlocal charges
            invalid=False
            try: estimate=ResourceEstimate.model_validate(self.registry.get(name).estimate(ctx.model_copy(deep=True)))
            except Exception:
                estimate=ResourceEstimate();invalid=True
            if charges+estimate.generation_units>self.ceilings.max_generation_units: return None
            charges+=estimate.generation_units
            return (name,estimate,invalid)
        records=[]
        bundles=[]
        def add(items,parents=()):
            for item in items:
                config=item.diff['graph'] if item.target=='harness' else AgentConfig.model_validate({**baseline,**item.diff}).model_dump(mode='json')
                refs=list(parents)+[item.policy]
                bundles.append({'configuration':config,'policies':[r.model_dump() for r in refs],
                    'hypothesis':item.hypothesis,'target':item.target,'diff':item.diff if item.target=='harness' else {k:v for k,v in config.items() if baseline[k]!=v},
                    'steps':tuple(r.name+'@'+r.version for r in refs)})
        if settings.composition=='parallel':
            # Pure independent proposals; deterministic collection order despite execution order.
            reserved=[]
            for name in selected:
                reservation=reserve(name,context)
                if reservation is None: break
                reserved.append(reservation)
            with ThreadPoolExecutor(max_workers=max(1,len(reserved))) as pool:
                jobs=[pool.submit(self._generate,name,context,estimate,invalid) for name,estimate,invalid in reserved]
                for job in jobs:
                    items,record=job.result();records.append(record);add(items)
        else:
            current=context
            chain=[]
            for index,name in enumerate(selected):
                if index>=self.ceilings.max_depth: break
                reservation=reserve(name,current)
                if reservation is None: break
                _,estimate,invalid=reservation
                items,record=self._generate(name,current,estimate,invalid);records.append(record)
                if not items:
                    if settings.composition=='hierarchical': continue
                    break
                first=items[0]
                config=AgentConfig.model_validate({**current.configuration.model_dump(mode='json'),**first.diff})
                chain.append(first.policy)
                patch={k:v for k,v in config.model_dump(mode='json').items() if baseline[k]!=v}
                combined=first.model_copy(update={'parent_digest':context.baseline_digest,'diff':patch})
                add([combined],chain[:-1])
                current=current.model_copy(update={'configuration':config,'baseline_digest':digest(config.model_dump(mode='json'))})
        # Prefer more complete sequential repairs, retain deterministic tie-breaking.
        if settings.composition=='sequential': bundles.reverse()
        unique=[]
        visited=set(seen)
        for item in bundles:
            key=digest(item['configuration'])
            if key in visited or item['configuration']==baseline: continue
            visited.add(key)
            unique.append(item)
            if len(unique)>=settings.candidate_limit: break
        consumption={'generation_units':sum(r['generation_units'] for r in records),
            'elapsed_seconds':sum(r['elapsed_seconds'] for r in records),'policy_calls':len(records)}
        log.info('policy_plan category=%s router=%s candidates=%d units=%d',context.category,decision['router'],len(unique),consumption['generation_units'])
        return {'candidates':unique,'routing':decision,'generation_records':records,'consumption':consumption,
            'context':context.model_dump(mode='json'),'settings':settings.model_dump(mode='json')}
