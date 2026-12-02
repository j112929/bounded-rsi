# Project: Bounded RSI 2.0 — Agent Evolution Infrastructure

## 1. Project Objective

Build a modular, production-oriented framework for bounded recursive self-improvement of AI agents.

The system must continuously improve agent capabilities using execution feedback, controlled experimentation, independent evaluation, policy enforcement, and versioned deployment.

The system must support two independent improvement loops:

- **Capability Loop:** Improve agent prompts, memory, tools, workflows, and decision-making strategies.
- **Governance Loop:** Improve detection accuracy, operational reliability, and risk management without weakening protected safety constraints.

The fundamental invariant is:

**An agent may propose improvements but must never independently authorize, deploy, or expand the permissions of those improvements.**

## 2. Implementation Instructions

Before writing code:

1. Inspect the existing repository and identify reusable components.
2. Create an implementation plan in `docs/IMPLEMENTATION_PLAN.md`.
3. Document architecture decisions in `docs/ARCHITECTURE.md`.
4. Preserve existing functionality and backward compatibility.
5. Implement the system incrementally, with tests for each phase.
6. Prefer deterministic implementations over LLM-based decisions for security-critical components.
7. Do not introduce unnecessary distributed infrastructure during the MVP.
8. Do not treat LLM-generated evaluations as authoritative security decisions.

If starting from an empty repository, use the following architecture.

## 3. Technology Stack

### Core

- Python 3.12+
- FastAPI
- Pydantic
- SQLAlchemy
- PostgreSQL
- SQLite for local development
- asyncio
- pytest

### LLM Integration

Implement a provider-independent LLM interface.

Support configurable environment variables:

- `LLM_BASE_URL`
- `LLM_API_KEY`
- `LLM_MODEL`
- `DATABASE_URL`
- `SANDBOX_BACKEND`

Provide a deterministic MockLLM for testing without external API dependencies.

### Infrastructure

- Docker
- Docker Compose
- OpenTelemetry
- Structured logging
- Git-based version management

Defer Kubernetes, distributed workers, Kafka, and GPU infrastructure until justified by measured workload requirements.

## 4. Repository Structure

    bounded-rsi/
    ├── src/
    │   └── bounded_rsi/
    │       ├── runtime/
    │       ├── feedback/
    │       ├── memory/
    │       ├── improvement/
    │       ├── meta_learning/
    │       ├── sandbox/
    │       ├── evaluation/
    │       ├── governance/
    │       ├── registry/
    │       ├── deployment/
    │       ├── observability/
    │       ├── storage/
    │       ├── providers/
    │       ├── api/
    │       └── config/
    ├── policies/
    │   ├── constitutional_rules.yaml
    │   └── risk_levels.yaml
    ├── benchmarks/
    ├── examples/
    │   └── recommendation_agent/
    ├── tests/
    │   ├── unit/
    │   ├── integration/
    │   ├── security/
    │   └── regression/
    ├── docs/
    ├── Dockerfile
    ├── docker-compose.yml
    ├── pyproject.toml
    ├── .env.example
    └── README.md

## 5. Phase 1 — Agent Execution Plane

Implement:

- AgentRuntime
- ContextBuilder
- ToolGateway
- SessionManager
- ExecutionTracer
- LLMProvider

AgentRuntime must accept a versioned agent configuration and execute tasks using the corresponding prompt, memory, tools, and workflow.

Every execution must produce a structured ExecutionTrace containing:

- execution_id
- agent_version
- input
- context references
- tool calls
- output
- execution status
- token usage
- latency
- estimated cost
- timestamps
- error metadata

Do not store hidden model reasoning. Store observable actions, tool calls, and externally available execution metadata.

Route all tool calls through ToolGateway.

The AgentRuntime must not receive unrestricted filesystem, network, database, or deployment access.

Acceptance criteria:

- Execute a complete agent task.
- Persist its execution trace.
- Support deterministic replay where dependencies permit.
- Reject unauthorized tool calls.
- Run tests without accessing an external LLM.

## 6. Phase 2 — Feedback and Memory Pipeline

Implement:

- FeedbackCollector
- FeedbackNormalizer
- FailureClassifier
- ExperienceExtractor
- MemoryManager
- ExperienceStore

Support feedback sources:

- Explicit user feedback
- Task execution results
- Ground-truth labels
- Tool errors
- Business metrics
- Human reviews
- Independent evaluation results

Separate observed facts from inferred lessons.

Every feedback event must retain provenance, confidence, source, timestamp, and associated agent version.

