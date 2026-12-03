import pytest
from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.local import LocalCluster

@pytest.fixture
def harness_cluster(tmp_path):
    provision(tmp_path/'harness',enable_harness=True,harness_mode='active')
    cluster=LocalCluster(tmp_path/'harness')
    try: yield cluster.start()
    finally: cluster.close()


def test_registered_harness_policy_two_generations_and_rollback(harness_cluster):
    cluster=harness_cluster
    manifest=cluster.call('optimizer','policies')
    assert any(ref['name']=='harness_optimization' for ref in manifest['registry'])
    initial=cluster.snapshot();deployments=[];calls=[]
    for operator in ('callback_substitution','decision_reuse'):
        for genre in ('action','puzzle','strategy',None): cluster.call('runtime','execute',{'genre':genre} if genre else {})
        traces=cluster.call('runtime','harness-traces')['traces'][-4:]
        snapshot=cluster.snapshot()
        proposal=cluster.call('optimizer','propose',{'loop':'harness','baseline':snapshot,'traces':traces,'operator':operator})
        assert proposal['state']=='VALIDATED'
        candidate=proposal['candidate']
        assert candidate['configuration']['parent_version']==snapshot['payload']['harness']['version']
        report=cluster.evaluate(candidate)
        assert report['payload']['accepted'],report
        calls.append(report['payload']['harness_evaluation']['heldout']['candidate_metrics']['llm_calls'])
        assert cluster.snapshot()==snapshot
        cluster.call('optimizer','record',{'candidate':candidate,'report':report})
        approval=cluster.approve(candidate,report)
        deployment=cluster.deploy(candidate,report,approval);deployments.append(deployment)
    assert calls==[96,48]
    versions=cluster.call('deployer','harness-versions')['versions']
    assert len(versions)==2 and all(v['state']=='ACTIVE' for v in versions)
    for deployment in reversed(deployments): cluster.call('deployer','rollback',{'id':deployment['id']})
    assert cluster.snapshot()['payload']['harness']==initial['payload']['harness']
    assert cluster.call('deployer','harness-metrics')['metrics']
    assert cluster.call('deployer','audit')['valid']


def test_old_roots_cannot_opt_into_harness_by_request(cluster):
    snapshot=cluster.snapshot()
    response=cluster.request('optimizer','propose',{'loop':'harness','baseline':snapshot,'traces':[]})
    assert response.status_code==403
