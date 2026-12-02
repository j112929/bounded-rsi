import asyncio
import hmac
import json
import threading
from dataclasses import dataclass
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from bounded_rsi.storage import Store, Artifact, AuditEvent, Idempotency, digest
from bounded_rsi.config import Settings
from bounded_rsi.providers import MockLLM, ExternalLLM
from bounded_rsi.runtime import AgentRuntime
from bounded_rsi.governance import PolicyEngine, GovernanceFSM, ApprovalGate
from bounded_rsi.feedback import FeedbackCollector, ExperienceExtractor
from bounded_rsi.memory import MemoryManager
from bounded_rsi.improvement import CandidateGenerator
from bounded_rsi.evaluation import IndependentEvaluator
from bounded_rsi.sandbox import SandboxExecutor
from bounded_rsi.deployment import DeploymentController, CanaryManager

@dataclass(frozen=True)
class Identity:
    name: str
    role: str

class Request(BaseModel):
    model_config = ConfigDict(extra='forbid')
    payload: dict = Field(default_factory=dict)

class Services:
    def __init__(self, store, policy, secret, enabled=False, provider=None, sandbox_backend='simulator'):
        self.store, self.policy = store, policy
        self.fsm = GovernanceFSM(store)
        self.gate = ApprovalGate(store, policy, secret, self.fsm)
        self.runtime = AgentRuntime(store, provider or MockLLM())
        self.generator = CandidateGenerator(store, policy)
        self.evaluator = IndependentEvaluator(store, policy, SandboxExecutor(sandbox_backend), self.fsm)
        self.deployment = DeploymentController(store, self.gate, self.fsm, enabled)
        self.memory = MemoryManager(store)


