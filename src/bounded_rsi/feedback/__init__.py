import math
from bounded_rsi.storage import now

SOURCES = {'user', 'execution', 'ground_truth', 'tool_error', 'business_metric', 'human_review', 'independent_evaluation', 'simulator'}

class FeedbackNormalizer:
    def normalize(self, value):
        value = float(value)
        if not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError('score must be finite and between zero and one')
        return value

class FailureClassifier:
    def classify(self, trace, score):
        return 'tool_failure' if trace.data['status'] == 'FAILED' else 'preference_mismatch' if score < 0.8 else 'none'

class FeedbackCollector:
    def __init__(self, store): self.store = store
    def collect(self, s, trace_id, score, source, content='', verified=False):
        if source not in SOURCES: raise ValueError('unknown feedback source')
        if len(content) > 16000: raise ValueError('feedback too large')
        trace = self.store.get(s, trace_id, 'ExecutionTrace')
        score = FeedbackNormalizer().normalize(score)
        return self.store.add(s, 'FeedbackEvent', {'trace': trace.id, 'agent_version': trace.data['agent_version'],
            'score': score, 'source': source, 'content': content, 'observed_fact': {'score': score},
            'confidence': 1.0 if verified else 0.5, 'verified': verified, 'timestamp': now(),
            'failure': FailureClassifier().classify(trace, score)}, trace.id)

class ExperienceExtractor:
    def __init__(self, store): self.store = store
    def extract(self, s, feedback):
        return self.store.add(s, 'Experience', {'feedback': feedback.id, 'fact': feedback.data['observed_fact'],
            'inferred_lesson': feedback.data['failure'], 'trusted': feedback.data['verified']}, feedback.id)

class ExperienceStore:
    def __init__(self, store): self.store = store
    def relevant(self, s, failure):
        from bounded_rsi.storage import Artifact
        return [x for x in s.query(Artifact).filter_by(kind='Experience') if x.data['inferred_lesson'] == failure]
