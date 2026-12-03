# Architecture decisions

![Capability and governance improvement loops with a protected trust root](dual-loop-architecture.png)

- Single Python process with FastAPI and SQLAlchemy; SQLite locally, PostgreSQL via DATABASE_URL. No distributed infrastructure.
- Pydantic frozen schemas describe configurations. Persist JSON artifacts with canonical SHA-256 digests and explicit foreign keys. Store observable actions only, never hidden reasoning.
- Deterministic security decisions. Execution, optimization, evaluation, approval, deployment and administration use distinct configured identities. Request payloads cannot assert identity.
- The optimizer produces only allowlisted declarative configuration changes. The evaluator owns holdout profiles and labels. The recommendation simulator has no arbitrary code/tool execution; local in-process simulation is NOT strong isolation for hostile code.
- Approval signatures bind candidate digest, report, policy digest and actor. Deployment revalidates all bindings. FSM transitions use compare-and-swap revisions in database transactions.
- Local trust boundary is application-level only. Production requires independently controlled read-only policy/evaluator mounts, separate service identities, external signing secrets and append-only audit storage. Database owners and host administrators remain trusted.
- Local demonstrations explicitly configure separate simulated authorities; no optimizer method grants deployment authority. Measured synthetic outcomes are not production evidence.
- Deployment defaults disabled until an operator enables it after security checks. Docker sandbox backend must fail closed until implemented; no subprocess isolation claims.

## Additional decisions

- A typed single artifact table is used rather than fifteen independent tables. `models.py` validates payloads at insertion; parent IDs use database foreign keys. LineageVerifier checks cross-artifact bindings through deployment versions. This keeps the MVP transaction boundary small.
- SQLite append-only audit triggers prevent application UPDATE/DELETE. Hashes are not signatures and cannot protect against a privileged owner replacing or truncating the database. PostgreSQL access-policy provisioning remains external.
- The only agent tool is a deterministic catalog lookup. Provider-generated explanation text does not control tool selection or deployment. External memory remains in the user-data context, never interpolated into system instructions.
- API control mutations serialize in one worker and also use database CAS. Do not run multiple workers until audit ordering and initial budget-row contention have production integration tests.
- Optional meta-learning and governance modules produce recommendations/proposals only. No strategy activation or policy publishing path is added; this preserves the external-authority boundary while those phases remain experimental.

## Dual-loop service protocol (continuation)

The new opt-in protocol separates four service roles. Each owns its database and accepts a distinct inbound token. The optimizer has no authority/evaluator/deployer credentials or private keys. An operator/orchestrator invokes evaluation; a separate human authority invokes approval; a deployer operator invokes canary/promotion. No autonomous optimizer-to-approval/deployment channel exists.

A read-only externally pinned trust-root document defines public keys, allowed objectives and hard limits. Ed25519 signatures allow report/approval verification without sharing signing secrets. Signed deployment snapshots include both active configurations and a global revision; proposals cannot supply an unauthenticated baseline. All signatures bind domain, root and artifact digests. Deployment uses a single SQLite transaction to consume an approval and CAS the revision. Root/policy changes invalidate outstanding evidence.

Private holdouts are external files mounted only into evaluator containers. Source code contains schema and evaluation algorithms, never deployment holdout contents. Separate databases and container volumes enforce storage separation in the reference topology; host/Docker administrators and the external authority remain trusted. Native subprocess tests verify protocol/process separation, not hostile same-UID filesystem isolation.

The isolated runtime is a fifth process/container with its own execution-trace store. It has no signing key and its routing credential grants only read-only route access at the deployer. Signed, short-lived routes bind task request IDs and both active/canary configurations. Recommendation output and advisory risk alerts therefore use published versions, rather than a disconnected demo configuration. The runtime's synthetic risk score does not grant new tool permissions.

## Adaptive capability planning

Adaptive planning is opt-in at the service API to preserve legacy proposal behavior. The optimizer analyzes only development feedback scoped to the current capability configuration. It proposes typed ranking, clarification and retrieval-size changes, filters no-op/duplicate configurations, and distinguishes pending evaluations from exhausted search. Signed outcome history records its baseline configuration; incompatible contexts are excluded and compatible cross-context effects are discounted. Bounded feedback support guides experiments but cannot approve changes. This does not alter evaluator datasets, objectives, approval signatures, deployment permissions or persistent experiment limits.

## Unified policy system decisions

- Reuse AgentConfig, the deterministic runtime, feedback analysis, immutable Repository and the isolated Ed25519 evaluation/approval/deployment protocol. No runtime rewrite or new distributed queue is introduced.
- ImprovementPolicy receives typed deep-copied data and produces bounded declarative proposals. The registry pins semantic versions and source digests under an external framework/registry manifest; installed plugin code requires explicit operator admission.
- Deterministic routing precedes contextual UCB. Only independently signed, version-compatible outcomes supply bandit observations; composite effects are not given false individual causal credit. Search priorities never authorize production changes.
- Sequential, parallel and bounded hierarchical composition retain the original parent and full policy lineage. Failed calls/candidates and actual generation/evaluation consumption are recorded. Replay is diagnostic and uses a different signature domain from authoritative holdout evaluation.
- Router/composition/candidate/experiment parameters form a separate data-only meta artifact. Independent protected episodes, category regression checks, resource accounting and unchanged signing gates qualify it. Meta evaluation and promotion are separately gated off by default; hard limits and objectives cannot be part of a meta diff.
- Offline comparisons use common calibration/operating ceilings, charge baseline scoring and meta calibration, freeze selection before holdout and report actual unequal consumption. A short-horizon negative qualification prevents overstating amortized meta efficiency. Real task families and external operational controls remain necessary before production rollout.
