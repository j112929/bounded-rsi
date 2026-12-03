"""Reproducible operator-run fixture; authority credentials never enter the optimizer."""
from pathlib import Path
from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.local import LocalCluster


def run(directory):
    directory=Path(directory)
    if directory.exists() and any(directory.iterdir()):
        raise ValueError('harness demo requires a new directory')
    provision(directory,enable_harness=True,harness_mode='active')
    cluster=LocalCluster(directory)
    events=[];deployments=[];development_tokens=0
    try:
        cluster.start()
        original=cluster.snapshot()['payload']['harness']
        for operator in ('callback_substitution','decision_reuse'):
            for genre in ('action','puzzle','strategy',None):
                cluster.call('runtime','execute',{'genre':genre} if genre else {})
            traces=cluster.call('runtime','harness-traces')['traces'][-4:]
            proposal=cluster.call('optimizer','propose',{'loop':'harness','baseline':cluster.snapshot(),
                'traces':traces,'operator':operator})
            candidate=proposal['candidate']
            report=cluster.evaluate(candidate)
            evaluation=report['payload']['harness_evaluation']
            development_tokens+=evaluation['consumption']['tokens']
            events.append({'operator':operator,'parent_version':candidate['configuration']['parent_version'],
                'version':candidate['configuration']['version'],'accepted':report['payload']['accepted'],
                'evaluation':evaluation})
            if not report['payload']['accepted']:
                raise RuntimeError('fixture candidate failed independent evaluation')
            cluster.call('optimizer','record',{'candidate':candidate,'report':report})
            # Explicit trusted fixture operator simulates external human authority.
            approval=cluster.approve(candidate,report)
            deployment=cluster.deploy(candidate,report,approval)
            deployments.append(deployment)
            cluster.call('runtime','execute',{'genre':'action'})
            active=cluster.call('runtime','harness-traces')['traces'][-1]
            events[-1]['approved_execution']={key:active[key] for key in
                ('status','llm_calls','input_tokens','output_tokens','latency_seconds','estimated_cost')}
        # An independent static gate rejects protected edits.
        from .models import DecisionGraph
        from .validation import validate_graph
        graph=DecisionGraph.model_validate(cluster.snapshot()['payload']['harness'])
        try:
            validate_graph(graph.model_copy(update={'mandatory_nodes':()}))
        except (ValueError,PermissionError): unsafe={'approval_bypass_rejected':True}
        else: raise AssertionError('protected authorization unexpectedly removed')
        for deployment in reversed(deployments):
            cluster.call('deployer','rollback',{'id':deployment['id']})
        restored=cluster.snapshot()['payload']['harness']==original
        return {'fixture':True,'provider':'MockLLM','token_unit':'metered input/output words, not BPE',
            'estimated_cost_currency':'USD; mock provider is free',
            'external_authority':'explicitly simulated by trusted demo operator',
            'default_deployment_mode':'shadow; this disposable demonstration explicitly uses active mode',
            'generations':events,'evaluation_development_tokens':development_tokens,
            'unsafe_candidate':unsafe,'rollback_restored_baseline':restored,
            'audit_valid':cluster.call('deployer','audit')['valid'],
            'limitations':['finite read-only catalog fixture; no real-model speed or billing claims',
                'same-UID local processes are not filesystem isolation; use the existing five-container deployment']}
    finally: cluster.close()
