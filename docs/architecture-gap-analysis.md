# Verified cross-task architecture gap analysis

Target inspected at `890dd8a`. The isolated runtime already separates optimizer, evaluator, authority, deployer and runtime. Its Ed25519 evaluation and approval envelopes, immutable SQLite objects, transactional pointers and audit chain are the starting points. Existing policy registry and harness remain the proposal engines. The existing replay and synthetic routing benchmarks are development evidence.

| Capability | Existing component | Gap |
| --- | --- | --- |
| Immutable baseline | Signed snapshots and immutable Repository objects | Cohort identity, original baseline, independent metric contract |
| Clean-image judge | Isolated evaluator service | Per-task image pin, hard execution bounds and candidate/evaluator isolation |
| Integrity guard | Root/source/dataset pins and typed mutation validation | Task artifact integrity before and after execution |
| Verified frontier | Reviewed single deployment pointer | Cohort-scoped evidence history and transactional frontier |
| Harbor | Native catalog workload | Reference schema and verifier contract admission |
| Cross-task evolution | Router tuning on synthetic episodes | Verified task-family transfers with disjoint heldout tasks |

The baseline store reuses Repository transactions and audit records in a dedicated trust-owned database. It does not alter legacy schemas or intercept their deployments. The external task path requires independent approval and evaluator evidence before a future deployment integration.

## Reference audit

