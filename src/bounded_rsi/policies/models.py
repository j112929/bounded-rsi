"""Public proposal-only policy contract. No storage, credentials or evaluator handles."""
from typing import Literal, Protocol, runtime_checkable
from pydantic import BaseModel, ConfigDict, Field
from bounded_rsi.runtime.models import AgentConfig

class Typed(BaseModel):
    model_config=ConfigDict(extra='forbid',frozen=True)

class PolicyRef(Typed):
    name: str = Field(min_length=1,max_length=64,pattern=r'^[a-z][a-z0-9_]*$')
    version: str = Field(pattern=r'^\d+\.\d+\.\d+$')
    digest: str = Field(pattern=r'^[a-f0-9]{64}$')

class ResourceEstimate(Typed):
    generation_units: int = Field(default=1,ge=1,le=100)
    evaluation_units: int = Field(default=1,ge=1,le=100)
    estimated_cost: float = Field(default=0,ge=0,allow_inf_nan=False)

class PolicyContext(Typed):
    baseline_digest: str
    configuration: AgentConfig
    category: Literal['ranking','clarification','retrieval','mixed','unknown','harness']='unknown'
    gaps: dict[str,float]=Field(default_factory=dict,max_length=4)
    feedback_refs: tuple[str,...]=Field(default=(),max_length=50)
    target: Literal['agent','harness']='agent'
    harness: dict | None=None
    max_candidates: int = Field(default=2,ge=1,le=8)
    seed: int = Field(default=0,ge=0,le=2**31-1)

class PolicyCandidate(Typed):
    parent_digest: str
    policy: PolicyRef
    target: Literal['agent','harness']='agent'
    diff: dict = Field(max_length=4)
    hypothesis: str = Field(min_length=1,max_length=1000)
    estimate: ResourceEstimate=ResourceEstimate()
    lineage: tuple[str,...]=Field(default=(),max_length=16)

class PolicyOutcome(Typed):
    candidate: str
    context: str
    category: str
    policies: tuple[PolicyRef,...] = Field(min_length=1,max_length=16)
    accepted: bool
    delta: float = Field(allow_inf_nan=False)
    lower_bound: float = Field(allow_inf_nan=False)
    baseline_score: float = Field(ge=0,le=1,allow_inf_nan=False)
    candidate_score: float = Field(ge=0,le=1,allow_inf_nan=False)
    generation_units: int = Field(ge=1)
    evaluation_units: int = Field(ge=1)
    elapsed_seconds: float = Field(ge=0,allow_inf_nan=False)
    report_digest: str
    verified: bool = False

class RouterConfiguration(Typed):
    mode: Literal['deterministic','bandit']='deterministic'
    composition: Literal['sequential','parallel','hierarchical']='parallel'
    policy_order: tuple[str,...] = Field(default=('reflection','workflow','skill','memory','evolutionary','prompt'),min_length=1,max_length=6)
    width: int = Field(default=2,ge=1,le=4)
    candidate_limit: int = Field(default=2,ge=1,le=8)
    experiment_budget: int = Field(default=2,ge=1,le=8)
    exploration: float = Field(default=.5,ge=0,le=2,allow_inf_nan=False)
    min_observations: int = Field(default=6,ge=4,le=100)

@runtime_checkable
class ImprovementPolicy(Protocol):
    name: str
    version: str
    gaps: tuple[str,...]
    def estimate(self,context: PolicyContext) -> ResourceEstimate: ...
    def propose(self,context: PolicyContext) -> list[PolicyCandidate]: ...

class ReplayRecord(Typed):
    execution_id: str = Field(min_length=1,max_length=100)
    input: dict

class MetaConsumption(Typed):
    max_rounds: int=Field(default=1,ge=1,le=16)
    experiment_trials: int = Field(ge=0)
    consumed_units: int = Field(ge=0)
    matched_budget: int = Field(ge=1,le=16)
    category_regressions: tuple[str,...] = Field(max_length=16)
