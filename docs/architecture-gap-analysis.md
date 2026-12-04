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
