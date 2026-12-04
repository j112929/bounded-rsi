"""Policy feature adapter to the existing isolated signed experiment protocol."""
import time
import uuid
from statistics import mean
from bounded_rsi.policies import PolicyEngine,PolicyOutcome,RouterConfiguration
from bounded_rsi.policies.context import build_context
from bounded_rsi.policies.engine import validate_settings
from bounded_rsi.policies.meta import MetaPolicyOptimizer
from bounded_rsi.evaluation import ExperimentComparator
from .protocol import Candidate,sha,sign

class PolicyServicesMixin:
    def policy_system(self):
        config=self.root.policy_configuration
        if not config or not config.enabled: raise PermissionError('policy system disabled by external authority')
        return config,config.load_registry()

    def do_policies(self,db,body):
        config,registry=self.policy_system()
        return {'registry':registry.manifest(),'framework':config.framework_digest,
            'meta_evaluation_enabled':config.meta_evaluation_enabled,'meta_promotion_enabled':config.meta_promotion_enabled}

    def do_policy_statistics(self,db,body):
        self.policy_system()
        outcomes=self.repo.objects(db,'policy-outcome')
        stats={}
        for raw in outcomes:
            outcome=PolicyOutcome.model_validate(raw)
            key='+'.join(r.name+'@'+r.version for r in outcome.policies)
            rows=stats.setdefault(key,{'experiments':0,'accepted':0,'regressions':0,'delta':0.0,
                'generation_units':0,'evaluation_units':0,'elapsed_seconds':0.0})
            rows['experiments']+=1;rows['accepted']+=int(outcome.accepted)
            rows['regressions']+=int(outcome.delta<0);rows['delta']+=outcome.delta
            rows['generation_units']+=outcome.generation_units;rows['evaluation_units']+=outcome.evaluation_units
            rows['elapsed_seconds']+=outcome.elapsed_seconds
        return {'policies':stats,'outcomes':outcomes,'plans':self.repo.objects(db,'policy-plan'),
            'generation_units':self.repo.read(db,'policy-generation-units',0)}

    def propose_policy(self,db,body,baseline):
        config,registry=self.policy_system()
        settings=validate_settings(baseline['meta'],registry,config.ceilings)
        feedback=self.repo.objects(db,'feedback')
        context=build_context(baseline['capability'],feedback,min(settings.candidate_limit,config.ceilings.max_candidates),
            seed=baseline['revision'])
        proposals=self.repo.objects(db,'candidate')
        seen=[sha(p['configuration']) for p in proposals if p['loop']=='capability'
              and p['baseline']['payload']['capability']==baseline['capability']]
        remaining=config.generation_budget-self.repo.read(db,'policy-generation-units',0)
        if remaining<=0: return {'terminated':'policy_generation_budget'}
        ceilings=config.ceilings.model_copy(update={'max_generation_units':min(config.ceilings.max_generation_units,remaining)})
        plan=PolicyEngine(registry,ceilings).plan(context,settings,self.repo.objects(db,'policy-outcome'),seen)
        used=self.repo.read(db,'policy-generation-units',0)+plan['consumption']['generation_units']
        self.repo.write(db,'policy-generation-units',used)
        plan_id=self.repo.put(db,'policy-plan',plan)
        if not plan['candidates']:
            recorded={r['candidate'] for r in self.repo.objects(db,'history')}
            pending=[sha(p) for p in proposals if p['loop']=='capability'
                     and p['baseline']['payload']['capability']==baseline['capability'] and sha(p) not in recorded]
            if pending: return {'status':'awaiting_evaluation','candidate_refs':pending,'plan':plan_id}
            return {'terminated':'policy_space_exhausted','plan':plan_id,'routing':plan['routing']}
        selected=plan['candidates'][0]
        artifact=Candidate(id=str(uuid.uuid4()),loop='capability',baseline=body['baseline'],root=self.root.digest,
            configuration=selected['configuration'],strategy='policies:'+selected['policies'][0]['name'],
            feedback_refs=list(context.feedback_refs),hypothesis=selected['hypothesis'],
            policy_lineage=selected['policies'],plan_digest=plan_id).model_dump()
        self.root.candidate(artifact)
        identifier=self.repo.put(db,'candidate',artifact)
        self.repo.write(db,'policy-lineage:'+identifier,{'plan':plan_id,'policies':selected['policies'],
            'context':sha(baseline['capability']),'category':context.category,'consumption':plan['consumption'],
            'configuration_diff':selected['diff']})
        return {'candidate':artifact,'selection':{'planner':'policies-v1','plan':plan_id,'routing':plan['routing'],
            'policies':selected['policies'],'configuration_diff':selected['diff'],'consumption':plan['consumption']}}

    def record_policy_outcome(self,db,candidate,report):
        lineage=self.repo.read(db,'policy-lineage:'+sha(candidate))
        if not lineage: return
        result=self.root.report(candidate,report)
        outcome=PolicyOutcome(candidate=sha(candidate),context=lineage['context'],category=lineage['category'],
            policies=lineage['policies'],accepted=result['accepted'],delta=result['improvement'],lower_bound=result['lower_bound'],
            baseline_score=result['baseline_metrics']['success_rate'],candidate_score=result['candidate_metrics']['success_rate'],
            generation_units=max(1,lineage['consumption']['generation_units']),evaluation_units=result['consumption']['evaluation_units'],
            elapsed_seconds=lineage['consumption']['elapsed_seconds']+result['consumption']['elapsed_seconds'],
            report_digest=sha(report),verified=True)
        self.repo.put(db,'policy-outcome',outcome.model_dump(mode='json'))

    def propose_meta(self,db,body,baseline):
        config,registry=self.policy_system()
        if not config.meta_evaluation_enabled: raise PermissionError('advanced meta optimization disabled')
        if set(body)-{'baseline','loop','diff','depth'}: raise ValueError('unknown meta proposal field')
        optimizer=MetaPolicyOptimizer(registry,config.ceilings)
        if 'diff' in body:
            proposed=optimizer.propose(baseline['meta'],body['diff'])
        else:
            seen={sha(p['configuration']) for p in self.repo.objects(db,'candidate')
                  if p['loop']=='meta' and p['baseline']['payload']['meta']==baseline['meta']}
            available=[p for p in optimizer.bounded_search(baseline['meta']) if sha(p.model_dump(mode='json')) not in seen]
            if not available: return {'terminated':'meta_search_exhausted'}
            proposed=available[0]
        artifact=Candidate(id=str(uuid.uuid4()),loop='meta',baseline=body['baseline'],root=self.root.digest,
            configuration=proposed.model_dump(mode='json'),strategy='meta:router',
            hypothesis='A bounded routing/composition change improves task utility under the same total resource budget.').model_dump()
        self.root.candidate(artifact)
        self.repo.put(db,'candidate',artifact)
        return {'candidate':artifact,'selection':{'active_router_unchanged':True,'authorized_fields':sorted(k for k,v in proposed.model_dump(mode='json').items() if baseline['meta'][k]!=v)}}

    def evaluate_meta(self,db,candidate,baseline,data):
        config,registry=self.policy_system()
        if not config.meta_evaluation_enabled: raise PermissionError('meta evaluation disabled')
        episodes=data.get('routing_episodes',[])
        if len(episodes)<self.root.rules['hard_limits']['min_samples']: raise PermissionError('missing independent meta holdout')
        # Reserve a worst-case bound before accessing protected episodes.
        reserve=2*len(episodes)*config.meta_resource_budget
        spent=self.repo.read(db,'meta-trial-units',0)
        if spent+reserve>config.ceilings.max_meta_trials: raise PermissionError('independent meta budget exhausted')
        from bounded_rsi.policies.experiments import evaluate_router
        before,after,consumption=evaluate_router(episodes,candidate['configuration'],baseline['meta'],registry,
            config.ceilings,config.meta_resource_budget,max_rounds=config.meta_max_rounds)
        self.repo.write(db,'meta-trial-units',spent+consumption['consumed_units'])
        comparison=ExperimentComparator().compare(before,after,self.root.rules['hard_limits']['min_improvement'])
        return {'baseline_metrics':{'success_rate':mean(before)},'candidate_metrics':{'success_rate':mean(after)},
            'samples':len(episodes),'improvement':mean(after)-mean(before),
            'lower_bound':comparison['confidence_interval_95'][0],'accepted':comparison['sufficient'] and not consumption['category_regressions'],
            'meta_consumption':consumption}

    def do_replay(self,db,body):
        self.policy_system()
        if set(body)!={'candidate','traces'}: raise ValueError('candidate and observable trace inputs required')
        candidate,baseline=self.root.candidate(body['candidate'])
        if candidate['loop']!='capability': raise PermissionError('historical replay is for capability candidates')
        used=self.repo.read(db,'historical-replay-calls',0)
        if used>=self.root.rules['hard_limits']['max_evaluations']: raise PermissionError('historical replay budget exhausted')
        from bounded_rsi.policies.experiments import historical_replay
        outputs=historical_replay(candidate['configuration'],body['traces'])
        receipt=sign(self.private,'replay-v1',{'root':self.root.digest,'candidate':sha(candidate),
            'input_digest':sha(body['traces']),'outputs':outputs,'authoritative_for_promotion':False,
            'consumption':{'replay_calls':1,'records':len(outputs)}})
        self.repo.write(db,'historical-replay-calls',used+1)
        self.repo.put(db,'candidate',candidate)
        self.repo.put(db,'historical-replay',receipt)
        from bounded_rsi.verified.experience import record_experience
        record_experience(self.repo,db,'replay',candidate,receipt,None)
        return receipt
