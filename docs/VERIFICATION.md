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

Not verified here: real LLM responses, Compose orchestration, PostgreSQL-specific security grants, hostile-code isolation, distributed concurrency, real-user outcomes, external authority/key-management infrastructure. No formal verification was performed. These are explicit remaining limitations, not waived security checks.
