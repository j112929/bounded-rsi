"""Meta candidates are router data only. No activation, keys, evaluator or root handles."""
from .models import RouterConfiguration
from .engine import validate_settings

AUTHORIZED={'mode','composition','policy_order','width','candidate_limit','experiment_budget','exploration','min_observations'}

class MetaPolicyOptimizer:
    def __init__(self,registry,ceilings): self.registry,self.ceilings=registry,ceilings
    def propose(self,active,patch):
        if not patch or set(patch)-AUTHORIZED: raise PermissionError('meta change outside authorized components')
        current=validate_settings(active,self.registry,self.ceilings)
        candidate=validate_settings({**current.model_dump(mode='json'),**patch},self.registry,self.ceilings)
        if candidate==current: raise ValueError('meta candidate does not change router')
        return candidate
    def bounded_search(self,active):
        current=RouterConfiguration.model_validate(active)
        options=({'composition':'sequential','width':2},{'composition':'hierarchical','width':2},
                 {'mode':'bandit','exploration':.25},{'candidate_limit':1,'experiment_budget':1})
        candidates=[]
        for patch in options:
            try: candidates.append(self.propose(current,patch))
            except (ValueError,PermissionError): continue
        return candidates[:min(4,self.ceilings.max_candidates)]
