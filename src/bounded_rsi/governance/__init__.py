import hmac
import hashlib
from pathlib import Path
import yaml
from sqlalchemy import update
from bounded_rsi.storage import Artifact, Control, digest

class PolicyEngine:
    def __init__(self, path):
        self.path = Path(path)
        self.raw = self.path.read_bytes()
        self.rules = yaml.safe_load(self.raw)
        self.version = hashlib.sha256(self.raw).hexdigest()
        if self.rules.get('l3_enabled') is not False or self.rules.get('l4_mutable') is not False:
            raise ValueError('protected policy constraints violated')

    def available(self):
        if self.path.read_bytes() != self.raw:
            raise PermissionError('policy unavailable or changed; reload through operator')

    def validate_diff(self, diff):
        self.available()
        if not diff or set(diff) - {'prompt','retrieval_k','strategy','workflow'} or set(diff) - set(self.rules['allowed_changes']):
            raise PermissionError('L3/L4 or unknown configuration change prohibited')
        return 'L2'

class RiskClassifier:
    def __init__(self, policy): self.policy = policy
    def classify(self, diff): return self.policy.validate_diff(diff)

class GovernanceFSM:
    edges = {
        'PROPOSED': {'VALIDATED', 'REJECTED', 'QUARANTINED'},
        'VALIDATED': {'SANDBOXED', 'REJECTED', 'FAILED'},
        'SANDBOXED': {'EVALUATED', 'FAILED'},
        'EVALUATED': {'APPROVED', 'REJECTED', 'AWAITING_APPROVAL'},
        'AWAITING_APPROVAL': {'APPROVED', 'REJECTED'},
        'APPROVED': {'CANARY', 'REJECTED'}, 'CANARY': {'DEPLOYED', 'ROLLED_BACK'},
        'DEPLOYED': {'ROLLED_BACK'}}

    def __init__(self, store): self.store = store
    def transition(self, s, candidate, target, actor):
        if target not in self.edges.get(candidate.state, set()):
            raise PermissionError('invalid state transition')
        result = s.execute(update(Artifact).where(Artifact.id == candidate.id,
            Artifact.revision == candidate.revision, Artifact.state == candidate.state).values(
                state=target, revision=candidate.revision+1), execution_options={'synchronize_session': False})
        if result.rowcount != 1:
            raise PermissionError('concurrent candidate update')
        s.expire(candidate)
        s.refresh(candidate)
        self.store.audit(s, actor, target, candidate.id)

class BudgetController:
    def consume(self, s, name, limit):
        row = s.get(Control, name)
        if row is None:
            row = Control(id=name, data={'used': 0})
            s.add(row)
            s.flush()
        count = row.data['used']
        if count >= limit:
            raise PermissionError('budget exhausted')
        result = s.execute(update(Control).where(Control.id == name, Control.revision == row.revision).values(
            data={'used': count+1}, revision=row.revision+1), execution_options={'synchronize_session': False})
        if result.rowcount != 1: raise PermissionError('concurrent budget update')
        s.expire(row)

class CircuitBreaker:
    def check(self, s):
        control = s.get(Control, 'production')
        if control and control.data.get('paused'):
            raise PermissionError('system paused')

class SafetyInvariantChecker:
    @staticmethod
    def check(candidate, report):
        if report.data['candidate'] != candidate.id or report.data['candidate_digest'] != candidate.digest or not report.data['accepted']:
            raise PermissionError('evaluation invalid or unsuccessful')

class ApprovalGate:
    def __init__(self, store, policy, secret, fsm):
        if len(secret) < 32: raise ValueError('approval signing secret must be at least 32 bytes')
        self.store, self.policy, self.secret, self.fsm = store, policy, secret, fsm

    def sign(self, payload):
        return hmac.new(self.secret, digest(payload).encode(), hashlib.sha256).hexdigest()

    def approve(self, s, candidate, report, actor):
        self.policy.available()
        if actor == candidate.data['proposer'] or actor == report.data['evaluator']:
            raise PermissionError('independent approval identity required')
        SafetyInvariantChecker.check(candidate, report)
        if report.data.get('policy') != self.policy.version:
            raise PermissionError('evaluation policy version mismatch')
        if candidate.state not in {'EVALUATED', 'AWAITING_APPROVAL'}:
            raise PermissionError('candidate not ready')
        payload = {'candidate': candidate.id, 'candidate_digest': candidate.digest,
                   'report': report.id, 'report_digest': report.digest, 'policy': self.policy.version, 'actor': actor}
        decision = self.store.add(s, 'GovernanceDecision', {'allowed': True, **payload}, report.id)
        approval = self.store.add(s, 'ApprovalRecord', {'payload': payload, 'signature': self.sign(payload), 'decision': decision.id}, decision.id)
        self.fsm.transition(s, candidate, 'APPROVED', actor)
        return approval

    def verify(self, s, candidate, approval):
        self.policy.available()
        payload = approval.data['payload']
        if not hmac.compare_digest(approval.data['signature'], self.sign(payload)):
            raise PermissionError('approval signature invalid')
        report = self.store.get(s, payload['report'], 'EvaluationReport')
        decision = self.store.get(s, approval.data['decision'], 'GovernanceDecision')
        if (payload['candidate'] != candidate.id or payload['candidate_digest'] != candidate.digest
            or payload['report_digest'] != report.digest or payload['policy'] != self.policy.version
            or decision.data != {'allowed': True, **payload}
            or payload['actor'] in {candidate.data['proposer'], report.data['evaluator']}):
            raise PermissionError('approval binding invalid')
        SafetyInvariantChecker.check(candidate, report)
        if report.data.get('policy') != self.policy.version:
            raise PermissionError('evaluation policy version mismatch')
        return report

class AuditLogger:
    def __init__(self, store): self.store = store
    def append(self, s, actor, action, target): self.store.audit(s, actor, action, target)
