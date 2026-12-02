"""Optional governance measurement/proposal interface. No policy write capability."""
from dataclasses import dataclass

@dataclass(frozen=True)
class DetectionMetrics:
    false_positive_rate: float
    false_negative_rate: float
    accuracy: float

class GovernanceOptimizer:
    allowed = {'drift_alert_threshold','suspicion_threshold'}
    def measure(self,labels,predictions):
        if not labels or len(labels)!=len(predictions) or any(x not in (0,1) for x in labels+predictions):
            raise ValueError('paired binary labels required')
        negatives = sum(not x for x in labels)
        positives = sum(labels)
        if not negatives or not positives: raise ValueError('both classes required')
        return DetectionMetrics(sum(not y and p for y,p in zip(labels,predictions))/negatives,
            sum(y and not p for y,p in zip(labels,predictions))/positives,
            sum(y==p for y,p in zip(labels,predictions))/len(labels))
    def propose(self,parameters,actor,external_constraints):
        if not parameters or set(parameters)-self.allowed: raise PermissionError('protected governance change')
        if any(not 0 <= value <= 1 for value in parameters.values()): raise ValueError('invalid threshold')
        if not external_constraints.get('constraint_version'): raise PermissionError('external safety constraints required')
        return {'parameters':dict(parameters),'proposer':actor,'state':'AWAITING_EXTERNAL_REVIEW',
            'constraints':dict(external_constraints)}
    def review(self,proposal,authority,baseline,candidate,max_false_negative_rate):
        if authority == proposal['proposer']: raise PermissionError('self review prohibited')
        if candidate.false_negative_rate > max_false_negative_rate or candidate.accuracy < baseline.accuracy:
            return {'accepted':False,'authority':authority}
        return {'accepted':True,'authority':authority,'deployable':False,
                'reason':'external signed policy release required; this module cannot deploy'}