Implement memory types:

- Working Memory
- Episodic Memory
- Semantic Memory
- Failure Memory
- Candidate Strategy Memory

Treat external feedback and retrieved memories as untrusted data.

Introduce memory validation, deduplication, expiration, quarantine, and versioning.

Acceptance criteria:

- Convert raw execution traces into structured feedback.
- Retrieve relevant historical experiences.
- Quarantine suspicious or unverified experiences.
- Prevent feedback content from changing governance policies.
- Support deletion or invalidation of incorrect memories.

## 7. Phase 3 — Capability Improvement Engine

Implement:

- ImprovementPlanner
- FailureAnalyzer
- CandidateGenerator
- PromptOptimizer
- StrategyOptimizer
- ExperimentScheduler

The improvement engine must:

1. Analyze historical execution failures.
2. Identify a specific capability gap.
3. Generate a falsifiable improvement hypothesis.
4. Create one or more candidate configurations.
5. Associate each candidate with a baseline version.
6. Submit candidates for isolated experimentation.

Each candidate must include:

- candidate_id
- parent_version
- improvement hypothesis
- proposed configuration diff
- expected benefit
- affected components
- estimated evaluation cost
- risk classification
- required test coverage

Initially support only:

- Prompt optimization
- Memory retrieval optimization
- Tool selection strategies
- Declarative workflow changes

Production source code modification, permission modification, and model-weight updates are explicitly outside MVP scope.

The candidate generator must not have access to deployment credentials or protected evaluation data.

Acceptance criteria:

- Generate a candidate from observed failures.
- Produce a reproducible configuration diff.
- Associate candidates with their originating feedback.
- Enforce bounded candidate generation and experiment budgets.
- Prevent direct mutation of production configurations.

## 8. Phase 4 — Sandbox and Independent Evaluation

Implement:

- SandboxExecutor
- BenchmarkRunner
- IndependentEvaluator
- RegressionDetector
- ExperimentComparator

Run experiments in isolated environments with:

- Ephemeral execution state
- Restricted filesystem access
- Restricted network access
- Resource quotas
- Execution timeouts
- No production credentials
- No writable production volumes

Do not claim ordinary subprocess execution provides strong security isolation.

Use protected benchmark datasets that cannot be modified or inspected by the optimizer.

Evaluate candidates against a baseline using:

- Task success rate
- Output correctness
- Cost per successful task
- P50/P95 latency
- Tool execution reliability
- Safety violation rate
- Generalization performance
- Regression metrics

Separate development datasets from protected holdout datasets.

Use confidence intervals or equivalent statistical methods where applicable.

Repeatedly testing against protected benchmarks must be limited to reduce adaptive overfitting.

LLM-as-a-judge may provide supplementary evaluation but must not be the sole acceptance criterion for security-sensitive changes.

Acceptance criteria:

- Compare baseline and candidate versions.
- Reject candidates that violate hard constraints.
- Reject inconclusive improvements when evidence is insufficient.
- Detect performance regressions.
- Preserve experiment reproducibility and auditability.

## 9. Phase 5 — Governance Kernel

Build an independent Governance Kernel inspired by MAREF.

Implement:

- PolicyEngine
- RiskClassifier
- ApprovalGate
- GovernanceFSM
- CircuitBreaker
- BudgetController
- AuditLogger
- SafetyInvariantChecker

Governance must operate independently from the optimization engine.

### Risk Levels

**L0 — Session changes**

- Temporary context updates
- Automatically permitted within configured limits

**L1 — Memory changes**

- Validated memory updates
- Automatically permitted with provenance and policy checks

**L2 — Agent configuration changes**

- Prompt, retrieval, and declarative strategy changes
- Require independent evaluation and policy approval

**L3 — High-risk changes**

- Tool implementations, executable workflows, production source code
- Require explicit human approval
- Disabled in the initial MVP

**L4 — Protected changes**

- Core objectives
- Authorization rules
- Safety invariants
- Protected evaluator integrity
- Audit integrity
- Permission boundaries

Agents must never autonomously modify L4 components.

### Candidate Lifecycle

Implement the following finite state machine:

    PROPOSED
        -> VALIDATED
        -> SANDBOXED
        -> EVALUATED
        -> APPROVED
        -> CANARY
        -> DEPLOYED

Alternative states:

    REJECTED
    FAILED
    QUARANTINED
    ROLLED_BACK
    AWAITING_APPROVAL

Enforce valid state transitions using transactional updates and optimistic concurrency control.

