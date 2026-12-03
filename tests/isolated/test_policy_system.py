import json
from pathlib import Path
import pytest
from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.local import LocalCluster

@pytest.fixture
def policy_cluster(tmp_path):
    provision(tmp_path/'system',enable_policy_system=True,enable_meta_evaluation=True)
    cluster=LocalCluster(tmp_path/'system')
    try: yield cluster.start()
    finally: cluster.close()


def test_vertical_policy_candidate_independent_holdout_and_lineage(policy_cluster):
    cluster=policy_cluster
    snapshot=cluster.snapshot()
    for gap in ('irrelevant_results','missing_preference'):
        cluster.call('optimizer','feedback',{'loop':'capability','baseline':snapshot,'source':'user','confidence':1,
            'observed':{'failure_type':gap}})
    proposal=cluster.call('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':'policies'})
    candidate=proposal['candidate']
    assert candidate['policy_lineage'] and candidate['plan_digest']
    assert cluster.snapshot()==snapshot
    report=cluster.evaluate(candidate)
    assert report['payload']['accepted']
    cluster.call('optimizer','record',{'candidate':candidate,'report':report})
    stats=cluster.call('optimizer','policy-statistics')
    assert stats['outcomes'][0]['verified']
    assert stats['outcomes'][0]['report_digest']
    approval=cluster.approve(candidate,report)
    deployment=cluster.deploy(candidate,report,approval)
    assert cluster.snapshot()['payload']['capability']==candidate['configuration']
    cluster.call('deployer','rollback',{'id':deployment['id']})
    assert cluster.snapshot()['payload']['capability']==snapshot['payload']['capability']


def test_meta_evaluation_leaves_router_unchanged_and_promotion_off(policy_cluster):
    cluster=policy_cluster
    snapshot=cluster.snapshot()
    result=cluster.call('optimizer','propose',{'loop':'meta','baseline':snapshot,'diff':{'composition':'sequential'}})
    assert result['selection']['active_router_unchanged']
    report=cluster.evaluate(result['candidate'])
    assert report['payload']['accepted'],report
    assert report['payload']['meta_consumption']['matched_budget']==4
    assert cluster.snapshot()==snapshot
    denied=cluster.request('authority','approve',{'candidate':result['candidate'],'report':report})
    assert denied.status_code==403
    assert cluster.snapshot()==snapshot


def test_policy_feature_flag_fails_closed_on_original_roots(cluster):
    snapshot=cluster.snapshot()
    assert cluster.request('optimizer','policies').status_code==403
    assert cluster.request('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':'policies'}).status_code==403
    assert cluster.request('optimizer','propose',{'loop':'meta','baseline':snapshot,'diff':{'width':2}}).status_code==403


def test_prompt_candidate_fails_without_runtime_effect_and_failed_outcome_persists(policy_cluster):
    from copy import deepcopy
    from bounded_rsi.isolated.protocol import Candidate,sha
    from bounded_rsi.policies import PolicyContext
    from bounded_rsi.policies.builtins import default_registry
    cluster=policy_cluster;snapshot=cluster.snapshot()
    configuration=snapshot['payload']['capability']
    context=PolicyContext(configuration=configuration,baseline_digest=sha(configuration))
    proposal=default_registry().get('prompt').propose(context)[0]
    candidate=Candidate(id='prompt-no-effect',loop='capability',baseline=snapshot,
        configuration={**configuration,**proposal.diff},strategy='policies:prompt',
        hypothesis=proposal.hypothesis,root=snapshot['payload']['root']).model_dump()
    report=cluster.evaluate(candidate)
    assert not report['payload']['accepted']
    assert cluster.request('authority','approve',{'candidate':candidate,'report':report}).status_code==403
    assert cluster.snapshot()==snapshot
    import sqlite3,json
    with sqlite3.connect(cluster.path/'evaluator'/'service.db') as db:
        rows=[json.loads(row[0]) for row in db.execute("SELECT body FROM objects WHERE kind='experiment-outcome'")]
    assert rows[0]['state']=='REJECTED' and rows[0]['consumption']['evaluation_units']==2


