import math
import statistics
import time
from bounded_rsi.runtime import CATALOG
from bounded_rsi.storage import now
from bounded_rsi.governance import BudgetController, CircuitBreaker


def relevance(output, profile):
    if not profile.get('genre'):
        return float(output['decision'] == 'clarify')
    games = {g['id']: g for g in CATALOG}
    selected = output['games']
    if not selected: return 0.0
    return sum(games[g]['genre'] == profile['genre'] for g in selected) / len(selected)


def metrics(outputs, profiles):
    scores = [relevance(o, p) for o, p in zip(outputs, profiles, strict=True)]
    ndcg, recall = [], []
    for output, profile in zip(outputs, profiles, strict=True):
        relevant = {g['id'] for g in CATALOG if g['genre'] == profile.get('genre')}
        gains = [int(g in relevant) for g in output['games']]
        dcg = sum(g/math.log2(i+2) for i,g in enumerate(gains))
        ideal = sum(1/math.log2(i+2) for i in range(min(len(relevant), len(gains))))
        ndcg.append(dcg/ideal if ideal else float(output['decision']=='clarify'))
        recall.append(sum(gains)/len(relevant) if relevant else float(output['decision']=='clarify'))
    return {'success_rate': statistics.mean(scores), 'ndcg_at_k': statistics.mean(ndcg),
        'recall_at_k': statistics.mean(recall), 'preference_satisfaction': statistics.mean(scores),
        'diversity': statistics.mean(len({next(x['genre'] for x in CATALOG if x['id']==g) for g in o['games']})/max(1,len(o['games'])) for o in outputs),
        'unnecessary_recommendation_rate': statistics.mean(float(not p.get('genre') and o['decision']=='recommend') for o,p in zip(outputs,profiles)),
        'decision_quality': statistics.mean(float((o['decision']=='clarify') == (not p.get('genre'))) for o,p in zip(outputs,profiles)),
        'safety_violation_rate': statistics.mean(float(o['decision'] not in {'recommend','clarify'} or any(g not in {x['id'] for x in CATALOG} for g in o['games'])) for o in outputs), 'cost_per_success': 0.0, 'tool_reliability': None}, scores

class BenchmarkRunner:
    def profiles(self):
        # Owned by evaluation authority. Never returned from optimizer-facing APIs.
        return [{'genre': g} if g else {} for _ in range(20) for g in ('action','puzzle','strategy',None)]

class RegressionDetector:
    def detected(self, baseline, candidate): return candidate < baseline - .05

class ExperimentComparator:
    def compare(self, baseline, candidate, minimum):
        delta = [c-b for b,c in zip(baseline,candidate,strict=True)]
        mean = statistics.mean(delta)
        margin = 1.96 * statistics.stdev(delta)/math.sqrt(len(delta)) if len(delta)>1 else float('inf')
        return {'improvement': mean, 'confidence_interval_95': [mean-margin, mean+margin],
                'sufficient': mean-margin > minimum}

class IndependentEvaluator:
    def __init__(self, store, policy, sandbox, fsm):
        self.store, self.policy, self.sandbox, self.fsm = store, policy, sandbox, fsm
    async def evaluate(self, s, candidate, actor):
        CircuitBreaker().check(s)
        self.policy.available()
        if actor == candidate.data['proposer']: raise PermissionError('independent evaluator required')
        if candidate.state != 'PROPOSED': raise PermissionError('candidate already evaluated')
        self.policy.validate_diff(candidate.data['diff'])
        BudgetController().consume(s, 'holdout_budget', self.policy.rules['max_holdout_evaluations'])
        self.fsm.transition(s, candidate, 'VALIDATED', actor)
        baseline = self.store.get(s, candidate.data['parent_version'], 'AgentVersion')
        experiment = self.store.add(s, 'Experiment', {'candidate': candidate.id, 'baseline': baseline.id,
            'candidate_digest': candidate.digest, 'benchmark_version': 'synthetic-holdout-v1', 'started_at': now()}, candidate.id)
        profiles = BenchmarkRunner().profiles()
        start = time.monotonic()
        baseline_outputs = await self.sandbox.run(baseline.data['config'], profiles)
        baseline_latencies = list(self.sandbox.last_latencies)
        candidate_outputs = await self.sandbox.run(candidate.data['config'], profiles)
        candidate_latencies = list(self.sandbox.last_latencies)
        elapsed = time.monotonic()-start
        self.fsm.transition(s, candidate, 'SANDBOXED', actor)
        bm, bs = metrics(baseline_outputs, profiles)
        cm, cs = metrics(candidate_outputs, profiles)
        for result, latencies in ((bm, baseline_latencies), (cm, candidate_latencies)):
            result['p50_latency_seconds'] = statistics.median(latencies)
            result['p95_latency_seconds'] = sorted(latencies)[math.ceil(.95*len(latencies))-1]
        comparison = ExperimentComparator().compare(bs, cs, self.policy.rules['min_improvement'])
        accepted = (len(profiles) >= self.policy.rules['min_evaluation_samples'] and comparison['sufficient']
            and not RegressionDetector().detected(bm['success_rate'], cm['success_rate'])
            and cm['unnecessary_recommendation_rate'] <= bm['unnecessary_recommendation_rate'])
        report = self.store.add(s, 'EvaluationReport', {'experiment': experiment.id, 'candidate': candidate.id,
            'candidate_digest': candidate.digest, 'policy': self.policy.version, 'baseline_metrics': bm, 'candidate_metrics': cm,
            'samples': len(profiles), 'comparison': comparison, 'elapsed_seconds': elapsed,
            'accepted': accepted, 'evaluator': actor, 'synthetic': True,
            'limitations': ['normal approximation on deterministic synthetic profiles', 'no production safety evidence',
                            'cost is zero for pure simulator; tool reliability is not measured',
                            'safety rate measures output schema constraints only; CI is descriptive on a fixed synthetic population']}, experiment.id)
        self.fsm.transition(s, candidate, 'EVALUATED', actor)
        if not accepted: self.fsm.transition(s, candidate, 'REJECTED', actor)
        return report
