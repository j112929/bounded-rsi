# Architecture decisions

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
