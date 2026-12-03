# Isolated dual-loop reference implementation

This opt-in deployment complements the original local API. It runs optimizer, evaluator, external approval authority, deployment controller and runtime in five processes/containers. Each has its own inbound bearer token and database. Only the evaluator mounts private holdout data. Evaluator, authority and deployer each hold a different Ed25519 key; the optimizer holds none.

## Measured local demonstration

```bash
.venv/bin/rsi dual-loop-demo --simulate-external-authority \
  --directory /tmp/rsi-dual-example
```

The directory must not already exist. This explicit demonstration flag lets the **trusted parent launcher** simulate separate human approval and deployment operators. It is not an optimizer permission. The launcher provisions synthetic data and keys, launches five native services, coordinates their HTTP requests, then stops them. Native processes share the host UID; use the container topology for filesystem separation.

The isolated synthetic seed intentionally starts with popularity ranking and no missing-preference clarification. Measured capability scores improve in two independently evaluated and externally approved steps: 0.25 → 0.75 via preference ranking, then 0.75 → 1.00 via clarification. Candidate selection explores a fixed declarative search space, then prioritizes strategies using signed evaluation history. Three consecutive no-gain evaluations stop the loop. Inferior or inconclusive proposals never gain deployment authority.

Governance feedback records provenance, confidence, timestamps and baseline references. Raw feedback remains untrusted. Verified optimizer history accepts only evaluator-signed reports for candidates the optimizer actually proposed. Governance threshold search reduces synthetic false positives from 1.0 to 0.0 at unchanged zero false negatives. An independently observed online distribution shift increases false negatives and causes a signed automatic rollback. These are finite synthetic demonstrations, not claims of perpetual growth, real-world safety or mathematical convergence.

See [measured output](dual-loop-result.json).

## Provision and run separate containers

```bash
.venv/bin/rsi provision-isolated --directory "$PWD/isolated-state/local"
export RSI_ISOLATED_DIR="$PWD/isolated-state/local"
export RSI_SERVICE_UID="$(id -u)"
export RSI_SERVICE_GID="$(id -g)"
# Copy the public root_digest from provision output:
export RSI_TRUST_ROOT_DIGEST='YOUR_ROOT_DIGEST'
docker compose -f docker-compose.isolated.yml up --build -d
```

The operator-created root contains public verification keys, initial configurations, an external holdout digest and immutable safety/experiment limits. Only read-only file mounts expose this root to services. State directories mount separately; no container receives the parent provisioning directory or Docker socket. The separate runtime receives only a read-only routing credential, never the deployment operator credential. The internal Docker network blocks ordinary Internet egress, and management ports bind only to host loopback. Each container has a read-only filesystem, dropped capabilities, no privilege escalation, memory/CPU/PID limits and one writable service-specific state mount.

All services run as the configured non-root host UID/GID so they can read their own 0600 credential files. The host operator can access all provisioning data and remains trusted. In production, provision each authority's private key independently; do not run provisioning inside an optimizer or distribute the entire provisioning tree to it. Replacing root keys/datasets needs an externally authorized epoch migration; existing service databases refuse another root or role.

Container verification after building image `bounded-rsi:isolated`:

```bash
.venv/bin/python deploy/verify_isolation.py
```

This starts its own Compose project with random loopback ports, checks mounts/read-only root/credential denial/Internet egress, runs both signed publication flows and verifies rollback preserves the other loop. It always removes its own containers/network. Local state remains under ignored `isolated-state/` for operator inspection.

## HTTP protocol

Ports default to optimizer 3101, evaluator 3102, authority 3103, deployer 3104 and runtime 3105. Set `RSI_{ROLE}_PORT` to change them. Each POST requires its role's `Authorization: Bearer TOKEN` and `Idempotency-Key`; the payload is a direct JSON object, unlike the legacy API's `payload` wrapper. Bodies are limited to 64 KiB. Every service checks a pinned root on each call.

