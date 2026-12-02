"""Bounded strategy selection; never changes policy, permissions or evaluation goals."""
from dataclasses import dataclass
from statistics import mean
from bounded_rsi.storage import Artifact

@dataclass(frozen=True)
class Limits:
    maximum_iterations: int = 10
    maximum_depth: int = 1
    maximum_budget: float = 10
    minimum_improvement: float = .01
    patience: int = 3

class ImprovementHistory:
    def __init__(self, store): self.store = store
    def record(self,s,strategy,report_id,cost=0.0,elapsed=0.0,category='recommendation'):
        report = self.store.get(s,report_id,'EvaluationReport')
        self.store.get(s,strategy,'ImprovementStrategy')
        if cost < 0 or elapsed < 0: raise ValueError('negative resource measurement')
        return self.store.add(s,'ImprovementHistory',{'strategy':strategy,'report':report.id,
            'verified_improvement':report.data['comparison']['improvement'] if report.data['accepted'] else 0,
            'accepted':report.data['accepted'],'regression':report.data['comparison']['improvement']<0,
            'cost':cost,'elapsed':elapsed,'category':category},report.id)
    def summaries(self,s):
        grouped = {}
        for row in s.query(Artifact).filter_by(kind='ImprovementHistory'):
            grouped.setdefault(row.data['strategy'],[]).append(row.data)
        return {key:{'acceptance_rate':mean(x['accepted'] for x in rows),
            'improvement_per_experiment':mean(x['verified_improvement'] for x in rows),
            'improvement_per_dollar':sum(x['verified_improvement'] for x in rows)/sum(x['cost'] for x in rows) if sum(x['cost'] for x in rows)>0 else None,
            'regression_frequency':mean(x['regression'] for x in rows),
            'time_to_improvement':mean(x['elapsed'] for x in rows if x['accepted']) if any(x['accepted'] for x in rows) else None,
            'categories':sorted({x['category'] for x in rows})} for key,rows in grouped.items()}

class OptimizationStrategyRegistry:
    allowed = {'prompt','retrieval','tool_selection','workflow','preference_ranking'}
    def __init__(self,store): self.store = store
    def propose(self,s,name,parameters,actor):
        if name not in self.allowed or set(parameters)-{'priority','candidate_limit'}:
            raise PermissionError('meta strategy cannot modify protected constraints')
        if not 0 <= parameters.get('priority',1) <= 10 or not 1 <= parameters.get('candidate_limit',1) <= 10:
            raise ValueError('strategy parameter outside bounds')
        versions = [r.data['version'] for r in s.query(Artifact).filter_by(kind='ImprovementStrategy') if r.data['name']==name]
        return self.store.add(s,'ImprovementStrategy',{'name':name,'version':max(versions,default=0)+1,
            'parameters':parameters,'proposer':actor},state='PROPOSED')
    # No activation method: strategy changes must be passed through independent evaluation
    # and an external governance authority; local proposals never gain runtime authority.

class ConvergenceMonitor:
    def __init__(self,limits=Limits()): self.limits = limits
    def reason(self,improvements,spent=0.0,depth=0,emergency=False):
        if emergency: return 'emergency'
        if depth > self.limits.maximum_depth: return 'depth_limit'
        if len(improvements) >= self.limits.maximum_iterations: return 'iteration_limit'
        if spent >= self.limits.maximum_budget: return 'budget_limit'
        tail = improvements[-self.limits.patience:]
        if len(tail) >= self.limits.patience and max(tail) < self.limits.minimum_improvement:
            return 'diminishing_returns'
        if len(improvements)>=4 and all(improvements[i]*improvements[i-1] < 0 for i in range(len(improvements)-3,len(improvements))):
            return 'oscillation'
        return None

class ExperimentBudgetOptimizer:
    def allocate(self,summaries,remaining):
        if not 0 <= remaining <= 100: raise ValueError('bounded allocation required')
        ranked = sorted(summaries,key=lambda k:(-summaries[k]['improvement_per_experiment'],k))
        if not ranked: return {}
        allocation = {key:0 for key in ranked}
        for i in range(remaining): allocation[ranked[i % len(ranked)]] += 1
        return allocation

class MetaLearner:
    def __init__(self,store,limits=Limits()):
        self.history,self.monitor = ImprovementHistory(store),ConvergenceMonitor(limits)
    def prioritize(self,s,improvements,spent=0,depth=0,emergency=False):
        reason = self.monitor.reason(improvements,spent,depth,emergency)
        if reason: return {'terminated':reason,'strategies':[]}
        summaries = self.history.summaries(s)
        return {'terminated':None,'strategies':sorted(summaries,key=lambda key:(-summaries[key]['improvement_per_experiment'],key))}
