import time
import json
from opentelemetry import trace
from bounded_rsi.storage import now, uid
from .models import AgentConfig, ExecutionTrace

CATALOG = tuple({'id': f'g{i}', 'genre': genre, 'quality': 10-i} for i, genre in enumerate(
    ['action', 'action', 'action', 'puzzle', 'puzzle', 'puzzle', 'strategy', 'strategy', 'strategy']))


def recommend(config, profile, catalog=CATALOG):
    genre = profile.get('genre')
    if not genre and config.workflow == 'clarify_missing':
        return {'decision': 'clarify', 'games': []}
    ranked = sorted(catalog, key=lambda game: (
        (game['genre'] == genre) if config.strategy == 'preferences' else
        (game['genre'] != genre) if config.strategy == 'reverse' else 0, game['quality']), reverse=True)
    return {'decision': 'recommend', 'games': [g['id'] for g in ranked[:config.retrieval_k]]}

class ToolGateway:
    async def call(self, name, args, allowed):
        if name not in allowed or name != 'catalog.search':
            raise PermissionError('unauthorized tool')
        return list(CATALOG)

class ContextBuilder:
    def build(self, config, memories=()):
        return {'system': config.prompt, 'untrusted_memory': list(memories)}

class SessionManager:
    def create(self):
        return uid()

class ExecutionTracer:
    def __init__(self, store): self.store = store
    def persist(self, s, trace):
        return self.store.add(s, 'ExecutionTrace', trace.model_dump(), trace.agent_version)

class AgentRuntime:
    def __init__(self, store, provider, gateway=None):
        self.provider = provider
        self.gateway = gateway or ToolGateway()
        self.context = ContextBuilder()
        self.sessions = SessionManager()
        self.tracer = ExecutionTracer(store)

    async def execute(self, s, version, profile, memories=()):
        config = AgentConfig.model_validate(version.data['config'])
        started, clock = now(), time.monotonic()
        calls, output, error, usage = [], {}, None, {}
        estimated_cost = None
        memories = tuple(memories)[:config.retrieval_k]
        references = [m.id for m in memories]
        memory_content = [m.data["content"] for m in memories]
        with trace.get_tracer('bounded_rsi').start_as_current_span('agent.execute'):
            try:
                catalog = await self.gateway.call('catalog.search', {}, config.tools)
                calls.append({'name': 'catalog.search', 'args': {}, 'result': catalog})
                context = self.context.build(config, memory_content)
                response = await self.provider.complete(context['system'], json.dumps({'task': profile, 'untrusted_memory': context['untrusted_memory']}))
                usage = {'total_tokens': response['tokens'], 'cost_unknown': response.get('cost_unknown',False)}
                estimated_cost = None if response.get('cost_unknown') else response['cost']
                output = recommend(config, profile, catalog)
                output['explanation'] = response['text']
            except Exception as exc:
                error = {'type': type(exc).__name__, 'message': 'execution dependency failed'}
        record = ExecutionTrace(execution_id=self.sessions.create(), agent_version=version.id, input=profile,
            context_references=references, tool_calls=calls, output=output, status='FAILED' if error else 'SUCCEEDED', token_usage=usage,
            latency=time.monotonic()-clock, estimated_cost=estimated_cost, started_at=started, finished_at=now(), error_metadata=error)
        return self.tracer.persist(s, record)

    def replay(self, trace_record, version):
        return recommend(AgentConfig.model_validate(version.data['config']), trace_record.data['input'])
