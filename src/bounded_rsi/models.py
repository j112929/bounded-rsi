"""Typed persisted artifact payloads; a single artifact table keeps lineage transactional."""
from pydantic import BaseModel, ConfigDict, Field
from bounded_rsi.runtime.models import AgentConfig, ExecutionTrace

class Payload(BaseModel):
    model_config = ConfigDict(extra='allow', frozen=True)

class AgentVersion(Payload):
    config: AgentConfig
    parent_version: str | None = None
class FeedbackEvent(Payload):
    trace: str
    agent_version: str
    score: float = Field(ge=0,le=1,allow_inf_nan=False)
    source: str
    confidence: float = Field(ge=0,le=1)
    timestamp: str
    verified: bool
class Experience(Payload):
    feedback: str
    fact: dict
    inferred_lesson: str
    trusted: bool
class MemoryRecord(Payload):
    key: str
    type: str
    content: dict
    version: int = Field(ge=1)
    expires_at: str
    untrusted: bool
class ImprovementProposal(Payload):
    feedback: list[str] = Field(min_length=1)
    gap: str
    hypothesis: str
class Candidate(Payload):
    parent_version: str
    proposal: str
    config: AgentConfig
    diff: dict
    proposer: str
    risk: str
class Experiment(Payload):
    candidate: str
    baseline: str
    candidate_digest: str
    benchmark_version: str
class EvaluationReport(Payload):
    experiment: str
    candidate: str
    candidate_digest: str
    accepted: bool
    evaluator: str
    samples: int = Field(ge=1)
class GovernanceDecision(Payload):
    allowed: bool
    candidate: str
    candidate_digest: str
    report: str
    policy: str
    actor: str
class ApprovalRecord(Payload):
    payload: dict
    signature: str
    decision: str
class Deployment(Payload):
    version: str
    candidate: str
    approval: str
    previous: str
    fraction: float = Field(gt=0,le=.25)
class ImprovementStrategy(Payload):
    name: str
    version: int = Field(ge=1)
    parameters: dict

SCHEMAS = {c.__name__:c for c in (AgentVersion,ExecutionTrace,FeedbackEvent,Experience,MemoryRecord,
    ImprovementProposal,Candidate,Experiment,EvaluationReport,GovernanceDecision,ApprovalRecord,Deployment,ImprovementStrategy)}