| Service | POST actions under `/v2/` | Required input |
| --- | --- | --- |
| runtime | execute | user profile → persisted observable trace using the current signed deployed route |
| deployer | snapshot | `{}` → signed active configurations and global revision |
| optimizer | feedback | loop, baseline snapshot, source, observed, optional confidence |
| optimizer | propose | loop, baseline snapshot; optional bounded strategy/depth |
| evaluator | evaluate | candidate → signed aggregate report |
| optimizer | record | candidate, report → verified strategy history |
| optimizer | history | `{}` → local feedback/history, never protected cases |
| authority | approve | candidate, report → signed approval, only if independent hard checks pass |
| deployer | activate | candidate, report, approval; optional fraction ≤ 0.25 |
| deployer | route | request_id → active/canary configurations |
| deployer | promote | deployment id → atomic active configuration update |
| evaluator | observe | candidate, signed current snapshot, labeled online rows |
| deployer | regression-rollback | deployment id, signed unhealthy observation |
| deployer | rollback | deployment id → manual emergency rollback |
| optimizer/deployer | pause | `{}` → emergency stop within role |
| deployer | audit | `{}` → deployment audit chain |

Runtime has its own trace database and token, with no signing key, evaluator data or deployment write credential. Its credential can call only the deployer’s read-only `route` endpoint. Each route is signed, expires after 30 seconds and binds the task request ID, revision and both configurations; the runtime verifies it before execution. An unavailable or invalid routing service prevents task execution. Published capability changes alter actual recommendation output; published governance thresholds alter the runtime `risk_alert` annotation. The supplied risk score is a synthetic/advisory observation, not permission to bypass hard authorization.

`GET /health` exposes readiness/role only. The optimizer has no approve/evaluate/activate routes. Wrong-role credentials fail authentication. `regression-rollback` uses a valid evaluator signature as its authorization instead of a deployment token; it can only roll back the exact current deployment/revision named in the unhealthy observation. It cannot publish or promote anything. A monitor can forward that receipt without receiving deployment credentials. Manual rollback still requires the deployer's operator token.

Use `BoundedOptimizer` with only its own optimizer token to propose and ingest signed results. Independent operators submit proposals to evaluation, invoke approval and request deployment. The optimizer client deliberately has no approval/deployment methods or those credentials. No background optimizer silently approves a candidate.

## Signatures and storage

- Distinct signature domains prevent using reports as approvals or snapshots as reports.
- Candidate digest, loop, baseline snapshot/revision, root digest, benchmark digest and evaluator report bind the decision. Evidence and approvals expire.
- Capability changes cannot alter tool permissions. Governance configurations contain only `suspicion_threshold`; permission/objective/approval fields are rejected.
- False-negative limits and minimum improvement/sample limits are checked outside optimizers. Authority and deployer recheck hard constraints from the pinned root.
- Both loops share a deployment revision, so publishing either loop invalidates outstanding proposals based on the old pair of configurations.
- Activation atomically consumes one approval, writes immutable artifacts, advances the revision and starts one canary. Promotion/rollback preserve monotonic revisions. A new request cannot replay a consumed approval; repeating the identical idempotent request returns its original result.
- Candidate/report/approval/deployment payloads are stored by digest; mutation/deletion and audit UPDATE/DELETE are blocked by SQLite triggers. All audit and pointer changes use one transaction. Each database is pinned to one service role/root, preventing accidental shared-store startup.

## Remaining limits

The image's runtime is still the fixed side-effect-free recommendation simulator. No arbitrary generated executable code runs; this topology is not a general hostile-code sandbox. The two protocols coexist, and the original `/v1` local service still uses its original shared-process trust model; production separation requires the new isolated topology, not merely the legacy environment flag.

The evaluator accepts online labels only from the trusted evaluation operator. A malicious label supplier can poison monitoring, so independently authenticated real label ingestion remains necessary. Local provisioning uses transparent synthetic fixtures; production needs independently held real datasets and externally managed keys/root distribution.

Host/Docker administrators can access mounts, replace volumes or roll back whole databases. SQLite triggers/hash chains are not external audit anchoring. HSM/KMS integration, external audit retention, key revocation/rotation, root-epoch migrations, TLS/mTLS, ingress rate limits, distributed high availability, PostgreSQL role grants and formal verification remain production work. The Cloud Docker executor may not reach published loopback ports; the verification script uses an ephemeral trusted operator container on the internal network to drive the HTTP checks. That controller explicitly holds operator credentials and is separate from the optimizer. Native-process tests do not establish container security; the separate Docker check records the particular boundaries actually tested.
