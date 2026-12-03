import pytest
from bounded_rsi.policies import default_registry,PolicyEngine,PolicyContext,RouterConfiguration,PolicyOutcome,PolicyCeilings
from bounded_rsi.policies.router import ContextualBanditRouter
from bounded_rsi.policies.meta import MetaPolicyOptimizer
from bounded_rsi.policies.experiments import historical_replay
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.storage import digest


def test_contextual_bandit_requires_verified_data_and_two_arms():
    registry=default_registry()
    context=PolicyContext(configuration=AgentConfig(workflow='recommend'),baseline_digest='version',category='mixed')
    settings=RouterConfiguration(mode='bandit',policy_order=('reflection','workflow'),width=1,min_observations=4,exploration=0)
    def outcome(index,name,delta,verified=True,category='mixed'):
        return PolicyOutcome(candidate=str(index),context='old',category=category,policies=[registry.reference(registry.get(name))],
            accepted=delta>0,delta=delta,lower_bound=delta,baseline_score=.25,candidate_score=.75,
            generation_units=1,evaluation_units=1,elapsed_seconds=0,report_digest='report',verified=verified)
    router=ContextualBanditRouter()
    invalid=[outcome(i,'workflow',1,False) for i in range(20)]
    assert router.route(context,registry,settings,invalid)['fallback']
    records=[outcome(i,'workflow' if i%2 else 'reflection',.5 if i%2 else -.1) for i in range(4)]
    result=router.route(context,registry,settings,records)
    assert result['router']=='contextual_bandit' and result['selected']==['workflow']
    assert result==router.route(context,registry,settings,records)
    assert router.route(context.model_copy(update={'category':'ranking'}),registry,settings,records)['fallback']


def test_meta_candidates_are_bounded_data_not_active_mutations():
    registry=default_registry();ceilings=PolicyCeilings()
    active=RouterConfiguration()
    optimizer=MetaPolicyOptimizer(registry,ceilings)
    proposed=optimizer.propose(active,{'composition':'sequential'})
    assert active.composition=='parallel' and proposed.composition=='sequential'
    for patch in ({'approval_required':False},{'max_evaluations':1000},{'width':5},{'policy_order':['unknown']}):
        with pytest.raises((ValueError,PermissionError)): optimizer.propose(active,patch)


def test_historical_replay_does_not_mutate_inputs():
    records=[{'execution_id':'trace','input':{'genre':'puzzle'}}]
    result=historical_replay(AgentConfig(strategy='preferences'),records)
    assert result[0]['output']['games'][0]=='g3'
    assert records==[{'execution_id':'trace','input':{'genre':'puzzle'}}]


def test_composite_outcomes_do_not_get_false_single_policy_credit():
    registry=default_registry()
    ctx=PolicyContext(configuration=AgentConfig(),baseline_digest='b',category='mixed')
    settings=RouterConfiguration(mode='bandit',min_observations=4)
    refs=[registry.reference(registry.get(name)) for name in ('reflection','workflow')]
    record=PolicyOutcome(candidate='x',context='b',category='mixed',policies=refs,accepted=True,
        delta=.5,lower_bound=.4,baseline_score=.25,candidate_score=.75,generation_units=2,evaluation_units=1,
        elapsed_seconds=0,report_digest='signed-report',verified=True)
    assert ContextualBanditRouter().route(ctx,registry,settings,[record]*10)['fallback']
