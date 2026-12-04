"""Pure simulator experiment/replay machinery owned by the independent evaluator."""
import time
from statistics import mean
from bounded_rsi.runtime import recommend
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.evaluation import relevance
from bounded_rsi.storage import digest
from .models import PolicyContext,RouterConfiguration,ReplayRecord
from .engine import PolicyEngine,validate_settings


def task_score(configuration,rows):
    config=AgentConfig.model_validate(configuration)
    return mean(relevance(recommend(config,row['input']),row['truth']) for row in rows)


def historical_replay(configuration,traces):
    if not 1<=len(traces)<=256: raise ValueError('replay quota exceeded')
    config=AgentConfig.model_validate(configuration)
    records=[ReplayRecord.model_validate(row) for row in traces]
    return [{'execution_id':row.execution_id,'output':recommend(config,row.input)} for row in records]


def run_episode(episode,settings,registry,ceilings,resource_budget=4,*,max_rounds=1):
    """Compare the same episode at the same total generation+evaluation ceiling."""
    if not 1<=resource_budget<=32: raise ValueError('bounded total budget required')
    if type(max_rounds) is not int or not 0<=max_rounds<=16:
        raise ValueError('round limit must be between 0 and 16')
    settings=validate_settings(settings,registry,ceilings)
    configuration=AgentConfig.model_validate(episode['configuration']).model_dump(mode='json')
    started=time.monotonic()
    initial=task_score(configuration,episode['tasks'])
    current=initial
    spent=1  # Baseline scoring is an actual evaluation, including the static arm.
    trials=[]
    seen=set()
    rounds=0
    reason='round_limit'
    while rounds<max_rounds:
        if spent+2>resource_budget:
            reason='resource_budget'
            break
        rounds+=1
        context=PolicyContext(configuration=configuration,baseline_digest=digest(configuration),
            category=episode['category'],gaps=episode['gaps'],max_candidates=min(settings.candidate_limit,ceilings.max_candidates),seed=episode.get('seed',0))
        remaining=min(ceilings.max_generation_units,resource_budget-spent-1)
        bounded=ceilings.model_copy(update={'max_generation_units':remaining})
        plan=PolicyEngine(registry,bounded).plan(context,settings,seen=seen)
        generation=plan['consumption']['generation_units']
        spent+=generation
        if not plan['candidates']:
            reason='no_candidates'
            break
        changed=False
        for item in plan['candidates'][:settings.experiment_budget]:
            if spent+1>resource_budget: break
            key=digest(item['configuration'])
            seen.add(key)
            score=task_score(item['configuration'],episode['tasks'])
            spent+=1
            accepted=score>current+.01
            trials.append({'configuration_digest':key,'score':score,'accepted':accepted,
                'policies':item['policies'],'generation_units':generation,'evaluation_units':1})
            if accepted:
                configuration,current=item['configuration'],score
                changed=True
                break
        if not changed:
            reason='no_improvement'
            break
    return {'baseline_score':initial,'score':current,'consumed_units':spent,'trials':trials,'rounds':rounds,'stop_reason':reason,
            'elapsed_seconds':time.monotonic()-started,'configuration':configuration}


def evaluate_router(episodes,settings,baseline_settings,registry,ceilings,resource_budget=4,*,max_rounds=1):
    if not 1<=len(episodes)<=64: raise ValueError('meta episode quota exceeded')
    before=[];after=[];trials=0;consumption=0;categories={}
    for episode in episodes:
        b=run_episode(episode,baseline_settings,registry,ceilings,resource_budget,max_rounds=max_rounds)
        c=run_episode(episode,settings,registry,ceilings,resource_budget,max_rounds=max_rounds)
        before.append(b['score']);after.append(c['score'])
        rows=categories.setdefault(episode['category'],{'before':[],'after':[]})
        rows['before'].append(b['score']);rows['after'].append(c['score'])
        trials+=len(b['trials'])+len(c['trials'])
        consumption+=b['consumed_units']+c['consumed_units']
    return before,after,{'experiment_trials':trials,'consumed_units':consumption,'matched_budget':resource_budget,'max_rounds':max_rounds,
        'category_regressions':[key for key,rows in categories.items() if mean(rows['after'])<mean(rows['before'])-.05]}