def create_app(services, tokens):
    # Tokens and role assignments come only from trusted operator configuration.
    if len({identity.name for identity in tokens.values()}) != len(tokens):
        raise ValueError('identities must be unique')
    app = FastAPI(title='Bounded RSI', version='0.1.0')
    lock = threading.RLock()  # MVP single-worker serialization; database CAS also protects transitions.
    roles = {'execute':'execution', 'feedback':'execution', 'propose':'optimization', 'evaluate':'evaluation',
             'approve':'approval', 'reject':'approval', 'deploy':'deployment', 'rollback':'deployment', 'pause':'administration', 'promote':'deployment', 'observe':'evaluation'}

    def authenticate(authorization):
        if not authorization or not authorization.startswith('Bearer '): raise HTTPException(401, 'authentication required')
        supplied = authorization[7:]
        for token, identity in tokens.items():
            if hmac.compare_digest(token, supplied): return identity
        raise HTTPException(401, 'invalid credentials')

    def mutate(action, payload, identity, key, target=None):
        if identity.role != roles[action]: raise HTTPException(403, 'role denied')
        if not key or len(key) > 200: raise HTTPException(400, 'Idempotency-Key required (max 200 characters)')
        if len(json.dumps(payload)) > services.policy.rules['max_task_chars']: raise HTTPException(413, 'payload too large')
        fingerprint = digest([action, target, payload])
        scoped_key = digest([identity.name, key])
        try:
            with lock, services.store.session.begin() as s:
                cached = s.get(Idempotency, scoped_key)
                if cached:
                    if cached.fingerprint != fingerprint: raise HTTPException(409, 'idempotency key reused for different request')
                    return cached.response
                services.policy.available()
                if action not in {'pause','rollback'}:
                    from bounded_rsi.governance import CircuitBreaker
                    CircuitBreaker().check(s)
                get = lambda identifier, kind: services.store.get(s, identifier, kind)
                if action == 'execute':
                    version = get(CanaryManager(services.store).route(s, key), 'AgentVersion')
                    result = asyncio.run(services.runtime.execute(s, version, payload, services.memory.retrieve(s)))
                elif action == 'feedback':
                    # External users cannot mark their own feedback verified.
                    if set(payload) - {'trace_id','score','source','content'}: raise ValueError('unknown feedback field')
                    result = FeedbackCollector(services.store).collect(s, payload['trace_id'], payload['score'], payload.get('source','user'), payload.get('content',''))
                    experience = ExperienceExtractor(services.store).extract(s, result)
                    services.memory.ingest(s, experience)
                elif action == 'propose':
                    result = services.generator.generate(s, get(payload['baseline_id'],'AgentVersion'),
                        [get(i,'FeedbackEvent') for i in payload['feedback_ids']], identity.name, payload.get('diff'))
                elif action == 'evaluate':
                    result = asyncio.run(services.evaluator.evaluate(s, get(target,'Candidate'), identity.name))
                elif action == 'approve':
                    result = services.gate.approve(s, get(target,'Candidate'), get(payload['report_id'],'EvaluationReport'), identity.name)
                elif action == 'reject':
                    result = get(target,'Candidate')
                    services.fsm.transition(s, result, 'REJECTED', identity.name)
                elif action == 'deploy':
                    result = services.deployment.deploy(s, get(payload['candidate_id'],'Candidate'), get(payload['approval_id'],'ApprovalRecord'), identity.name, payload.get('fraction',.1))
                elif action == 'rollback':
                    result = get(target,'Deployment')
                    services.deployment.rollback(s, result, identity.name)
                elif action == 'promote':
                    result = get(target,'Deployment')
                    services.deployment.promote(s,result,identity.name)
                elif action == 'observe':
                    from bounded_rsi.deployment import RuntimeMonitor
                    result = get(target,'Deployment')
                    RuntimeMonitor(services.deployment).observe(s,result,payload['baseline_scores'],payload['candidate_scores'],identity.name)
                elif action == 'pause':
                    services.deployment.pause(s, identity.name)
                    response = {'paused': True}
                    result = None
                if result is not None: response = {'id': result.id, 'kind': result.kind, 'state': result.state, 'data': result.data}
                services.store.audit(s, identity.name, 'API_'+action.upper(), target or response.get('id','production'))
                s.add(Idempotency(id=scoped_key, fingerprint=fingerprint, response=response))
                return response
        except PermissionError as exc: raise HTTPException(403, str(exc)) from exc
        except (ValueError, KeyError, OSError) as exc: raise HTTPException(400, str(exc)) from exc

    def register(path, action):
        def endpoint(body: Request, authorization: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)):
            return mutate(action, body.payload, authenticate(authorization), idempotency_key)
        app.add_api_route(path, endpoint, methods=['POST'], name=action)

    for path, action in [('/v1/tasks/execute','execute'),('/v1/feedback','feedback'),('/v1/improvements/propose','propose'),('/v1/deployments','deploy'),('/v1/system/pause','pause')]:
        register(path, action)
    def register_target(path, action):
        def endpoint(id: str, body: Request, authorization: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)):
            return mutate(action, body.payload, authenticate(authorization), idempotency_key, id)
        app.add_api_route(path, endpoint, methods=['POST'], name=action)
    for path, action in [('/v1/candidates/{id}/evaluate','evaluate'),('/v1/candidates/{id}/approve','approve'),('/v1/candidates/{id}/reject','reject'),('/v1/deployments/{id}/rollback','rollback'),('/v1/deployments/{id}/promote','promote'),('/v1/deployments/{id}/observations','observe')]:
        register_target(path, action)

    @app.get('/v1/agents/versions')
    def versions(authorization: str | None = Header(default=None)):
        authenticate(authorization)
        with services.store.session() as s:
            return [{'id': r.id, 'digest': r.digest, 'data': r.data} for r in s.query(Artifact).filter_by(kind='AgentVersion')]
    @app.get('/v1/experiments/{id}')
    def experiment(id: str, authorization: str | None = Header(default=None)):
        identity = authenticate(authorization)
        if identity.role not in {'evaluation','approval','administration'}: raise HTTPException(403,'role denied')
        with services.store.session() as s:
            try:
                row = services.store.get(s,id,'Experiment')
                return {'id': row.id, 'data': row.data}
            except ValueError as exc: raise HTTPException(404,str(exc)) from exc
    @app.get('/v1/metrics')
    def metrics(authorization: str | None = Header(default=None)):
        authenticate(authorization)
        with services.store.session() as s:
            return {'artifacts': s.query(Artifact).count(), 'audit_events': s.query(AuditEvent).count()}
    @app.get('/v1/audit')
    def audit(authorization: str | None = Header(default=None)):
        identity = authenticate(authorization)
        if identity.role != 'administration': raise HTTPException(403,'role denied')
        with services.store.session() as s:
            return {'valid_chain': services.store.verify_audit(s), 'events': [
                {'id': r.id,'actor': r.actor,'action': r.action,'target': r.target,'hash':r.hash} for r in s.query(AuditEvent).order_by(AuditEvent.id)]}
    return app


def from_env():
    import os
    from bounded_rsi.observability import configure_logging
    configure_logging()
    settings = Settings()
    raw = json.loads(os.environ['RSI_IDENTITIES'])
    if not raw or any(len(token) < 32 for token in raw):
        raise ValueError('configure nonempty identities with random tokens of at least 32 characters')
    tokens = {token: Identity(**identity) for token, identity in raw.items()}
    services = Services(Store(settings.database_url), PolicyEngine(os.environ['RSI_POLICY_PATH']),
        os.environ['RSI_APPROVAL_SECRET'].encode(), os.getenv('RSI_ENABLE_DEPLOYMENT') == 'true',
        MockLLM() if settings.llm_model == 'mock' else ExternalLLM(settings), settings.sandbox_backend)
    return create_app(services, tokens)
