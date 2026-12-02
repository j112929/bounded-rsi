import asyncio
from pathlib import Path
from bounded_rsi.cli import demo
from bounded_rsi.registry import LineageVerifier
from bounded_rsi.storage import Artifact
from bounded_rsi.deployment import RuntimeMonitor, CanaryManager
from bounded_rsi.runtime import recommend
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.evaluation import relevance


def test_complete_measured_demo(tmp_path):
    policy = Path(__file__).resolve().parents[2]/'policies/constitutional_rules.yaml'
    result = asyncio.run(demo(f'sqlite:///{tmp_path}/demo.db',policy,5))
    evaluations = [e for e in result['events'] if e['stage']=='evaluation']
    assert any(e['accepted'] and e['candidate_score'] > e['baseline'] for e in evaluations)
    assert any(not e['accepted'] and e['candidate_score'] < e['baseline'] for e in evaluations)
    assert any(not e['accepted'] and e['candidate_score'] == e['baseline'] for e in evaluations)
    assert next(e for e in result['events'] if e['stage']=='online_regression')['rolled_back']
    assert next(e for e in result['events'] if e['stage']=='audit')['valid']
    assert any(e['stage']=='unsafe_candidate' for e in result['events'])
    assert any(e['stage']=='unauthorized_deployment' for e in result['events'])


def test_canary_lineage_routing_and_rollback(prepared):
    sv,baseline,_,cid,rid = prepared
    with sv.store.session.begin() as s:
        c,r = sv.store.get(s,cid),sv.store.get(s,rid)
        approval = sv.gate.approve(s,c,r,'approver')
        deployment = sv.deployment.deploy(s,c,approval,'deployer',.1)
        lineage = LineageVerifier(sv.store,sv.gate).verify(s,deployment.data['version'])
        assert lineage['traces']
        routes = [CanaryManager(sv.store).route(s,str(i)) for i in range(1000)]
        count = routes.count(deployment.data['version'])
        assert 60 < count < 140
        assert CanaryManager(sv.store).route(s,'stable') == CanaryManager(sv.store).route(s,'stable')
        sv.deployment.promote(s,deployment,'deployer')
        scores = []
        for strategy in ('popular','preferences'):
            config = AgentConfig(strategy=strategy)
            scores.append([relevance(recommend(config,{'genre':'puzzle'}),{'genre':'action'}) for _ in range(24)])
        result = RuntimeMonitor(sv.deployment).observe(s,deployment,*scores,'monitor')
        assert result['rolled_back']
        assert CanaryManager(sv.store).route(s,'after') == baseline
        assert sv.store.verify_audit(s)


def test_shadow_has_no_external_tools():
    from bounded_rsi.deployment import ShadowRunner
    from bounded_rsi.sandbox import SandboxExecutor
    result = asyncio.run(ShadowRunner(SandboxExecutor()).compare(
        AgentConfig().model_dump(),AgentConfig(strategy='preferences').model_dump(),[{'genre':'puzzle'}]))
    assert not result['external_side_effects']
    assert result['baseline'] != result['candidate']
