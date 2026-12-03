# Implementation plan

Repository inspection: empty workspace, no source or existing functionality to preserve.

1. Execution plane: typed immutable configurations, restricted gateway, mock/external provider, persistent observable traces and replay. Verify offline execution and denial.
2. Feedback/memory: provenance, normalization, quarantine, expiry, deduplication and invalidation. Verify poisoning boundaries.
3. Improvement: bounded declarative candidates with baseline and feedback lineage. Verify forbidden fields and exhaustion.
4. Evaluation: independent deterministic recommendation benchmark, paired confidence interval, regression checks, limited holdout access. Verify inferior/inconclusive rejection. Local simulator is not an untrusted-code sandbox.
5. Governance: separate identities, fail-closed policy, signed approvals, digest binding, transactional CAS lifecycle and audit. Verify replay, tampering, self approval and concurrency.
6. Deployment: immutable versions, canary routing, atomic promotion, pause and regression rollback. Verify complete measured CLI loop and authenticated API.

Phases 7–8 follow a working MVP; no autonomous governance changes or executable self-modification.

Status: planning complete; implementation pending. Each phase will record verification here.

## Phase progress

1. Execution plane complete for fixed recommendation workload. Offline execution/replay and unauthorized gateway tests passed.
2. Feedback and memory complete locally: provenance, finite normalization, fact/lesson separation, quarantine, TTL, deduplication, invalidation, untrusted context. Unit and poisoning tests passed.
3. Declarative candidate pipeline complete: baseline/feedback lineage, hypotheses, typed deltas, risk and persisted budgets. Protected changes rejected in tests.
4. Independent simulator evaluation complete: bounded holdout usage, baseline comparison, measured NDCG/recall/satisfaction/latencies, descriptive intervals and rejection of inferior/inconclusive candidates. Strong untrusted-code isolation is intentionally not implemented; unsupported backends fail closed.
5. Local governance kernel complete: deterministic policy pinning, transactional CAS lifecycle, separated API roles, HMAC approval binding, pause, budgets and SQLite audit protections. Security tests passed before demo deployment was exercised.
6. Local deployment loop complete: version registry, lineage verification, bounded canary assignment, manual promotion, pure shadow comparison, online observation and regression rollback. CLI and API integration tests passed.

Working recommendation demonstration delivered before Phases 7–8 work. Measured synthetic scores: baseline 0.50, candidate 1.00, inferior candidate 0.25. Synthetic online drift triggers rollback (baseline 1.00 versus candidate 0.00).

7. Experimental bounded meta-learning interfaces implemented and tested for history scoring, proposal versioning, prioritization and termination. Strategy activation and measured held-out optimization-efficiency claims are deferred pending independent authority integration.
8. Optional governance proposal/measurement interface implemented and tested. External constraints/review are required; no policy publishing path or convergence claim. Formal modeling remains deferred.

Production hardening is outstanding: separate processes/accounts for optimizer/evaluator/governance/deployment, strong sandbox backend, externally protected holdout/policies/audit, PostgreSQL grants/integration, ingress limits, key rotation, migrations and multi-worker verification. See README for precise boundaries.

Final verification: **39 tests passed**, with one upstream Starlette/httpx deprecation warning. Python compilation and pip dependency checks passed. Docker image build and complete read-only/non-root container demonstrations passed on SQLite and PostgreSQL 16. Container source policies have root-owned read-only permissions. Temporary test database/container/network were cleaned up. See docs/demo-result.json and docs/container-verification.json.

## Dual-loop continuation plan

1. Add an opt-in isolated service topology alongside the compatible local API: separate optimizer, evaluator, external approval authority and deployment processes with separate data volumes and bearer credentials. Optimizers receive no signing keys, holdouts or production database credentials.
2. Use Ed25519 signed evaluator reports, authority approvals and deployment snapshots. Bind loop, candidate digest, baseline revision, root digest, evaluation and expiration. Atomically consume approvals and reject stale/replayed artifacts.
3. Persist safety feedback and versioned governance candidates; evaluate detector accuracy/FPR/FNR on private labels under immutable external limits. Publish only independently approved detection parameters, with rollback.
4. Connect measured feedback to bounded strategy selection. Orchestration may propose/evaluate, but must stop for an external approval rather than holding authority credentials.
5. Verify real HTTP process boundaries, container filesystem/credential separation, adversarial cross-loop attempts, replay/concurrent deploy, drift rollback and no-progress termination. Preserve original API and CLI.