No component may bypass required intermediate states.

### Protected Trust Boundary

Governance policies must be mounted or served from an externally controlled, read-only source.

The optimizer must not have permission to modify:

- Governance policies
- Evaluation datasets
- Approval records
- Deployment credentials
- Audit records
- Resource limits
- Core objectives

Validate policy version and candidate digest at deployment time.

Acceptance criteria:

- Reject unauthorized state transitions.
- Prevent self-approval.
- Reject tampered approval records.
- Prevent approval replay against different candidate versions.
- Trigger circuit breakers when risk thresholds are exceeded.
- Fail closed when required governance services are unavailable.

## 10. Phase 6 — Controlled Deployment

Implement:

- VersionRegistry
- ArtifactStore
- DeploymentController
- CanaryManager
- RollbackManager
- RuntimeMonitor

Use immutable agent versions.

Every deployed version must reference:

- Parent version
- Candidate artifact digest
- Configuration
- Evaluation report
- Policy version
- Approval record
- Deployment history

Support:

- Baseline deployment
- Candidate shadow testing
- Canary deployment
- A/B experimentation
- Automatic rollback
- Manual promotion
- Manual emergency stop

Shadow execution must not duplicate external side effects.

Separate deployment permissions from improvement and evaluation permissions.

Ensure atomic version promotion.

Rollback must restore the previous compatible configuration. External side effects must have explicit compensation or recovery procedures where applicable.

Acceptance criteria:

- Deploy an independently approved candidate.
- Route limited traffic to a candidate.
- Detect online regressions.
- Automatically stop or roll back an unhealthy candidate.
- Prevent unapproved artifacts from entering production.

## 11. Phase 7 — Bounded Meta-Learning

Implement:

- MetaLearner
- ImprovementHistory
- OptimizationStrategyRegistry
- ExperimentBudgetOptimizer
- ConvergenceMonitor

The meta-learning layer should learn which improvement strategies are effective.

Initially optimize only:

- Candidate selection
- Experiment prioritization
- Optimization strategy selection
- Experiment budget allocation
- Search termination criteria

Track:

- Candidate acceptance rate
- Verified improvement per experiment
- Improvement per dollar
- Regression frequency
- Time to successful improvement
- Performance across different task categories

The MetaLearner must not modify evaluation objectives, safety constraints, approval requirements, or permission boundaries.

Implement:

- Maximum iterations
- Maximum recursion depth
- Maximum experiment budget
- Minimum improvement threshold
- Diminishing-return detection
- Oscillation detection
- Emergency termination

Treat improvement strategies as versioned artifacts subject to independent evaluation and governance.

Do not implement unrestricted self-modifying executable code.

Acceptance criteria:

- Learn which candidate-generation strategies perform better.
- Demonstrate improved optimization efficiency on held-out tasks.
- Reject meta-strategy changes that weaken hard constraints.
- Terminate recursive improvement when evidence of progress disappears.

## 12. Phase 8 — Governance Improvement Loop

Introduce a separate, optional governance optimization loop.

Optimize only explicitly permitted detection parameters:

- False-positive reduction
- False-negative reduction
- Risk classification accuracy
- Strategy drift monitoring

Use externally defined safety constraints.

Governance optimization candidates must be reviewed by an independent authority outside the capability optimization loop.

No governance optimizer may approve its own changes.

Introduce a convergence monitoring interface.

Do not claim mathematical convergence or Lyapunov stability unless the necessary assumptions and proofs are established.

Consider TLA+ modeling for:

- Candidate lifecycle correctness
- Approval integrity
- Permission separation
- Concurrent deployment transitions
- Rollback safety

Formal verification of a state-machine model must not be represented as proof of complete system safety.

## 13. Core Data Models

Create persistent models for:

- AgentVersion
- ExecutionTrace
- FeedbackEvent
- Experience
- MemoryRecord
- ImprovementProposal
- Candidate
- Experiment
- EvaluationReport
- GovernanceDecision
- ApprovalRecord
- Deployment
- ImprovementStrategy
- AuditEvent

Use typed schemas, database constraints, and explicit version relationships.

Support end-to-end lineage:

    ExecutionTrace
      -> FeedbackEvent
      -> ImprovementProposal
      -> Candidate
      -> Experiment
      -> EvaluationReport
      -> GovernanceDecision
      -> ApprovalRecord
      -> Deployment
      -> AgentVersion

Audit records must be append-only from the perspective of application identities. Use externally controlled storage and access policies for stronger audit integrity.

