from pathlib import Path
import asyncio
import pytest
from bounded_rsi.api import Services
from bounded_rsi.storage import Store
from bounded_rsi.governance import PolicyEngine
from bounded_rsi.deployment import VersionRegistry
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.feedback import FeedbackCollector

@pytest.fixture
def services(tmp_path):
    policy = tmp_path/'policy.yaml'
    policy.write_text((Path(__file__).resolve().parents[1]/'policies/constitutional_rules.yaml').read_text())
    return Services(Store(f'sqlite:///{tmp_path}/test.db'),PolicyEngine(policy),b'test-only-signing-key-32-bytes-long',True)

@pytest.fixture
def prepared(services):
    with services.store.session.begin() as s:
        baseline = VersionRegistry(services.store).baseline(s,AgentConfig().model_dump(mode='json'))
        trace = asyncio.run(services.runtime.execute(s,baseline,{'genre':'puzzle'}))
        feedback = FeedbackCollector(services.store).collect(s,trace.id,0,'simulator',verified=True)
        candidate = services.generator.generate(s,baseline,[feedback],'optimizer')
        report = asyncio.run(services.evaluator.evaluate(s,candidate,'evaluator'))
        return services,baseline.id,feedback.id,candidate.id,report.id
