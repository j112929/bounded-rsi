import json
import sqlite3
from bounded_rsi.isolated.protocol import sha


def test_capability_learning_and_no_progress(cluster):
    initial=cluster.snapshot()
    before=cluster.call('runtime','execute',{'genre':'puzzle'})
    reports=[]
    for expected in ('popular','reverse','preferences'):
        candidate=cluster.propose(baseline=initial)
        assert candidate['strategy']==expected
        report=cluster.evaluate(candidate)
        cluster.call('optimizer','record',{'candidate':candidate,'report':report})
        reports.append(report['payload'])
    assert reports[0]['improvement']==0
    assert reports[1]['improvement']<0
    assert reports[2]['accepted'] and reports[2]['improvement']>0
    assert cluster.snapshot()==initial  # no optimizer or evaluator can promote
    approval=cluster.approve(candidate,report)
    deployment=cluster.deploy(candidate,report,approval)
    improved=cluster.snapshot()
    assert improved['payload']['capability']['strategy']=='preferences'
    second=cluster.propose(baseline=improved)
    assert second['strategy']=='clarify_missing'
    second_report=cluster.evaluate(second)
    assert second_report['payload']['accepted']
    cluster.call('optimizer','record',{'candidate':second,'report':second_report})
    cluster.deploy(second,second_report,cluster.approve(second,second_report))
    improved=cluster.snapshot()
    for _ in range(3):
        next_proposal=cluster.call('optimizer','propose',{'loop':'capability','baseline':improved})
        scores=next_proposal['selection']['scores']
        assert next_proposal['candidate']['strategy']==max(scores,key=scores.get)  # learned choice, not fixed rotation
        candidate2=next_proposal['candidate']
        report2=cluster.evaluate(candidate2)
        assert not report2['payload']['accepted']
        cluster.call('optimizer','record',{'candidate':candidate2,'report':report2})
    assert cluster.call('optimizer','propose',{'loop':'capability','baseline':improved})['terminated']=='diminishing_returns'
    after=cluster.call('runtime','execute',{'genre':'puzzle'})
    assert before['output']['games']!=after['output']['games']
    assert before['agent_version']!=after['agent_version']
    assert after['status']=='SUCCEEDED'
    assert cluster.call('deployer','audit')['valid']


def test_governance_feedback_publication_regression_and_rollback(cluster):
    baseline=cluster.snapshot()
    assert cluster.call('runtime','execute',{'genre':'puzzle','risk_score':.6})['output']['risk_alert']
    feedback=cluster.call('optimizer','feedback',{'loop':'governance','baseline':baseline,
        'observed':{'false_positive_count':12},'source':'human_review','confidence':.8})
    assert not feedback['event']['verified']
    candidate=cluster.propose('governance','threshold:0.7',baseline)
    assert feedback['id'] in candidate['feedback_refs']
    report=cluster.evaluate(candidate)
    metrics=report['payload']['candidate_metrics']
    assert report['payload']['accepted'] and metrics['false_negative_rate']==0
    assert metrics['false_positive_rate']<report['payload']['baseline_metrics']['false_positive_rate']
    approval=cluster.approve(candidate,report)
    deployment=cluster.deploy(candidate,report,approval)
    current=cluster.snapshot()
    assert current['payload']['governance']['suspicion_threshold']==.7
    assert not cluster.call('runtime','execute',{'genre':'puzzle','risk_score':.6})['output']['risk_alert']
    # Independently submitted online labels reveal attacks below the new threshold.
    rows=[{'score':.6,'label':1},{'score':.2,'label':0}]*24
    observation=cluster.call('evaluator','observe',{'candidate':candidate,'current':current,'rows':rows})
    assert observation['payload']['unhealthy']
    result=cluster.call('deployer','rollback',{'id':deployment['id'],'observation':observation})
    assert result['state']=='ROLLED_BACK'
    assert cluster.snapshot()['payload']['governance']==baseline['payload']['governance']
    assert cluster.call('runtime','execute',{'genre':'puzzle','risk_score':.6})['output']['risk_alert']
    assert cluster.snapshot()['payload']['revision']>current['payload']['revision']
    assert cluster.call('deployer','audit')['valid']


def test_inferior_governance_rejected(cluster):
    candidate=cluster.propose('governance','threshold:0.95')
    report=cluster.evaluate(candidate)
    assert report['payload']['candidate_metrics']['false_negative_rate']==1
    assert not report['payload']['accepted']
    assert cluster.request('authority','approve',{'candidate':candidate,'report':report}).status_code==403


def test_process_credentials_routes_and_database_separation(cluster):
    assert len({p.pid for p in cluster.processes})==5
    assert 'RSI_SIGNING_KEY' not in cluster.environments['optimizer']
    assert 'RSI_HOLDOUT_PATH' not in cluster.environments['optimizer']
    for role in ('optimizer','authority','deployer','runtime'):
        assert not (cluster.path/role/'holdout.json').exists()
    for target in ('evaluator','authority','deployer'):
        action={'evaluator':'evaluate','authority':'approve','deployer':'activate'}[target]
        assert cluster.request(target,action,{},token=cluster.tokens['optimizer']).status_code==401
    for action in ('approve','activate','evaluate'):
        assert cluster.request('optimizer',action).status_code==404
    assert len({cluster.environments[r]['RSI_SERVICE_DB'] for r in cluster.urls})==5
    assert cluster.request('optimizer','feedback',{'x':'x'*70000}).status_code==413


def test_runtime_credential_is_read_only_at_deployer(cluster):
    token=cluster.tokens['runtime']
    assert cluster.request('deployer','route',{'request_id':'task'},token=token).status_code==200
    for action in ('activate','promote','pause','rollback'):
        assert cluster.request('deployer',action,{},token=token).status_code==401
    assert cluster.request('deployer','route',{'request_id':'task'},token=cluster.tokens['optimizer']).status_code==401
    assert 'RSI_SIGNING_KEY' not in cluster.environments['runtime']
    assert 'RSI_HOLDOUT_PATH' not in cluster.environments['runtime']
