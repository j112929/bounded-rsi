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
