"""Trusted offline evaluator: matched ceilings, disjoint development/holdout episode IDs."""
from statistics import mean
from bounded_rsi.storage import digest
from bounded_rsi.evaluation import ExperimentComparator
from .models import RouterConfiguration
from .builtins import default_registry
from .engine import PolicyCeilings
from .fixtures import episodes
from .experiments import run_episode
from .meta import MetaPolicyOptimizer


def benchmark(seed=7,count=512,budget=4):
    if not 40<=count<=1024: raise ValueError('40–1024 offline holdout episodes required')
    if not 2<=budget<=8: raise ValueError('matched budget must be between 2 and 8')
    registry=default_registry();ceilings=PolicyCeilings()
    initial=RouterConfiguration()
    development=episodes(seed=seed,count=12)
    holdout=[]
    for offset in range(0,count,64):
        holdout.extend(episodes(seed=seed+10000+offset,count=min(64,count-offset)))
    candidates=MetaPolicyOptimizer(registry,ceilings).bounded_search(initial)
    calibration=[]
    for settings in [initial]+candidates:
        results=[run_episode(e,settings,registry,ceilings,budget) for e in development]
        calibration.append({'settings':settings,'score':mean(r['score'] for r in results),
                            'consumed_units':sum(r['consumed_units'] for r in results)})
    selected=max(calibration,key=lambda row:row['score'])['settings']
    # Include the router search itself; do not hide meta-calibration overhead.
    calibration_units=sum(row['consumed_units'] for row in calibration)+len(candidates)
    calibration_ceiling=len(calibration)*len(development)*budget+len(candidates)
    total_ceiling=calibration_ceiling+count*budget
    configurations={
        'static':(initial,True,False),
        'single_policy':(RouterConfiguration(policy_order=('reflection',),width=1),False,True),
        'adaptive':(initial,False,False),
        'bounded_meta':(selected,False,False),
    }
    metrics={};series={};runs={}
    for name,(settings,static,single) in configurations.items():
        results=[run_episode(e,settings,registry,ceilings,budget,max_rounds=0 if static else 16 if single else 1) for e in holdout]
        scores=[r['score'] for r in results]
        assert all(r['consumed_units']<=budget for r in results)
        series[name]=scores
        runs[name]=results
        overhead=calibration_units if name=='bounded_meta' else 0
        operating=sum(r['consumed_units'] for r in results)
        total=operating+overhead
        assert total<=total_ceiling
        metrics[name]={'calibration_units':overhead,'end_to_end_units':total,'end_to_end_ceiling':total_ceiling,
            'gain_per_total_unit':sum(r['score']-r['baseline_score'] for r in results)/total if total else 0,
            'success_rate':mean(scores),'consumed_units':sum(r['consumed_units'] for r in results),
            'experiments':sum(len(r['trials']) for r in results),'resource_ceiling_per_episode':budget,
            'mean_improvement_elapsed_seconds':mean(r['elapsed_seconds'] for r in results)}
    comparison=ExperimentComparator()
    benefits={'adaptive_vs_single':comparison.compare(series['single_policy'],series['adaptive'],.01),
              'meta_vs_adaptive':comparison.compare(series['adaptive'],series['bounded_meta'],.01)}
    reproducible={'seed':seed,'episodes':count,'budget':budget,'development_digest':digest(development),
        'holdout_digest':digest(holdout),'selected_meta':selected.model_dump(mode='json'),
        'calibration_units':calibration_units,'calibration_ceiling':calibration_ceiling,
        'scores':series,'consumption':{name:[r['consumed_units'] for r in results] for name,results in runs.items()}}
    return {'synthetic':True,'metrics':metrics,'comparisons':benefits,'reproducible':reproducible,
        'result_digest':digest(reproducible),'registry':registry.manifest(),
        'adaptive_rollout_evidence_sufficient':benefits['adaptive_vs_single']['sufficient'],
        'rollout_evidence_sufficient':all(v['sufficient'] for v in benefits.values()) and metrics['bounded_meta']['gain_per_total_unit']>metrics['adaptive']['gain_per_total_unit'],
        'production_promotion_authorized':False,
        'meta_amortized_efficiency_improved':metrics['bounded_meta']['gain_per_total_unit']>metrics['adaptive']['gain_per_total_unit'],
        'limitations':['fixed synthetic task family; disjoint episode IDs are not proof of real generalization',
            'all arms share calibration and per-episode ceilings; actual consumption differs',
            'meta calibration is charged in full; short horizons can have worse end-to-end efficiency',
            'resource units include baseline scoring, declared policy-generation costs and candidate evaluations; not provider dollars',
            'descriptive normal intervals on deterministic synthetic cases','no autonomous activation from benchmark output']}