def test_policy_metadata_cannot_name_unapproved_versions(policy_cluster):
    cluster=policy_cluster;snapshot=cluster.snapshot()
    proposal=cluster.call('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':'policies'})
    candidate=proposal['candidate']
    candidate['policy_lineage'][0]['version']='99.0.0'
    assert cluster.request('evaluator','evaluate',{'candidate':candidate}).status_code==403
    assert cluster.snapshot()==snapshot


def test_meta_cannot_modify_protected_fields_or_raise_external_limits(policy_cluster):
    cluster=policy_cluster;snapshot=cluster.snapshot()
    for patch in ({'approval_required':False},{'max_evaluations':1000},{'width':5},{'experiment_budget':8}):
        response=cluster.request('optimizer','propose',{'loop':'meta','baseline':snapshot,'diff':patch})
        assert response.status_code in (403,422)
    assert cluster.snapshot()==snapshot


def test_explicit_external_meta_promotion_is_signed_and_reversible(tmp_path):
    provision(tmp_path/'meta',enable_policy_system=True,enable_meta_evaluation=True,meta_promotion_enabled=True)
    cluster=LocalCluster(tmp_path/'meta')
    try:
        cluster.start();snapshot=cluster.snapshot()
        candidate=cluster.call('optimizer','propose',{'loop':'meta','baseline':snapshot,'diff':{'composition':'sequential'}})['candidate']
        report=cluster.evaluate(candidate)
        assert report['payload']['accepted']
        assert cluster.snapshot()==snapshot
        assert cluster.request('authority','approve',{'candidate':candidate,'report':report},token=cluster.tokens['optimizer']).status_code==401
        approval=cluster.approve(candidate,report)
        deployment=cluster.deploy(candidate,report,approval)
        assert cluster.snapshot()['payload']['meta']['composition']=='sequential'
        cluster.call('deployer','rollback',{'id':deployment['id']})
        assert cluster.snapshot()['payload']['meta']==snapshot['payload']['meta']
        assert cluster.call('deployer','audit')['valid']
    finally: cluster.close()


def test_bounded_meta_search_proposes_data_without_activation(policy_cluster):
    cluster=policy_cluster;snapshot=cluster.snapshot()
    first=cluster.call('optimizer','propose',{'loop':'meta','baseline':snapshot})
    second=cluster.call('optimizer','propose',{'loop':'meta','baseline':snapshot})
    assert first['candidate']['configuration']!=second['candidate']['configuration']
    assert cluster.snapshot()==snapshot


def test_existing_signed_candidate_shape_remains_valid(cluster):
    candidate=cluster.propose('capability','preferences')
    candidate.pop('policy_lineage',None);candidate.pop('plan_digest',None)
    report=cluster.evaluate(candidate)
    assert report['payload']['accepted']
    approval=cluster.approve(candidate,report)
    cluster.deploy(candidate,report,approval)
    assert cluster.snapshot()['payload']['capability']['strategy']=='preferences'


def test_historical_replay_is_isolated_diagnostic_not_approval_evidence(policy_cluster):
    cluster=policy_cluster;snapshot=cluster.snapshot()
    candidate=cluster.call('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':'policies'})['candidate']
    receipt=cluster.call('evaluator','replay',{'candidate':candidate,'traces':[
        {'execution_id':'old-observable-trace','input':{'genre':'puzzle'}}]})
    assert receipt['domain']=='replay-v1'
    assert not receipt['payload']['authoritative_for_promotion']
    assert receipt['payload']['outputs'][0]['output']['games'][0]=='g3'
    assert cluster.request('authority','approve',{'candidate':candidate,'report':receipt}).status_code==403
    assert cluster.snapshot()==snapshot
