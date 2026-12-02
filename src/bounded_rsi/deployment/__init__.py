from sqlalchemy import update
from bounded_rsi.storage import Control, digest
from bounded_rsi.governance import CircuitBreaker
from bounded_rsi.runtime.models import AgentConfig

class VersionRegistry:
    def __init__(self, store): self.store = store
    def baseline(self, s, config):
        config = AgentConfig.model_validate(config).model_dump(mode='json')
        if s.get(Control, 'production'): raise PermissionError('baseline already initialized')
        version = self.store.add(s, 'AgentVersion', {'config': config, 'parent_version': None, 'baseline': True})
        s.add(Control(id='production', data={'active': version.id, 'previous': None, 'canary': None, 'paused': False}))
        self.store.audit(s, 'administrator', 'BASELINE_INITIALIZED', version.id)
        return version

class ArtifactStore:
    def __init__(self, store): self.store = store
    def verify(self, s, identifier): return self.store.get(s, identifier)

class DeploymentController:
    def __init__(self, store, gate, fsm, enabled=False):
        self.store, self.gate, self.fsm, self.enabled = store, gate, fsm, enabled
    def control_update(self, s, control, data):
        result = s.execute(update(Control).where(Control.id == control.id, Control.revision == control.revision).values(
            data=data, revision=control.revision+1), execution_options={'synchronize_session': False})
        if result.rowcount != 1: raise PermissionError('concurrent production change')
        s.expire(control)
        s.refresh(control)
    def deploy(self, s, candidate, approval, actor, fraction=.1):
        if not self.enabled: raise PermissionError('deployment disabled by operator')
        CircuitBreaker().check(s)
        if not 0 < fraction <= .25: raise ValueError('canary fraction must be in (0, .25]')
        report = self.gate.verify(s, candidate, approval)
        if actor in {candidate.data['proposer'], report.data['evaluator'], approval.data['payload']['actor']}:
            raise PermissionError('independent deployer required')
        if candidate.state != 'APPROVED': raise PermissionError('candidate not approved or approval already consumed')
        control = s.get(Control, 'production')
        if not control or control.data['canary'] or control.data['active'] != candidate.data['parent_version']:
            raise PermissionError('stale baseline or canary in progress')
        version = self.store.add(s, 'AgentVersion', {'config': candidate.data['config'],
            'parent_version': candidate.data['parent_version'], 'candidate': candidate.id,
            'candidate_digest': candidate.digest, 'evaluation': report.id,
            'policy': self.gate.policy.version, 'approval': approval.id}, candidate.id)
        deployment = self.store.add(s, 'Deployment', {'version': version.id, 'candidate': candidate.id,
            'approval': approval.id, 'previous': control.data['active'], 'fraction': fraction}, version.id, 'CANARY')
        self.fsm.transition(s, candidate, 'CANARY', actor)
        self.control_update(s, control, {**control.data, 'canary': deployment.id})
        self.store.audit(s, actor, 'CANARY_STARTED', deployment.id)
        return deployment
    def promote(self, s, deployment, actor):
        if not self.enabled: raise PermissionError('deployment disabled by operator')
        CircuitBreaker().check(s)
        control = s.get(Control, 'production')
        if deployment.state != 'CANARY' or control.data['canary'] != deployment.id:
            raise PermissionError('deployment not active canary')
        candidate = self.store.get(s, deployment.data['candidate'], 'Candidate')
        self.gate.verify(s, candidate, self.store.get(s, deployment.data['approval'], 'ApprovalRecord'))
        self.fsm.transition(s, candidate, 'DEPLOYED', actor)
        deployment.state = 'DEPLOYED'
        self.control_update(s, control, {**control.data, 'previous': deployment.data['previous'],
            'active': deployment.data['version'], 'canary': None})
        self.store.audit(s, actor, 'PROMOTED', deployment.id)
    def rollback(self, s, deployment, actor):
        control = s.get(Control, 'production')
        if deployment.state not in {'CANARY', 'DEPLOYED'} or (
            control.data['canary'] != deployment.id and control.data['active'] != deployment.data['version']):
            raise PermissionError('deployment no longer current')
        candidate = self.store.get(s, deployment.data['candidate'], 'Candidate')
        self.store.get(s, deployment.data['previous'], 'AgentVersion')
        self.fsm.transition(s, candidate, 'ROLLED_BACK', actor)
        data = {**control.data, 'canary': None}
        if control.data['active'] == deployment.data['version']: data['active'] = deployment.data['previous']
        self.control_update(s, control, data)
        deployment.state = 'ROLLED_BACK'
        self.store.audit(s, actor, 'ROLLED_BACK', deployment.id)
    def pause(self, s, actor):
        control = s.get(Control, 'production')
        if not control: raise ValueError('system uninitialized')
        self.control_update(s, control, {**control.data, 'paused': True})
        self.store.audit(s, actor, 'PAUSED', 'production')

class CanaryManager:
    def __init__(self, store): self.store = store
    def route(self, s, request_id):
        CircuitBreaker().check(s)
        control = s.get(Control, 'production')
        if not control: raise ValueError('system uninitialized')
        if control.data['canary']:
            deployment = self.store.get(s, control.data['canary'], 'Deployment')
            bucket = int(digest(request_id)[:8],16) / 2**32
            if bucket < deployment.data['fraction']: return deployment.data['version']
        return control.data['active']

class RuntimeMonitor:
    def __init__(self, controller): self.controller = controller
    def observe(self, s, deployment, baseline_scores, candidate_scores, actor):
        import statistics
        if len(baseline_scores) != len(candidate_scores) or len(candidate_scores) < 20:
            raise ValueError('at least twenty paired online observations required')
        if any(not 0 <= x <= 1 for x in baseline_scores+candidate_scores): raise ValueError('invalid score')
        baseline, candidate = statistics.mean(baseline_scores), statistics.mean(candidate_scores)
        record = self.controller.store.add(s, 'OnlineObservation', {'baseline': baseline_scores,
            'candidate': candidate_scores, 'baseline_mean': baseline, 'candidate_mean': candidate}, deployment.id)
        if candidate < baseline-.05:
            self.controller.rollback(s, deployment, actor)
            return {'observation': record.id, 'rolled_back': True}
        return {'observation': record.id, 'rolled_back': False}

RollbackManager = DeploymentController

class ShadowRunner:
    """Shadow evaluation is restricted to the side-effect-free fixed simulator."""
    def __init__(self, sandbox): self.sandbox = sandbox
    async def compare(self, baseline, candidate, profiles):
        return {'baseline': await self.sandbox.run(baseline,profiles),
                'candidate': await self.sandbox.run(candidate,profiles), 'external_side_effects': False}
