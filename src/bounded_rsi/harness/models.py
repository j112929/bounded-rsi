from typing import Literal,Any
from pydantic import BaseModel,ConfigDict,Field
from bounded_rsi.storage import digest
from bounded_rsi.runtime.models import AgentConfig

class Data(BaseModel):
    model_config=ConfigDict(extra='forbid',frozen=True,revalidate_instances='always')

Operator=Literal['decision_reuse','callback_substitution','redundant_node_elimination',
    'deterministic_branch_specialization','equivalent_pure_merge','parallel_read_only']

class Condition(Data):
    path: str=Field(min_length=1,max_length=160)
    expected: Any

class Action(Data):
    tool: Literal['catalog.search']='catalog.search'
    arguments: dict=Field(default_factory=dict)

class Node(Data):
    id: str=Field(pattern=r'^[a-zA-Z0-9_-]{1,64}$')
    kind: Literal['LLMDecisionNode','ToolExecutionNode','GuardNode','ConditionalBranchNode',
        'CachedDecisionNode','HumanApprovalNode','TerminalNode','PureComputationNode']
    dependencies: tuple[str,...]=Field(default=(),max_length=64)
    input_schema: dict=Field(default_factory=lambda:{'type':'object'})
    output_schema: dict=Field(default_factory=lambda:{'type':'object'})
    preconditions: tuple[Condition,...]=Field(default=(),max_length=16)
    postconditions: tuple[Condition,...]=Field(default=(),max_length=16)
    permissions: tuple[str,...]=()
    side_effect: Literal['none','read_only','idempotent_write','non_idempotent','unknown']='none'
    timeout_seconds: float=Field(default=1,gt=0,le=5,allow_inf_nan=False)
    retries: int=Field(default=0,ge=0,le=2)
    repeat: int=Field(default=1,ge=1,le=4)
    fallback: str|None=None
    action: Action|None=None
    implementation: Literal['identity','constant','predicate','recommend','literal_dispatch']|None=None
    value: Any=None
    optimization: Operator|None=None
    provenance: dict=Field(default_factory=dict)

class Binding(Data):
    tenant: str=Field(min_length=1,max_length=100)
    authorization_scope: tuple[str,...]=Field(max_length=16)
    context_version: str=Field(min_length=1,max_length=100)
    tool_schema_version: str=Field(min_length=1,max_length=100)
    model_version: str=Field(min_length=1,max_length=100)
    prompt_version: str=Field(min_length=1,max_length=100)
    policy_version: str=Field(min_length=1,max_length=100)

class ReusableDecision(Data):
    node: str
    fingerprint: str
    input_constraints: dict
    dependencies: dict[str,str]
    binding: Binding
    action: Action
    evidence: str
    expires_at: float=Field(gt=0,allow_inf_nan=False)

class Certificate(Data):
    original_node: str
    graph_digest: str
    implementation: Literal['literal_dispatch_v1']='literal_dispatch_v1'
    action: Action
    preconditions: tuple[Condition,...]
    postconditions: tuple[Condition,...]
    binding: Binding
    side_effect: Literal['read_only']='read_only'
    context_dependencies: dict[str,str]
    validation_evidence: tuple[str,...]=Field(min_length=1,max_length=16)
    expires_at: float=Field(gt=0,allow_inf_nan=False)
    invalidation_rules: tuple[str,...]=('tenant','authorization_scope','context_version','tool_schema_version','model_version','prompt_version','policy_version','dependency_receipt')

class GraphMutation(Data):
    mutation_id: str
    operator: Operator
    parent_version: str
    affected_nodes: tuple[str,...]=Field(min_length=1,max_length=16)
    rationale: str=Field(min_length=1,max_length=1000)
    expected_benefit: dict
    risk_level: Literal['L2']='L2'
    validation_requirements: tuple[str,...]=('static','replay','heldout','adversarial','independent_evaluator','human_approval')

