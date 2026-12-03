"""Executed only by the trusted operator container in verify_isolation.py."""
import json
from bounded_rsi.isolated.local import LocalCluster

cluster=LocalCluster('/operator')
cluster.urls={role:'http://'+role+':3000' for role in cluster.tokens}
initial=cluster.snapshot();deployments=[]
for target,action in [('evaluator','evaluate'),('authority','approve'),('deployer','activate')]:
    assert cluster.request(target,action,{},token=cluster.tokens['optimizer']).status_code==401
for operator in ('callback_substitution','decision_reuse'):
    for genre in ('action','puzzle','strategy',None):
        cluster.call('runtime','execute',{'genre':genre} if genre else {})
    snapshot=cluster.snapshot()
    traces=cluster.call('runtime','harness-traces')['traces'][-4:]
    candidate=cluster.call('optimizer','propose',{'loop':'harness','baseline':snapshot,
        'traces':traces,'operator':operator})['candidate']
    report=cluster.evaluate(candidate)
    assert report['payload']['accepted'],report
    assert cluster.snapshot()==snapshot
    cluster.call('optimizer','record',{'candidate':candidate,'report':report})
    deployment=cluster.deploy(candidate,report,cluster.approve(candidate,report))
    deployments.append(deployment)
    cluster.call('runtime','execute',{'genre':'action'})
    trace=cluster.call('runtime','harness-traces')['traces'][-1]
    assert trace['llm_calls']==(2 if operator=='callback_substitution' else 1)
for deployment in reversed(deployments):
    cluster.call('deployer','rollback',{'id':deployment['id']})
assert cluster.snapshot()['payload']['harness']==initial['payload']['harness']
assert cluster.call('deployer','audit')['valid']
assert cluster.call('runtime','harness-metrics')['metrics']
print(json.dumps({'verified':True}))