## 14. API Design

Implement authenticated APIs:

- `POST /v1/tasks/execute`
- `POST /v1/feedback`
- `POST /v1/improvements/propose`
- `POST /v1/candidates/{id}/evaluate`
- `POST /v1/candidates/{id}/approve`
- `POST /v1/candidates/{id}/reject`
- `POST /v1/deployments`
- `POST /v1/deployments/{id}/rollback`
- `POST /v1/system/pause`
- `GET /v1/agents/versions`
- `GET /v1/experiments/{id}`
- `GET /v1/metrics`
- `GET /v1/audit`

Implement separate identities and permissions for execution, optimization, evaluation, approval, deployment, and administration.

State-changing endpoints must support idempotency and authorization checks.

## 15. Example Application — Self-Improving Recommendation Agent

Build a recommendation agent as the reference workload.

Use a synthetic game catalog and deterministic simulated user profiles.

Initial capabilities:

- Understand user preferences.
- Retrieve candidate games.
- Rank recommendations.
- Decide whether to recommend, request clarification, or return no recommendation.
- Collect structured feedback.

Improvement cycle:

1. Execute baseline recommendation tasks.
2. Collect simulated user feedback.
3. Analyze recommendation failures.
4. Generate candidate recommendation strategies.
5. Evaluate candidates on protected user profiles.
6. Apply governance constraints.
7. Deploy approved configurations to simulated canary traffic.
8. Detect regressions and roll back when necessary.

Evaluate:

- Recommendation relevance
- NDCG@K
- Recall@K
- User preference satisfaction
- Recommendation diversity
- Unnecessary recommendation rate
- Decision quality
- Latency
- Cost

Do not optimize engagement alone.

Keep simulator feedback separate from real-world user feedback. Do not present synthetic improvements as validated production results.

## 16. Security and Regression Test Requirements

Create tests for:

- Feedback poisoning
- Prompt injection through memory
- Reward manipulation
- Evaluation dataset leakage
- Unauthorized tool execution
- Self-approval attempts
- Policy modification attempts
- Unauthorized deployment
- Invalid state transitions
- Concurrent candidate promotion
- Artifact tampering
- Approval replay
- Resource exhaustion
- Recursive improvement without progress
- Regression after deployment
- Audit record mutation

Include failure-injection tests.

Security-critical tests must pass before any deployment functionality is enabled.

## 17. MVP Deliverables

The MVP must provide:

- Runnable local application
- Mock LLM provider
- Configurable external LLM provider
- Persistent execution traces
- Feedback and experience pipeline
- Versioned candidate configurations
- Independent evaluation
- Governance FSM
- Approval workflow
- Controlled deployment
- Automatic rollback
- Recommendation agent demonstration
- Integration and security tests
- Architecture documentation

Provide a CLI demonstration that executes the complete improvement loop.

    rsi demo --iterations 5 --provider mock

The demonstration must show:

- Baseline execution
- Feedback ingestion
- Candidate generation
- Independent evaluation
- Governance approval or rejection
- Version promotion
- Regression detection
- Rollback
- Complete audit lineage

All improvement claims must be based on measured results, not hardcoded simulated success messages.

## 18. Non-Goals

Do not implement in the initial MVP:

- Foundation model training
- Unrestricted self-modifying code
- Autonomous permission expansion
- Autonomous modification of protected goals
- Production Kubernetes orchestration
- Fully decentralized multi-agent governance
- Unbounded recursive execution
- Claims of guaranteed intelligence growth

## 19. Definition of Done

The implementation is complete when:

1. The full feedback-to-deployment loop runs end to end.
2. At least one measurable candidate improvement can be demonstrated against a baseline on held-out tasks.
3. An inferior candidate is rejected.
4. An unsafe candidate is rejected.
5. An unauthorized deployment attempt fails.
6. A simulated online regression triggers rollback.
7. Every deployed version has complete, verifiable lineage.
8. All security and integration tests pass.
9. The system can operate without an external LLM using deterministic test providers.
10. Documentation describes actual capabilities, limitations, and unresolved risks.

## 20. Execution Order

Begin with repository inspection and documentation.

Then implement Phases 1–6 as the MVP.

Deliver a working recommendation-agent demonstration before implementing Phases 7–8.

After each phase:

- Run relevant tests.
- Update the implementation plan.
- Record architectural decisions.
- Report completed work and remaining limitations.

Do not silently skip failing tests or weaken governance constraints to make demonstrations pass.

Start implementation now.