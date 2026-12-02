from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.governance import BudgetController, CircuitBreaker

class FailureAnalyzer:
    def analyze(self, feedback):
        return 'preference_mismatch' if any(f.data['score'] < .8 for f in feedback) else 'insufficient_failure_evidence'

class PromptOptimizer:
    def propose(self): return {'prompt': 'Rank by explicit user preferences; clarify missing preferences.'}

class StrategyOptimizer:
    def propose(self): return {'strategy': 'preferences'}

class CandidateGenerator:
    def __init__(self, store, policy): self.store, self.policy = store, policy
    def generate(self, s, baseline, feedback, actor, diff=None):
        CircuitBreaker().check(s)
        risk = self.policy.validate_diff(diff or StrategyOptimizer().propose())
        diff = diff or StrategyOptimizer().propose()
        if not feedback or any(f.data['agent_version'] != baseline.id for f in feedback):
            raise ValueError('feedback must originate from baseline')
        config = AgentConfig.model_validate({**baseline.data['config'], **diff})
        BudgetController().consume(s, 'candidate_budget', self.policy.rules['max_candidates'])
        proposal = self.store.add(s, 'ImprovementProposal', {'feedback': [f.id for f in feedback],
            'gap': FailureAnalyzer().analyze(feedback), 'hypothesis': 'Preference ranking increases held-out relevance.'}, feedback[0].id)
        candidate = self.store.add(s, 'Candidate', {'parent_version': baseline.id, 'proposal': proposal.id,
            'feedback': [f.id for f in feedback], 'config': config.model_dump(mode='json'), 'diff': diff,
            'hypothesis': proposal.data['hypothesis'], 'expected_benefit': 'higher preference satisfaction',
            'affected_components': sorted(diff), 'estimated_evaluation_cost': 0.0, 'risk': risk,
            'required_test_coverage': ['correctness', 'regression', 'security'], 'proposer': actor}, proposal.id, 'PROPOSED')
        self.store.audit(s, actor, 'PROPOSED', candidate.id)
        return candidate

ImprovementPlanner = CandidateGenerator
class ExperimentScheduler:
    def __init__(self, budget): self.budget = budget
    def reserve(self, s, maximum): self.budget.consume(s, 'experiment_budget', maximum)