## Dual-loop continuation implementation

- Added five isolated service roles (four control-plane roles plus runtime), each with its own database and scoped credential. Optimizer/runtime receive no signing keys or holdouts. Runtime's deployer credential is read-only routing only.
- Added Ed25519 evaluator, authority and deployment signatures; domain/root/loop/candidate/baseline/benchmark/expiry bindings; immutable digest-addressed artifacts and append-only local audit. Authority/deployer recheck immutable hard constraints.
- Added actual task execution from signed deployed routes with separate trace storage; both capability configuration and governance risk-alert threshold affect runtime behavior.
- Connected candidate exploration and signed-result history to subsequent strategy selection. Measured two successive capability improvements (0.25 → 0.75 → 1.00), then no-progress termination after three trials. Iteration/evaluation budgets persist across restarts and cannot be reset with candidate IDs.
- Connected safety feedback, versioned threshold candidates, independent protected-label evaluation, external signed approval, canary/promotion and signed automatic rollback. Neither optimizer can approve/deploy or change permission/objective/approval fields.
- Added cross-loop stale-evidence rejection via global revision, atomic approval consumption, concurrent activation tests, failure atomicity, role/root storage ownership and container boundary checks.

The old local API/demo remain compatible and retain their shared-process limitations. New service separation is opt-in. Production external audit anchoring, independent root/key provisioning, revocation/rotation, real labeled data, TLS/rate limiting, strong arbitrary-code isolation, migrations and HA remain outside this reference deployment. See ISOLATED_DUAL_LOOP.md for exact capabilities and limitations.

Continuation verification complete: **57 tests passed**; five runtime/dual-loop cases rechecked after ToolGateway integration and passed. Python compilation/dependency checks passed. Five-container integration passed, including actual published runtime output, governance alert updates, scoped routing credentials, read-only root, absent private keys/holdouts, blocked Internet egress, signed publication/automatic rollback and preserved other-loop configuration. All temporary Compose projects were removed. See dual-loop-result.json and isolated-container-verification.json.

## Capability strategy continuation

Add an opt-in adaptive planner while preserving the existing protocol/default planner. Analyze structured development feedback for the current capability configuration, generate bounded ranking/clarification/retrieval deltas, filter no-op and already proposed configurations, and prioritize candidates with contextual signed outcomes. Raw feedback guides search only; it never authorizes a change. Add explainable proposal metadata and verify fewer holdout queries on the synthetic workload without weakening independent gates.

Capability strategy continuation complete: adaptive-v1 is available via `planner=adaptive` and the CLI demo flag. Added structured failure diagnosis, bounded retrieval-size candidates, contextual outcome history, explainable selection, duplicate/no-op filtering, pending-evaluation status and exhausted-search termination. Legacy API defaults are preserved. **64 tests passed** (one existing upstream deprecation warning); compilation and dependency checks passed. Measured synthetic query comparison: adaptive reaches success rate 1.00 after 2 evaluations, legacy after 4; adaptive stops at 2 total capability queries versus legacy's 7 including no-progress trials. No production/generalization or retrieval-improvement claim is made. See CAPABILITY_STRATEGIES.md and capability-strategy-comparison.json.

## Multi-policy system implementation plan

Repository analysis: reuse AgentConfig/recommend and ToolGateway for execution; AdaptivePlanner for structured failure analysis; Repository for immutable artifacts, audit, transactions and budgets; existing signed independent evaluator/authority/deployer protocol for candidate lineage, approval, canary and rollback. Keep legacy/adaptive planners unchanged behind an externally pinned feature flag.

Phases:
1. Typed ImprovementPolicy contract, versioned registry/discovery, six bounded declarative policies, proposal-only vertical slice through existing independent evaluation.
2. Deterministic/contextual-bandit routing, bounded sequential/parallel/hierarchical composition, contextual signed outcomes, replay and consumption statistics.
3. Proposal-only meta-routing candidates with explicitly authorized fields and external ceilings; protected independent meta evaluation and promotion gates off by default.
4. Reproducible equal-budget static/single/adaptive/meta benchmarks with disjoint development/holdout workloads, regression/security tests, observability and architecture documentation. Rollout stays disabled without verified matched-budget improvement.