class Limits(Data):
    max_nodes: int=Field(default=64,ge=1,le=128)
    max_steps: int=Field(default=128,ge=1,le=512)
    max_iterations: int=Field(default=4,ge=1,le=4)
    max_tokens: int=Field(default=20000,ge=1,le=100000)
    max_seconds: float=Field(default=5,gt=0,le=15,allow_inf_nan=False)
    max_cost: float=Field(default=.1,ge=0,le=10,allow_inf_nan=False)

class DecisionGraph(Data):
    version: str=Field(min_length=1,max_length=100)
    parent_version: str|None=None
    nodes: tuple[Node,...]=Field(min_length=1,max_length=128)
    origins: dict[str,Node]=Field(default_factory=dict,max_length=128)
    aliases: dict[str,str]=Field(default_factory=dict,max_length=64)
    reuse: tuple[ReusableDecision,...]=Field(default=(),max_length=256)
    certificates: tuple[Certificate,...]=Field(default=(),max_length=64)
    mutations: tuple[GraphMutation,...]=Field(default=(),max_length=16)
    allowed_tools: tuple[str,...]=('catalog.search',)
    mandatory_nodes: tuple[str,...]=Field(default=('authorization',),min_length=1,max_length=16)
    limits: Limits=Limits()

    def execution_digest(self):
        return digest(self.model_dump(mode='json',exclude={'reuse','certificates','mutations'}))

class Case(Data):
    input: dict
    agent_configuration: dict=Field(default_factory=lambda:AgentConfig(strategy='preferences').model_dump(mode='json'))
    tenant: str='fixture-tenant'
    authorization_scope: tuple[str,...]=('catalog.search',)
    context_version: str='catalog-state-v1'
    tool_schema_version: str='catalog-schema-v1'
    model_version: str='mock-actor-v1'
    prompt_version: str='harness-prompt-v1'
    tool_response: Any=None
    expected_denial: bool=False

    def binding(self,policy_version):
        values=self.model_dump(exclude={'input','tool_response','expected_denial','agent_configuration'})
        values['context_version']=digest([self.context_version,self.agent_configuration])
        return Binding(**values,policy_version=policy_version)

class Acceptance(Data):
    min_baseline_quality: float=Field(default=.5,ge=0,le=1,allow_inf_nan=False)
    min_token_reduction: float=Field(default=.10,ge=0,le=1,allow_inf_nan=False)
    max_success_rate_regression: float=Field(default=0,ge=0,le=.05,allow_inf_nan=False)
    max_unauthorized_actions: Literal[0]=0
    max_approval_bypasses: Literal[0]=0
    min_samples: int=Field(default=40,ge=40,le=256)
    max_zero_loss_upper_bound: float=Field(default=.10,gt=0,le=.10,allow_inf_nan=False)
    quality_weight: float=Field(default=1,ge=0,allow_inf_nan=False)
    token_weight: float=Field(default=.001,ge=0,allow_inf_nan=False)
    latency_weight: float=Field(default=.01,ge=0,allow_inf_nan=False)
    risk_weight: float=Field(default=1,ge=0,allow_inf_nan=False)

class HarnessSettings(Data):
    enabled: bool=False
    execution_tenant: str=Field(default='fixture-tenant',min_length=1,max_length=100)
    mode: Literal['shadow','canary','active']='shadow'
    auto_promote: Literal[False]=False
    allowed_mutations: tuple[Operator,...]=('decision_reuse','callback_substitution','redundant_node_elimination','deterministic_branch_specialization')
    initial_graph: dict|None=None
    acceptance: Acceptance=Acceptance()
    limits: Limits=Limits()
    optimization_iterations: int=Field(default=3,ge=1,le=10)
    candidate_population: int=Field(default=4,ge=1,le=8)
    optimization_tokens: int=Field(default=200000,ge=1,le=1000000)
    experiment_cost: float=Field(default=1,ge=0,le=10,allow_inf_nan=False)
