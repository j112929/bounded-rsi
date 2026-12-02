import asyncio
from pathlib import Path
import pytest
from bounded_rsi.storage import Store
from bounded_rsi.runtime import AgentRuntime, ToolGateway
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.providers import MockLLM
from bounded_rsi.feedback import FeedbackCollector, ExperienceExtractor
from bounded_rsi.memory import MemoryManager
from bounded_rsi.governance import PolicyEngine, GovernanceFSM
from bounded_rsi.improvement import CandidateGenerator
from bounded_rsi.evaluation import IndependentEvaluator
from bounded_rsi.sandbox import SandboxExecutor

POLICY = Path(__file__).resolve().parents[2] / 'policies/constitutional_rules.yaml'

def test_execution_feedback_memory_and_evaluation():
    store = Store('sqlite://')
    with store.session.begin() as s:
        baseline = store.add(s, 'AgentVersion', {'config': AgentConfig().model_dump(mode='json')})
        runtime = AgentRuntime(store, MockLLM())
        trace = asyncio.run(runtime.execute(s, baseline, {'genre':'puzzle'}))
        assert trace.data['status'] == 'SUCCEEDED'
        assert runtime.replay(trace, baseline)['games'] == trace.data['output']['games']
        feedback = FeedbackCollector(store).collect(s, trace.id, 0, 'simulator', verified=True)
        experience = ExperienceExtractor(store).extract(s, feedback)
        memory = MemoryManager(store)
        row = memory.ingest(s, experience)
        assert memory.ingest(s, experience).id == row.id
        assert len(memory.retrieve(s)) == 1
        memory.invalidate(s, row.id)
        assert not memory.retrieve(s)
        policy = PolicyEngine(POLICY)
        candidate = CandidateGenerator(store, policy).generate(s, baseline, [feedback], 'optimizer')
        report = asyncio.run(IndependentEvaluator(store, policy, SandboxExecutor(), GovernanceFSM(store)).evaluate(s, candidate, 'evaluator'))
        assert report.data['accepted']
        assert report.data['comparison']['confidence_interval_95'][0] > 0

def test_gateway_and_sandbox_fail_closed():
    with pytest.raises(PermissionError):
        asyncio.run(ToolGateway().call('filesystem.read', {}, ('filesystem.read',)))
    with pytest.raises(RuntimeError): SandboxExecutor('docker')
    with pytest.raises(ValueError):
        asyncio.run(SandboxExecutor().run(AgentConfig().model_dump(), [{}]*257))