Each phase includes tests; no generated executable code, optimizer access to holdouts/signing keys, automatic production promotion or mutable hard limits.

## Multi-policy phase results

1. Completed typed ImprovementPolicy contexts/candidates/estimates/outcomes, immutable name/version registration, allowlisted installed-plugin discovery and six bounded declarative built-ins. Contract, unsafe-diff and plugin tests passed.
2. Completed deterministic routing, evidence-gated contextual UCB, sequential/parallel/bounded hierarchical composition, persisted plans/outcomes/statistics, read-only diagnostic replay and independent rejection of ineffective/regressive candidates. A policy candidate retains source-version/plan lineage through signed publication and rollback.
3. Completed bounded router/composition/candidate-allocation/experiment-planning meta proposals. Independent protected episodes compare routers without mutation, enforce category regressions and consumption evidence, and use persisted trial limits. Meta evaluation and promotion are separate external gates; both default off. Tests explicitly simulate promotion authority only on temporary roots and verify reversibility.
4. Completed reproducible four-arm benchmark, including baseline scoring and full meta-calibration overhead under common ceilings. At seed 7, 512 episodes and budget 4: static 0.25, fixed-policy 0.75, adaptive 0.875, bounded meta 1.00. Actual total units 512/1536/1792/2006 share a common 2292-unit ceiling. Short-horizon and too-tight-budget cases fail qualification; benchmark output never grants production authority.

Final verification: **88 tests passed**, one existing upstream Starlette/httpx deprecation warning. Compilation and dependency checks passed. Rebuilt five-container verification passed with multi-policy metadata/source pinning, independently evaluated meta candidates, disabled meta promotion, replay-domain separation, runtime behavior, role/filesystem/network isolation and rollback. Controller resource reservations are charged once before execution, including a stateful-estimator failure-injection check. Temporary verification containers/networks were removed. Existing roots, legacy/adaptive API behavior and old signed-candidate shapes remain supported.

See docs/POLICY_SYSTEM.md, benchmarks/policy-system-v1.json and docs/policy-container-verification.json. This is a fixed-workload reference implementation with reviewed plugins; genuine private production datasets, broader prompt/memory/skill semantics, untrusted-code sandboxes, external key/audit infrastructure and root-epoch migrations remain deployment work. No autonomous production activation or safety/convergence guarantee was introduced.

## Harness optimization continuation

Phase 0 complete: repository/reference analysis and design in harness-optimization-policy.md. Implement the smallest graph/reuse/substitution vertical slice first, then six constrained mutations, independent replay/live/adversarial evaluation, versioned recursive promotion/rollback, bounded metrics and a measured mock-provider demonstration. Preserve existing roots/behavior and default to shadow; no model weights, governance rules, permissions or evaluation objectives are editable.

Harness phase results: added the existing-registry graph target and six admitted mutation operators; causal trace compilation; guarded reuse and evidence-bound callback substitution; independent paired/heldout/adversarial/fresh-sandbox evaluation; persistent budgets, immutable graph lineage, external approval, atomic activation and chained rollback; bounded-cardinality metrics and a two-generation operator demonstration. No model weight changes or optimizer authority expansion. New roots opt in explicitly and default to shadow; real production promotion remains externally controlled.

Verification: 113-test regression suite passed, including 25 harness-specific/unit/integration cases; compileall and dependency checks passed. Rebuilt five-container verification passed in shadow mode with absent optimizer holdout/keys, read-only root, blocked optimizer egress, rejected cross-role credentials, two independently evaluated and externally approved generations, audit integrity and chain rollback. See harness-container-verification.json. Temporary containers/networks were removed.

The reproducible MockLLM benchmark measures 144 → 96 → 48 heldout calls and 8,844 → 5,064 → 1,284 input/output words across two generations with quality 1.0. Measured latency increased, inference cost was zero, and evaluation overhead was 67,656 additional words. These results validate the reference mechanism only. Real LLM adapters, broader native contracts, genuinely private datasets and workload-specific live validation remain necessary before real deployment.
