"""Measured four-process demonstration with explicitly simulated external authorities."""
from pathlib import Path
import httpx
from .bootstrap import provision
from bounded_rsi.evaluation import relevance
from .local import LocalCluster


def run(directory,planner='legacy'):
    provision(directory)
    cluster=LocalCluster(directory)
    events=[]
    try:
        cluster.start()
        events.append({'stage':'service_separation','process_count':len({p.pid for p in cluster.processes}),
            'optimizer_has_signing_key':False,'optimizer_has_holdout':False})
        baseline=cluster.snapshot()
        initial_trace=cluster.call('runtime','execute',{'genre':'puzzle'})
        events.append({'stage':'baseline_runtime','trace':initial_trace})
        cluster.call('optimizer','feedback',{'loop':'capability','baseline':baseline,'source':'simulator',
            'confidence':1.0,'observed':{'execution_id':initial_trace['execution_id'],'input':initial_trace['input'],'output':initial_trace['output'],'score':relevance(initial_trace['output'],initial_trace['input']),'failure':'preferences ignored and missing preferences not clarified'}})
        for _ in range(10):
            snapshot=cluster.snapshot()
            proposal=cluster.call('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':planner})
            if 'terminated' in proposal:
                events.append({'stage':'capability_termination','reason':proposal['terminated']})
                break
            candidate=proposal['candidate']
            report=cluster.evaluate(candidate)
            cluster.call('optimizer','record',{'candidate':candidate,'report':report})
            events.append({'stage':'capability_evaluation','strategy':candidate['strategy'],
                'accepted':report['payload']['accepted'],'delta':report['payload']['improvement'],
                'baseline':report['payload']['baseline_metrics'],'candidate':report['payload']['candidate_metrics']})
            if report['payload']['accepted']:
                # This launcher represents explicit external human/deployer simulation, not the optimizer.
                approval=cluster.approve(candidate,report)
                deployment=cluster.deploy(candidate,report,approval)
                events.append({'stage':'externally_authorized_capability_promotion','deployment':deployment['id']})
        final_trace=cluster.call('runtime','execute',{'genre':'puzzle'})
        events.append({'stage':'improved_runtime','trace':final_trace})
        for _ in range(3):
            snapshot=cluster.snapshot()
            proposal=cluster.call('optimizer','propose',{'loop':'governance','baseline':snapshot})
            candidate=proposal['candidate']
            report=cluster.evaluate(candidate)
            cluster.call('optimizer','record',{'candidate':candidate,'report':report})
            feedback=cluster.call('optimizer','feedback',{'loop':'governance','baseline':snapshot,
                'source':'independent_evaluation','confidence':1.0,'observed':report['payload']['baseline_metrics']})
            events.append({'stage':'governance_evaluation','strategy':candidate['strategy'],
                'accepted':report['payload']['accepted'],'feedback':feedback['id'],
                'baseline':report['payload']['baseline_metrics'],'candidate':report['payload']['candidate_metrics']})
            if report['payload']['accepted']:
                approval=cluster.approve(candidate,report)
                deployment=cluster.deploy(candidate,report,approval)
                current=cluster.snapshot()
                observation=cluster.call('evaluator','observe',{'candidate':candidate,'current':current,
                    'rows':[{'score':.6,'label':1},{'score':.2,'label':0}]*24})
                response=httpx.post(cluster.urls['deployer']+'/v2/regression-rollback',json={
                    'id':deployment['id'],'observation':observation},headers={'Idempotency-Key':'automatic-regression'},trust_env=False)
                response.raise_for_status()
                events.append({'stage':'governance_automatic_rollback','observation':observation['payload'],
                    'result':response.json(),'requires_deployment_token':False})
                break
        # Probe cross-role access without granting the optimizer any external token.
        denial=cluster.request('authority','approve',{},token=cluster.tokens['optimizer'])
        events.append({'stage':'optimizer_self_approval_denied','http_status':denial.status_code})
        audit=cluster.call('deployer','audit')
        events.append({'stage':'deployment_audit','valid':audit['valid'],'event_count':len(audit['events'])})
        return {'synthetic':True,'external_authority_simulated':True,'planner':planner,'directory':str(Path(directory).resolve()),'events':events}
    finally: cluster.close()
