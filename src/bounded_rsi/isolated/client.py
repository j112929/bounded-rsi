"""Optimizer client contains no approval or deployment credentials."""
import uuid
import httpx

class RoleClient:
    def __init__(self,url,token): self.url,self.token=url.rstrip('/'),token
    def call(self,action,body,key=None):
        response=httpx.post(self.url+'/v2/'+action,json=body,headers={
            'Authorization':'Bearer '+self.token,'Idempotency-Key':key or str(uuid.uuid4())},timeout=15,trust_env=False)
        response.raise_for_status()
        return response.json()

class BoundedOptimizer:
    def __init__(self,optimizer): self.optimizer=optimizer
    def propose(self,baseline,loop='capability',planner='adaptive'):
        return self.optimizer.call('propose',{'baseline':baseline,'loop':loop,'planner':planner if loop=='capability' else 'legacy'})
    def learn(self,candidate,report):
        return self.optimizer.call('record',{'candidate':candidate,'report':report})
    # Intentionally no approve/activate methods or authority credentials.
