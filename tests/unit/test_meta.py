import pytest
from bounded_rsi.meta_learning import ConvergenceMonitor, Limits, OptimizationStrategyRegistry, MetaLearner, ImprovementHistory
from bounded_rsi.governance.optimization import GovernanceOptimizer

@pytest.mark.parametrize('values,kwargs,expected',[
    ([0,0,0],{},'diminishing_returns'),([.1,-.1,.1,-.1],{},'oscillation'),
    ([],{'spent':10},'budget_limit'),([],{'depth':2},'depth_limit'),([] ,{'emergency':True},'emergency'),
    ([1]*10,{},'iteration_limit')])
def test_bounded_termination(values,kwargs,expected):
    assert ConvergenceMonitor().reason(values,**kwargs)==expected


def test_strategy_scoring_uses_verified_reports(prepared):
    sv,_,_,_,rid = prepared
    with sv.store.session.begin() as s:
        registry = OptimizationStrategyRegistry(sv.store)
        strategy = registry.propose(s,'preference_ranking',{'priority':1},'optimizer')
        ImprovementHistory(sv.store).record(s,strategy.id,rid,cost=.1)
        assert MetaLearner(sv.store).prioritize(s,[])['strategies']==[strategy.id]
        assert strategy.state=='PROPOSED'
        with pytest.raises(PermissionError): registry.propose(s,'safety',{'permissions':True},'optimizer')


def test_governance_optional_external_review():
    optimizer = GovernanceOptimizer()
    baseline = optimizer.measure([0,0,1,1],[1,0,1,0])
    better = optimizer.measure([0,0,1,1],[0,0,1,1])
    proposal = optimizer.propose({'suspicion_threshold':.5},'governance-optimizer',{'constraint_version':'external-v1'})
    with pytest.raises(PermissionError): optimizer.review(proposal,'governance-optimizer',baseline,better,0)
    review = optimizer.review(proposal,'external-authority',baseline,better,0)
    assert review['accepted'] and not review['deployable']
    with pytest.raises(PermissionError): optimizer.propose({'approval_required':False},'optimizer',{'constraint_version':'v1'})
