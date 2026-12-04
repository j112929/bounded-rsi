# Bounded RSI 2.0

Runnable local reference implementation for bounded agent improvement. Python 3.12+, FastAPI, Pydantic and SQLAlchemy. The deterministic recommendation workload runs without an external LLM.

## Isolated dual-loop continuation

An opt-in five-service implementation now adds separate stores/tokens and a runtime with read-only routing, Ed25519 evaluation/approval/snapshot receipts, protected external holdouts, learned candidate selection with no-progress termination, and governance publication/regression rollback. The original local API remains compatible. See [isolated dual-loop guide](docs/ISOLATED_DUAL_LOOP.md) for deployment, measured demonstrations and exact boundaries.

See [adaptive capability strategies](docs/CAPABILITY_STRATEGIES.md) for failure-driven candidate generation, contextual history, retrieval-size experiments and reduced holdout queries.

The [bounded multi-policy system](docs/POLICY_SYSTEM.md) adds a typed plugin registry, six proposal-only policies, deterministic/contextual routing, composition, independent meta evaluation and reproducible cost-accounted benchmarks. It is off by default under an externally pinned feature gate.

## Run

```bash
python -m venv .venv
.venv/bin/pip install -e '.[test]'
.venv/bin/pytest -q
.venv/bin/rsi demo --iterations 5 --provider mock
```

Each demo creates a fresh persistent SQLite database and prints measured JSON results. It executes baseline tasks, records simulator feedback, generates configuration candidates, independently evaluates them, approves and promotes a good candidate with separate simulated identities, measures an online regression, rolls back, and verifies the audit chain. Inferior, inconclusive and unsafe candidates are rejected. The optimizer's attempted deployment fails.

Measured synthetic benchmark: baseline preference satisfaction 0.50, preference-ranking candidate 1.00, reversed-ranking candidate 0.25. These are deterministic simulator results, not evidence of production effectiveness. A synthetic stale-preference scenario causes the promoted candidate to score 0 versus baseline 1 and triggers rollback. The demo deliberately exercises strategies to validate controls; it does not claim autonomous intelligence growth.

## API

Initialize the baseline, configure external identities and signing secret, then run one worker:

```bash
.venv/bin/rsi init
export RSI_POLICY_PATH="$PWD/policies/constitutional_rules.yaml"
# Set RSI_IDENTITIES and RSI_APPROVAL_SECRET using your secret manager; see .env.example.
.venv/bin/uvicorn bounded_rsi.api:from_env --factory --host 0.0.0.0 --port 3000 --workers 1
```

Every endpoint requires `Authorization: Bearer TOKEN`. Every mutation requires `Idempotency-Key`. Request bodies wrap fields in `{"payload": {...}}`. Keys are scoped to the authenticated identity; reuse with different contents fails. Deployment is disabled by default. After running all security and integration tests, a trusted operator may set `RSI_ENABLE_DEPLOYMENT=true`. This flag is an operator gate, not cryptographic attestation of test results.

| Endpoint | Role | Payload |
| --- | --- | --- |
| POST /v1/tasks/execute | execution | profile, e.g. `{"genre":"puzzle"}` |
| POST /v1/feedback | execution | trace_id, score, optional source/content |
| POST /v1/improvements/propose | optimization | baseline_id, feedback_ids, optional diff |
| POST /v1/candidates/{id}/evaluate | evaluation | empty |
| POST /v1/candidates/{id}/approve | approval | report_id |
| POST /v1/candidates/{id}/reject | approval | empty |
| POST /v1/deployments | deployment | candidate_id, approval_id, optional fraction (max 0.25) |
| POST /v1/deployments/{id}/promote | deployment | empty |
| POST /v1/deployments/{id}/rollback | deployment | empty |
| POST /v1/deployments/{id}/observations | evaluation | baseline_scores, candidate_scores (at least 20 paired observations) |
| POST /v1/system/pause | administration | empty |
| GET /v1/agents/versions | authenticated | — |
| GET /v1/experiments/{id} | evaluation/approval/administration | — |
| GET /v1/metrics | authenticated | — |
| GET /v1/audit | administration | — |

Tokens must map to unique names and exactly one role. Environment startup requires random tokens of at least 32 characters. Approval signing secrets must be at least 32 bytes. Persist that secret outside the optimizer to preserve approval verification across restarts. External feedback cannot assert verification. Online observation submission is a trusted evaluation operation; labels must come from a trustworthy source.

`LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `DATABASE_URL` and `SANDBOX_BACKEND` are configurable. `LLM_MODEL=mock` uses MockLLM; another value uses an OpenAI-compatible HTTP provider for explanations. Ranking remains deterministic. External provider costs are unknown (trace metadata marks them unknown); no fabricated price estimate is used. Live external-provider behavior is not tested.

## Boundaries and limitations

- Local single-process MVP. API roles, independent actors, digest checks, HMAC approvals, lifecycle CAS and production-pointer CAS enforce application controls. Python modules and the shared database are **not separate security domains**. Never give untrusted optimizer code this process, database credentials or filesystem access.
- The only sandbox backend is a quota-limited, timeout-bounded pure simulator. It runs no arbitrary generated code and no side effects. Other backends fail closed. Production untrusted-code isolation requires a separate hardened container/VM service with independently enforced network, CPU, memory and filesystem quotas.
- Holdout ownership is separated in module/API design, with persisted evaluation budgets and aggregate reports. The optimizer cannot retrieve profiles through the API. Source/host access can reveal this synthetic benchmark; strong evaluator isolation and real protected datasets remain deployment work. Aggregate reports still leak information; budgets limit repeated queries.
- Mount policies read-only under external control. The local policy engine pins their bytes and fails closed on changes or unavailability. The repository itself is not an externally controlled policy authority.
- SQLite audit UPDATE/DELETE operations are blocked by database triggers; hash chains detect content changes. Database owners can drop triggers or truncate history. PostgreSQL production needs externally managed append-only grants/storage; this local implementation does not provision those grants. External audit anchoring is not implemented.
- One immutable artifact table stores typed payloads and foreign-key lineage. States and control pointers are mutable with revisions. Configurations are immutable through the application API; a database administrator can alter records. There is no migration system yet; initialize a fresh database for schema changes.
- Latencies are measured for the pure simulator, cost is zero there, and tool reliability is unmeasured in evaluation. Safety rates cover output constraints only. Descriptive normal intervals on fixed synthetic profiles do not establish real-world generalization or security.
- Canary assignment is deterministic by request key and supports bounded A/B traffic. Shadow comparison runs only the pure simulator. No external effects are duplicated. Real tools will need explicit compensation procedures before deployment support.
- In-process execution uses a fixed catalog tool. No arbitrary filesystem/network/deployment tools are exposed to the agent. Trusted application services retain database access; deploy separate service accounts/processes for stronger least privilege.
- The legacy meta/governance modules retain their original proposal-only behavior. The isolated protocol connects measured strategy selection and independently signed publication for both loops; only detector thresholds are mutable and external hard limits remain pinned. No convergence proof or formal system-safety claim is made.
- Docker image build and read-only, non-root container demonstrations passed with SQLite and PostgreSQL 16. The full API/security suite uses SQLite; Legacy single-service Compose orchestration and PostgreSQL-specific security grants are not validated; the isolated five-service Compose topology has its own verification script and report. Mock providers and API flows are tested locally. TLS termination, shared rate limiting, bounded HTTP ingress, durable key rotation, backup/recovery, multi-worker audit ordering and production monitoring are outstanding.

## Infrastructure and observability

`Dockerfile` runs as a non-root user. Compose mounts policy read-only and uses PostgreSQL; set `POSTGRES_PASSWORD` and create `.env` from `.env.example` before starting. Initialize a baseline with `docker compose run --rm api rsi init` once the database is healthy. Compose is local infrastructure, not hardened production separation.

OpenTelemetry API spans instrument agent execution; configure an SDK/exporter externally to export them. `bounded_rsi.observability.configure_logging()` provides a JSON logging formatter; database audit events are the primary persistent operational record. No hidden model reasoning is stored.

See [implementation plan](docs/IMPLEMENTATION_PLAN.md), [architecture](docs/ARCHITECTURE.md) and [verification](docs/VERIFICATION.md).

## Harness optimization (opt-in)

The existing policy registry now supports `HarnessOptimizationPolicy`: versioned decision graphs, guarded decision reuse, callback substitution, bounded graph mutations, independent replay/holdout/sandbox gates and signed approval/rollback. Existing roots remain disabled; `rsi provision-isolated --directory isolated-state/harness --enable-harness` enables shadow mode with automatic promotion forbidden.

Run the disposable two-generation demonstration with `rsi harness-demo --directory /tmp/new-harness-demo --simulate-external-authority --output /tmp/harness-report.json`. It uses metered MockLLM callbacks and the existing read-only tool gateway. See [design, operation and measured limitations](docs/harness-optimization-policy.md) and [captured benchmark](docs/harness-benchmark.json). Word-count reductions are measured; real-model speed and cost improvements are unverified.

## Policy documentation

See the [complete policy catalog](docs/policies/README.md) for all seven registered improvement policies, exact proposal algorithms, runnable examples, configuration defaults, evaluation limits and source/test links. The catalog also explains routing, bounded meta optimization, governance thresholds and external rule ownership.

## Research and contributions

Run the reproducible routing sensitivity matrix to compare four policy-selection approaches under shared resource ceilings. The report includes settings where adaptation brought no benefit, plus the measured Harness tradeoffs. [Benchmark protocol](benchmarks/README.md) · [Technical report](docs/TECHNICAL_REPORT.md) · [Contributing](CONTRIBUTING.md)

## Verified CPU experiment

The additive baseline and frontier library pins evaluation cohorts and binds approved promotions to a revision. Reuse a locally built project image and run the experiment from the repository root:

```sh
docker build -t bounded-rsi:isolated .
docker build -t bounded-rsi:verified-cpu benchmarks/verified-cpu
python benchmarks/verified-cpu/run.py \
  --image "$(docker image inspect --format '{{.Id}}' bounded-rsi:verified-cpu)" \
  --source-commit "$(git rev-parse HEAD)" --simulate-external-authority
```

The demo uses two fixed cases and a disposable database. The Docker daemon must see the checkout's filesystem for the evaluator mount. [Reference audit, trust boundaries and schema setup](docs/architecture-gap-analysis.md)

Run the opt-in verified native loop through the original five service APIs:

```sh
python -m bounded_rsi.isolated.verified_loop \
  --source-commit "$(git rev-parse HEAD)" --simulate-external-authority
```

The disposable CPU demo evaluates two successive proposals against the original and deployed configurations. Its trusted operator simulates the separate human approval step. [2.1 integration and limits](docs/architecture-gap-analysis.md#21-native-service-path)
