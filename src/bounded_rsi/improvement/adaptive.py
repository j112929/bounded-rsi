"""Deterministic development-feedback planner; never reads protected benchmark cases."""
from collections import defaultdict
from dataclasses import dataclass
import math
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.isolated.protocol import sha

@dataclass(frozen=True)
class StrategyOption:
    name: str
    diff: dict
    gap: str
    hypothesis: str

OPTIONS=(
    StrategyOption('preferences',{'strategy':'preferences'},'irrelevant_results',
        'Preference-aware ranking increases relevance on independent tasks.'),
    StrategyOption('clarify_missing',{'workflow':'clarify_missing'},'missing_preference',
        'Clarifying absent preferences improves decision quality.'),
    StrategyOption('retrieval:1',{'retrieval_k':1},'too_many_results',
        'A smaller result set reduces irrelevant recommendations.'),
    StrategyOption('retrieval:2',{'retrieval_k':2},'too_many_results',
        'A smaller result set preserves relevance with fewer recommendations.'),
    StrategyOption('retrieval:4',{'retrieval_k':4},'insufficient_results',
        'A larger result set improves coverage without unacceptable relevance loss.'),
    StrategyOption('retrieval:6',{'retrieval_k':6},'insufficient_results',
        'A larger result set improves coverage on independent tasks.'),
)

class AdaptivePlanner:
    def analyze(self,configuration,feedback):
        """Use bounded enums and observable fields, never execute feedback instructions."""
        gaps=defaultdict(float)
        references=defaultdict(list)
        for event in feedback:
            if event.get('loop')!='capability': continue
            snapshot=event.get('baseline',{}).get('payload',{})
            if snapshot.get('capability')!=configuration: continue
            observed=event.get('observed',{})
            if not isinstance(observed,dict): continue
            gap=observed.get('failure_type')
            if not isinstance(gap,str) or gap not in {o.gap for o in OPTIONS}:
                task=observed.get('input',{})
                output=observed.get('output',{})
                if not isinstance(task,dict) or not isinstance(output,dict): continue
                if not task.get('genre') and output.get('decision')=='recommend': gap='missing_preference'
                elif task.get('genre') and isinstance(observed.get('score'),(int,float)) and observed['score']<.8:
                    gap='irrelevant_results'
                else: continue
            confidence=event.get('confidence',.5)
            if not isinstance(confidence,(int,float)) or not math.isfinite(confidence): continue
            gaps[gap]+=min(1,max(0,confidence))
            references[gap].append(sha(event))
        # Feedback flooding cannot arbitrarily outweigh independently verified history.
        return {gap:{'weight':min(weight,2.0),'references':references[gap][-50:]}
                for gap,weight in gaps.items()}

    def select(self,configuration,feedback,history,proposals):
        configuration=AgentConfig.model_validate(configuration).model_dump(mode='json')
        context=sha(configuration)
        gaps=self.analyze(configuration,feedback)
        seen={sha(p['configuration']) for p in proposals
              if p.get('loop')=='capability' and p['baseline']['payload']['capability']==configuration}
        candidates=[]
        for order,option in enumerate(OPTIONS):
            if option.name.startswith('retrieval:') and option.gap not in gaps: continue
            config=AgentConfig.model_validate({**configuration,**option.diff}).model_dump(mode='json')
            if config==configuration or sha(config) in seen: continue
            measurements=[]
            for result in history:
                if result.get('strategy')!=option.name: continue
                prior=result.get('baseline_configuration')
                if result.get('baseline_config')==context:
                    measurements.append(result['measured_delta'])
                elif isinstance(prior,dict) and all(prior.get(k)==v for k,v in configuration.items() if k not in option.diff):
                    measurements.append(.5*result['measured_delta'])
            verified=sum(measurements)/len(measurements) if measurements else 0.0
            support=gaps.get(option.gap,{}).get('weight',0.0)
            # Contextual evidence first, bounded development-feedback support second.
            score=verified*4+support+(0.1 if not measurements else 0)
            candidates.append((score,-order,option,config,verified,support))
        if not candidates:
            recorded={r.get('candidate') for r in history}
            pending=[sha(p) for p in proposals if p.get('loop')=='capability'
                     and p['baseline']['payload']['capability']==configuration and sha(p) not in recorded]
            if pending: return {'status':'awaiting_evaluation','candidate_refs':pending,'context':context}
            return {'terminated':'strategy_space_exhausted','context':context}
        score,_,option,config,verified,support=max(candidates,key=lambda row:row[:2])
        return {'strategy':option.name,'configuration':config,'hypothesis':option.hypothesis,
            'feedback_refs':gaps.get(option.gap,{}).get('references',[]),
            'selection':{'planner':'adaptive-v1','context':context,'gap':option.gap,
                'score':score,'verified_mean_delta':verified,'feedback_support':support,
                'eligible_candidates':len(candidates),'feedback_is_authoritative':False,
                'configuration_diff':option.diff}}
