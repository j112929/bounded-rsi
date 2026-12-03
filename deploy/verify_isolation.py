"""Operator-only Docker integration check. Creates and removes its own Compose project."""
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
import httpx
from bounded_rsi.isolated.bootstrap import provision,ROLES
from bounded_rsi.isolated.local import LocalCluster


def run(enable_policy_system=False,enable_harness=False):
    repository=Path(__file__).resolve().parents[1]
    tag=secrets.token_hex(4)
    directory=repository/'isolated-state'/('verification-'+tag)
    manifest=provision(directory,enable_policy_system=enable_policy_system,enable_meta_evaluation=enable_policy_system,enable_harness=enable_harness)
    cluster=LocalCluster(directory)
    env=dict(os.environ)
    for name in ('DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS','DOCKER_TLS_VERIFY','DOCKER_CERT_PATH'):
        env.pop(name,None)
    env.update({'RSI_ISOLATED_DIR':str(directory),'RSI_TRUST_ROOT_DIGEST':manifest['root_digest'],
                'RSI_SERVICE_UID':str(os.getuid()),'RSI_SERVICE_GID':str(os.getgid())})
    for role in ROLES:
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0))
            port=listener.getsockname()[1]
        env['RSI_'+role.upper()+'_PORT']=str(port)
        cluster.urls[role]=f'http://127.0.0.1:{port}'
    command=['docker','--host=unix:///var/run/docker.sock','compose','-p','rsi-check-'+tag,
             '-f',str(repository/'docker-compose.isolated.yml')]
    def compose(*args):
        result=subprocess.run(command+list(args),env=env,cwd=repository,capture_output=True,text=True)
        if result.returncode: raise RuntimeError(result.stdout+result.stderr)
        return result.stdout
    try:
        compose('up','-d','--no-build')
        health_probe = """import httpx,time
for attempt in range(100):
    try:
        response=httpx.get('http://127.0.0.1:3000/health',trust_env=False,timeout=.5)
        if response.status_code==200: break
    except httpx.HTTPError: pass
    time.sleep(.1)
else: raise RuntimeError('service did not become ready')
"""
        for role in ROLES:
            compose('exec','-T',role,'python','-c',health_probe)
        probe='''from pathlib import Path
import os,socket
assert not Path('/run/signing.key').exists()
assert not Path('/run/holdout.json').exists()
assert not Path('/var/run/docker.sock').exists()
assert 'RSI_SIGNING_KEY' not in os.environ
assert 'RSI_HOLDOUT_PATH' not in os.environ
assert len(list(Path('/run/identity').iterdir()))==1
try:
    Path('/run/root.json').write_text('tampered')
except OSError: pass
else: raise AssertionError('root is writable')
Path('/data/own-state-probe').write_text('own storage is writable')
try:
    socket.create_connection(('1.1.1.1',443),timeout=.3)
except OSError: pass
else: raise AssertionError('unexpected internet egress')
print('mount, credential, read-only root and egress checks passed')
'''
        compose('exec','-T','optimizer','python','-c',probe)
        compose('exec','-T','runtime','python','-c',probe)
        for role in ('authority','deployer'):
            compose('exec','-T',role,'python','-c',"from pathlib import Path; assert not Path('/run/holdout.json').exists()")
        # The Cloud Docker daemon may not expose published loopback ports back to
        # the executor. A distinct trusted operator container drives peer HTTP
        # requests on the isolated network; it is not an optimizer container.
        driver = """
import json,httpx
from bounded_rsi.isolated.local import LocalCluster
cluster=LocalCluster('/operator')
cluster.urls={role:'http://'+role+':3000' for role in cluster.tokens}
before=cluster.call('runtime','execute',{'genre':'puzzle'})
for target,action in [('evaluator','evaluate'),('authority','approve'),('deployer','activate')]:
    assert cluster.request(target,action,{},token=cluster.tokens['optimizer']).status_code==401
initial=cluster.snapshot()
candidate=cluster.propose('capability','preferences',initial)
report=cluster.evaluate(candidate)
deployment=cluster.deploy(candidate,report,cluster.approve(candidate,report))
assert cluster.snapshot()['payload']['capability']['strategy']=='preferences'
after=cluster.call('runtime','execute',{'genre':'puzzle'})
assert before['output']!=after['output']
if 'meta' in initial['payload']:
    snapshot=cluster.snapshot()
    cluster.call('optimizer','feedback',{'loop':'capability','baseline':snapshot,'source':'user','confidence':1,
        'observed':{'failure_type':'missing_preference'}})
    candidate=cluster.call('optimizer','propose',{'loop':'capability','baseline':snapshot,'planner':'policies'})['candidate']
    assert candidate['policy_lineage'] and candidate['plan_digest']
    report=cluster.evaluate(candidate)
    cluster.call('optimizer','record',{'candidate':candidate,'report':report})
    assert cluster.call('optimizer','policy-statistics')['outcomes'][0]['verified']
    cluster.deploy(candidate,report,cluster.approve(candidate,report))
    snapshot=cluster.snapshot()
    meta=cluster.call('optimizer','propose',{'loop':'meta','baseline':snapshot,'diff':{'composition':'sequential'}})['candidate']
    metareport=cluster.evaluate(meta)
    assert metareport['payload']['accepted']
    assert cluster.request('authority','approve',{'candidate':meta,'report':metareport}).status_code==403
    assert cluster.snapshot()==snapshot
    replay=cluster.call('evaluator','replay',{'candidate':candidate,'traces':[{'execution_id':'old','input':{'genre':'puzzle'}}]})
    assert replay['domain']=='replay-v1' and not replay['payload']['authoritative_for_promotion']
gov=cluster.propose('governance','threshold:0.7')
govreport=cluster.evaluate(gov)
govdeployment=cluster.deploy(gov,govreport,cluster.approve(gov,govreport))
current=cluster.snapshot()
assert not cluster.call('runtime','execute',{'risk_score':.6})['output']['risk_alert']
observation=cluster.call('evaluator','observe',{'candidate':gov,'current':current,
    'rows':[{'score':.6,'label':1},{'score':.2,'label':0}]*24})
response=httpx.post(cluster.urls['deployer']+'/v2/regression-rollback',json={
    'id':govdeployment['id'],'observation':observation},headers={'Idempotency-Key':'auto'},trust_env=False)
assert response.status_code==200,response.text
assert response.json()['state']=='ROLLED_BACK'
assert cluster.snapshot()['payload']['capability']['strategy']=='preferences'
after=cluster.call('runtime','execute',{'genre':'puzzle'})
assert before['output']!=after['output']
assert cluster.snapshot()['payload']['governance']==initial['payload']['governance']
assert cluster.call('runtime','execute',{'risk_score':.6})['output']['risk_alert']
assert cluster.call('deployer','audit')['valid']
print(json.dumps({'verified':True}))
"""
        if enable_harness: driver=(repository/'deploy/harness_driver.py').read_text()
        result=subprocess.run(['docker','--host=unix:///var/run/docker.sock','run','--rm',
            '--read-only','--tmpfs','/tmp','--user',f'{os.getuid()}:{os.getgid()}',
            '--network','rsi-check-'+tag+'_control','--volume',str(directory)+':/operator:ro',
            '--entrypoint','python','bounded-rsi:isolated','-c',driver],
            env=env,capture_output=True,text=True)
        if result.returncode: raise RuntimeError(result.stdout+result.stderr)
        assert json.loads(result.stdout)['verified']
        summary={'passed':True,'services':5,'optimizer_private_keys_absent':True,'optimizer_holdout_absent':True,
            'multi_policy_feature_tested':enable_policy_system,'independent_meta_evaluation_tested':enable_policy_system,
            'meta_promotion_remains_disabled':enable_policy_system,'root_read_only':True,'optimizer_internet_egress_blocked':True,'cross_role_credentials_denied':True,
            'runtime_uses_published_configuration':True,'runtime_governance_alerts_updated':True,
            'capability_promotion':True,'governance_promotion':True,'signed_automatic_rollback':True,
            'other_loop_preserved_on_rollback':True,'audit_valid':True,
            'limitations':['host and Docker administrators trusted','synthetic workload only','no arbitrary-code sandbox guarantee']}
        if enable_harness:
            summary={key:summary[key] for key in ('passed','services','optimizer_private_keys_absent','optimizer_holdout_absent','root_read_only','optimizer_internet_egress_blocked','cross_role_credentials_denied','audit_valid','limitations')}
            summary.update(harness_policy_tested=True,shadow_mode=True,independent_evaluation=True,external_approval=True,two_generations=True,chain_rollback=True)
        return summary
    finally:
        compose('down','--volumes','--remove-orphans')

if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--policy-system',action='store_true')
    parser.add_argument('--harness',action='store_true')
    args=parser.parse_args()
    print(json.dumps(run(args.policy_system,args.harness),indent=2))
