"""Trusted operator-only local launcher. Same-UID processes are not a filesystem sandbox.

Production uses docker-compose.isolated.yml with separate mounts. The optimizer
process receives only its own token and never the launcher's other credentials.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid
import httpx
from .bootstrap import ROLES

class LocalCluster:
    def __init__(self,path):
        self.path=Path(path)
        self.root=json.loads((self.path/'root.json').read_text())
        self.manifest=json.loads((self.path/'manifest.json').read_text())
        self.tokens={r:(self.path/r/'token').read_text() for r in ROLES}
        self.urls={}
        self.processes=[]
        self.environments={}
    def start(self):
        for role in ROLES:
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',0))
                port=listener.getsockname()[1]
            self.urls[role]=f'http://127.0.0.1:{port}'
            env={'PATH':os.environ['PATH'],'PYTHONUNBUFFERED':'1','RSI_SERVICE_ROLE':role,
                'RSI_TRUST_ROOT':str(self.path/'root.json'),'RSI_TRUST_ROOT_DIGEST':self.manifest['root_digest'],
                'RSI_SERVICE_DB':str(self.path/role/'service.db'),'RSI_SERVICE_TOKEN_FILE':str(self.path/role/'token')}
            if role in ('evaluator','authority','deployer'): env['RSI_SIGNING_KEY']=str(self.path/role/'signing.key')
            if role=='evaluator': env['RSI_HOLDOUT_PATH']=str(self.path/role/'holdout.json')
            if role=='deployer': env['RSI_ROUTER_TOKEN_FILE']=str(self.path/'runtime'/'token')
            if role=='runtime': env['RSI_DEPLOYER_URL']=self.urls['deployer']
            self.environments[role]=env
            log=(self.path/role/'process.log').open('wb')
            process=subprocess.Popen([sys.executable,'-m','uvicorn','bounded_rsi.isolated.api:from_env','--factory',
                '--host','127.0.0.1','--port',str(port)],env=env,cwd=self.path/role,stdout=log,stderr=log)
            log.close()
            self.processes.append(process)
            deadline=time.monotonic()+15
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    raise RuntimeError((self.path/role/'process.log').read_text())
                try:
                    if httpx.get(self.urls[role]+'/health',timeout=.2,trust_env=False).status_code==200: break
                except httpx.HTTPError: pass
                time.sleep(.05)
            else: raise RuntimeError('service startup timed out')
        return self
    def close(self):
        for process in self.processes: process.terminate()
        for process in self.processes:
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill();process.wait()
    def request(self,role,action,body=None,token=None,key=None):
        return httpx.post(self.urls[role]+'/v2/'+action,json=body or {},headers={
            'Authorization':'Bearer '+(token or self.tokens[role]),'Idempotency-Key':key or str(uuid.uuid4())},
            timeout=10,trust_env=False)
    def call(self,role,action,body=None,key=None):
        response=self.request(role,action,body,key=key)
        if response.status_code!=200:
            raise RuntimeError(f'{role}/{action} failed: {response.status_code} {response.text}')
        return response.json()
    def snapshot(self): return self.call('deployer','snapshot')
    def propose(self,loop='capability',strategy=None,baseline=None):
        body={'loop':loop,'baseline':baseline or self.snapshot()}
        if strategy: body['strategy']=strategy
        return self.call('optimizer','propose',body)['candidate']
    def evaluate(self,candidate): return self.call('evaluator','evaluate',{'candidate':candidate})
    def approve(self,candidate,report): return self.call('authority','approve',{'candidate':candidate,'report':report})
    def deploy(self,candidate,report,approval):
        body={'candidate':candidate,'report':report,'approval':approval}
        deployment=self.call('deployer','activate',body)
        self.call('deployer','promote',{'id':deployment['id']})
        return deployment
