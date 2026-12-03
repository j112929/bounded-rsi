# Verification

Executed locally on Python 3.12 with SQLite and MockLLM:

- Execution/replay, restricted gateway, structured failure traces.
- Provenance, invalid score rejection, memory quarantine/deduplication/invalidation.
- Allowlisted configuration deltas; rejection of permissions, tools, source code and policy changes.
- Independent evaluation, held-out synthetic improvement, inferior/inconclusive rejection, holdout quotas.
- Self-approval/evaluation denial; HMAC tampering, candidate/report tampering, approval replay denial.
- Invalid lifecycle transitions and stale-revision concurrent updates rejected.
- Unauthorized deployment, disabled deployment, policy unavailability and pause fail closed.
- Transaction failure injection rolls back audit effects; SQLite blocks audit mutation.
- End-to-end authenticated API, idempotency replay/conflict, feedback verification spoof denial, protected experiment read denial.
- Deterministic canary assignment, promotion lineage, measured regression rollback and pure shadow comparison.
- Meta iteration/depth/budget/oscillation/emergency termination and protected strategy/governance parameter rejection.

Run `.venv/bin/pytest -q`. Test count and final result are recorded in IMPLEMENTATION_PLAN.md.

`rsi demo --iterations 5 --provider mock` prints measured results and persists artifacts. Synthetic acceptance is not production effectiveness. A fixed synthetic population supplies descriptive confidence intervals only.

Additional verification: Docker image built successfully using the Cloud proxy CA as a temporary BuildKit secret with TLS verification retained. Read-only, non-root containers ran the complete measured demonstration with SQLite and PostgreSQL 16; audit chains and regression rollback were verified. Container testing exposed policy-file read permissions, which were fixed in the Dockerfile. See container-verification.json.

Not verified for the legacy deployment: real LLM responses, single-service Compose orchestration, PostgreSQL-specific security grants, hostile-code isolation, distributed concurrency, real-user outcomes, external authority/key-management infrastructure. No formal verification was performed. These are explicit remaining limitations, not waived security checks.

## Isolated dual-loop continuation

The expanded suite contains 57 tests, including independent HTTP processes, two consecutive capability improvements, learned selection and no-progress termination, governance false-positive/false-negative evaluation, actual published runtime behavior, read-only runtime routing credentials, cross-role denial, asymmetric signature tampering, expiry, cross-loop stale evidence, atomic concurrent activation, signed automatic rollback, feedback poisoning, service/root-owned stores, append-only records, failure injection and restart-persistent evaluation/proposal budgets. The full suite passed; the five runtime/dual-loop cases were rerun after routing catalog calls through ToolGateway and passed. One upstream Starlette/httpx deprecation warning remains.

The Docker check independently verifies the opt-in five-container topology, read-only root, private-key/holdout absence from optimizer and runtime, blocked Internet egress, actual cross-service publication and runtime output, governance alerts and signed rollback preserving the other loop. See isolated-container-verification.json for the final recorded result. An ephemeral trusted operator container drives internal HTTP because this Cloud executor cannot reach the daemon's published loopback ports. Initial resource exhaustion was resolved by deleting this task's superseded images/build caches; failed runs were not counted as passing evidence.

No external KMS/HSM, external audit anchoring, hostile-code sandbox or production generalization is asserted. See ISOLATED_DUAL_LOOP.md for deployment boundaries.

## Adaptive capability strategy continuation

64 tests passed. New cases cover failure-driven priority changes, observable input/output diagnosis, injection-shaped feedback, configuration-scoped history, discounted compatible outcomes, bounded retrieval deltas, no-op/duplicate suppression, pending evaluations, two-query independent improvement and poisoning that still fails the external approval gate. A measured CLI demonstration and comparison JSON record the same synthetic final score with fewer holdout queries. Existing security and legacy-flow tests passed. Container topology is unchanged; this continuation was verified through the native independent HTTP services, not a fresh container rollout.

## Bounded multi-policy system

88 tests passed with one existing upstream deprecation warning. Added coverage for typed contracts and version registration/discovery; deterministic/conditional-UCB routing; no causal credit from composite or unverified history; sequential/parallel/hierarchical composition; protected-diff rejection and failed-generation consumption; single resource reservation under stateful estimation; isolated policy publication, statistics and lineage; ineffective prompt rejection; old signed-candidate compatibility; meta proposal-only evaluation, protected-field/ceiling denial, separately disabled promotion and explicitly authorized reversible test promotion; historical replay as a separate non-authoritative signature domain; and reproducible positive/negative matched-budget qualification.

Baseline scoring and all Meta development calibration are charged. The 512-episode fixture shows amortized efficiency improvement; a short 40-episode fixture and a tight budget do not qualify. Static/single/adaptive/meta share explicit calibration, operating and end-to-end ceilings; actual consumption and elapsed times are reported separately. The result digest excludes timing noise and freezes Meta selection before holdout.

A fresh Docker image passed `python deploy/verify_isolation.py --policy-system`, including framework/source-manifest pinning across installed packages, a real policy publication, verified outcome statistics, independent meta evaluation without activation, disabled meta promotion, diagnostic replay and existing runtime/governance rollback checks. The check uses a trusted operator container and cleans up its own project. See policy-container-verification.json.

No real-provider optimization, production generalization, secret synthetic fixture claim, arbitrary-code isolation, external audit anchoring or automatic production rollout is asserted. See POLICY_SYSTEM.md for scope and release gates.

## Harness optimization extension

Run `python -m pytest -q` (113 tests, including 25 Harness cases), `python -m compileall -q src` and `python -m pip check`. Harness tests cover actual omitted callbacks/native receipts, reuse/fallback/expiry and changed context/schema/model/prompt/auth/tenant; malicious tool outputs; non-idempotent effects and missing causal contracts; six constrained mutation operators; protected human approval; sample/usage/budget rejection; fresh mutable-gateway detection beyond deterministic replay; two service-isolated policy generations and chained rollback. Existing legacy and multipolicy behavior remains covered by the full suite.

`python deploy/verify_isolation.py --harness` passed on the rebuilt existing five-role image: [captured report](harness-container-verification.json). It tests real container mount/network/credential boundaries, independent signed evaluation, externally simulated approval, default shadow execution, two generations and rollback. The temporary Compose project is removed in a finally block. Host/Docker administrators remain trusted; this is not an arbitrary-code sandbox.

[Benchmark data](harness-benchmark.json) and [design/operation](harness-optimization-policy.md) explain the measured mock-provider results and limitations. No fabricated latency improvement, paid-provider cost saving, formal-equivalence proof or autonomous production rollout is asserted.