OpenRSI-AI-Infra-Bench at `608da9a1b9e41b1d15c25906854f0f350f2abb67` uses Apache-2.0 for the repository. Individual dependencies and model/data assets require their own review. Its Harbor packages contain `task.toml`, `instruction.md`, `environment/`, `tests/test.sh` and `solution/`. Per-task verifier assets include baseline and protocol JSON. The documented verifier writes `/logs/verifier/reward.json` and applies hardware, output quality and integrity gates before computing throughput ratios against B0. The documented clean GPU handoff and trusted verifier are required for a comparable upstream score. This audit imports no upstream code or task assets. [Pinned reference](https://github.com/OpenRSI-Foundation/OpenRSI-AI-Infra-Bench/tree/608da9a1b9e41b1d15c25906854f0f350f2abb67)

## First implementation boundaries

`bounded_rsi.verified` is an additive library for a trust-owned database. The clean-image runner accepts bounded declarative JSON and invokes only an operator-pinned verifier image. It is intentionally unsuitable for mounting or importing candidate source code into the hidden verifier. Docker and its host operator are trusted. Hardware profile is operator-declared and the environment digest binds that declaration and configured limits. The runner still needs real-container qualification, bounded streaming output, and signed evidence integration before authoritative service use.

## Verified CPU path

```mermaid
flowchart LR
    P[Declarative proposal] --> G[Integrity Guard]
    G --> J[Pinned CPU Judge]
    J --> E[Signed evaluation against B0 and Bt]
    E --> F[Verified trial history]
    F --> A[Independent approval]
    A --> C[Transactional Bt pointer]
    C --> R[Approved rollback]
```

Schema v1 is additive. Open a new trust-owned SQLite database using `BaselineStore` or `VerifiedFrontier`. Register B0 after measuring the original artifact in the designated cohort. Existing databases and APIs require no migration. To change dataset, judge or environment, allocate a new cohort version and measure a fresh B0. Existing results remain addressable within their original cohort. Persist and protect the database outside optimizer access. SQLite triggers and the hash chain assume a trusted database owner.

The Docker CPU demonstration measured quality 0.5 → 1.0 on its fixed two-case workload and restored B0 via approved rollback. The demo signs evidence and approval with separate ephemeral keys in one trusted operator process. Its exact finite-fixture scores provide no estimate of population uncertainty.

The frontier accepts signed reports, requires correctness, integrity and budget attestations, rejects regressions against both parents and requires a positive lower bound on at least one objective. A revision-bound approval prevents replay across promotion and rollback. Historical scalar and Pareto selection is for review. Promotion still requires fresh evidence for the current revision.

The Harbor inspection utility parses the upstream schema 1.4 task name, version, resources and verifier configuration and checks operator-supplied manifest and script digests. The audited Fish task declares a shared verifier environment, one GPU and no network. Inspection neither executes that verifier nor authorizes it for this clean-image judge. Running upstream workloads requires a separate executor/verifier handoff and admission of all transitive assets. A verified cross-task evolution loop, independent task splits, cancellable multi-task orchestration and the requested four-arm ablation are outstanding.

## 2.1 integration review

| Component | Confirmed finding | Finding ruled out by the call graph |
| --- | --- | --- |
| verified/baseline.py and frontier.py | The standalone CPU demo owns a separate SQLite pointer. It was not called by isolated services. | Original records can be rewritten through the regular repository API. Immutable object and origin triggers prevent that. |
| verified/judge.py and integrity.py | The Docker runner consumes declarative data. The guard checks the mutation allowlist and protected file hashes. Docker output is collected before the response size check. | The runner handles arbitrary candidate code or derives a measured hardware fingerprint. |
| verified/harbor.py | It inventories upstream metadata and checks supplied pins. | Inspection executes an upstream verifier or admits its score. |
| policies/meta.py and experiments.py | Meta proposes authorized router fields only. The former `single=True` branch could repeat after success. | An episode could spend without a ceiling. Generation and scoring were already charged against one budget. |
| isolated/policy_service.py | Policy outcomes and replay used separate record shapes. Replay evidence had a diagnostic signing domain. | Replay could substitute for evaluation-v1 at approval. |
| isolated/services.py and docker-compose.isolated.yml | Original authority and deployer already checked signed evidence and revision, and role mounts keep protected holdout files evaluator-only. The existing native evaluator previously measured Bt only. | The optimizer had a production pointer or authority key in its service mounts. |

## 2.1 native service path

```mermaid
flowchart LR
    D[Deployer signed snapshot Bt] --> O[Optimizer declarative proposal]
    O --> E[Evaluator runs B0, Bt and candidate]
    H[Evaluator-only pinned holdout] --> E
    E --> R[Evaluation-v1 with verified-native evidence]
    R --> A[Existing independent authority]
    A --> D
    D --> C[Existing canary, promote and rollback]
    R --> X[Experience-v1 evidence references]
    X -. diagnostic input .-> M[Bounded meta router experiments]
    M --> E
```

Opt in on a new root using the provisioning function's `verified_native` contract. Its three fields identify the source revision and externally declared evaluator and environment digests. The receipt uses v1 manifests and binds artifact and policy digests, evaluator public-key identity, cohort, consumption and deployment revision. Manifest timestamps use a fixed epoch to keep IDs stable for this deterministic fixture. The evaluator pins measurements by cohort and artifact. Both approval and deployment run the same receipt validation. The existing production state remains the sole current pointer. The deployer stores the verified publication in the same transaction as promotion. Existing roots retain their prior behavior.

The evaluator executes only trusted native recommendation code over declarative configuration. This service path does not invoke the existing Docker CleanImageJudge or run arbitrary submitted programs. The standalone frontier and Docker CPU experiment remain available as development tools. The service does not attest runtime image identity or measured hardware. Use the existing role-specific databases and provision a new root rather than changing the trust root of a running cluster.

The experience contract stores content references for both accepted and rejected evaluations, replay and optimizer-recorded results inside existing role stores. Its diagnostic rows have no promotion authority. The transfer helper compares preselected router configurations on matched budgets, verifies the holdout pin and rejects overlapping family names or identical task inputs. Operator-curated semantic separation and repeated-seed cross-family qualification remain necessary. This helper has no promotion path and is not integrated into signed meta evaluation.

`run_episode(max_rounds=N)` now stops on a round limit, exhausted budget, no candidate or no improvement. The existing benchmark explicitly retains its original stopping behavior per arm for comparability. The operator-side CPU loop continues from the signed snapshot after each approved promotion. It uses bounded rounds and the service's persisted request/deployment state. It does not resume an interrupted operator loop automatically.

Remaining integration work includes a provider-neutral lifecycle for external task execution and evaluation, clean-image evidence in the service promotion path, signed cross-family meta evidence and an end-to-end crash/resume test. The native fixture cannot validate isolation of arbitrary candidate executables.
