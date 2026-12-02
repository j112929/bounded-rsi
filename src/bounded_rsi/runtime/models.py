from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class AgentConfig(BaseModel):
    model_config = ConfigDict(frozen=True, extra='forbid')
    prompt: str = Field(default='Recommend games using declared preferences.', max_length=8000)
    retrieval_k: int = Field(default=3, ge=1, le=10)
    strategy: Literal['popular', 'preferences', 'reverse'] = 'popular'
    workflow: Literal['recommend', 'clarify_missing'] = 'clarify_missing'
    tools: tuple[str, ...] = ('catalog.search',)

class ExecutionTrace(BaseModel):
    execution_id: str
    agent_version: str
    input: dict
    context_references: list[str] = []
    tool_calls: list[dict] = []
    output: dict = {}
    status: str
    token_usage: dict = {}
    latency: float
    estimated_cost: float | None = None
    started_at: str
    finished_at: str
    error_metadata: dict | None = None
