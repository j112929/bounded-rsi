# Harness optimization policy — design and reference analysis

## Phase 0

Inspected the existing ImprovementPolicy/PolicyRegistry, deterministic/contextual routers, AgentRuntime/ToolGateway/MockLLM, replay-v1 diagnostic, immutable Repository, and evaluation-v1/approval-v1/snapshot-v1 protocol. Reuse those interfaces and stores; add a harness artifact target rather than another RSI framework or service.

References read: [technical report v3, sections 4.1–4.4](https://arxiv.org/html/2610.32813v3#S4) and [Microsoft implementation](https://github.com/microsoft/HarnessMinusMinus), commit `03724aae4c43e4452563794a904081797e5336fb`. Inspected `docs/CODE_MAP.md`, `integrations/deepseek_harness/sar_v2.mjs` (`PersistentBank`, `localGuard`, `ExecutableSubdag`) and the Codex native bank boundary.

EDG binds previously resolved literal actions to causal predecessors and receipt guards. GDR retains that graph and admits ready decisions. CCS binds a native action receipt to an actually omitted callback; a short extra selector is not itself a saving. Unknown semantics return to the original actor. Complete accounting includes authoring, fallback, failures and development. These observations guide an independent implementation; no upstream code is copied.

## Compatibility and vertical slice

The repository currently optimizes AgentConfig fields and a data-only meta router. It has no generic LLM callback graph, and its fixed recommendation runtime uses no LLM for decisions. Do not claim token savings by removing nonexistent calls. Introduce an explicit metered mock-native harness workload with real MockLLM invocations, the existing ToolGateway, observable action contracts and deterministic finalization. Keep existing execution untouched unless the externally pinned harness feature is enabled.

Add `HarnessOptimizationPolicy` to the existing registry only when explicitly configured. PolicyContext/PolicyCandidate receive an opt-in graph target. A `harness` candidate uses existing independent evaluator, signing/approval, immutable artifacts, canary/activation and rollback. Default policy configuration is enabled in shadow mode only when provisioned, with auto promotion forbidden. Existing roots remain disabled and old candidate signatures remain verifiable.

## Execution and mutation boundaries

- Versioned typed DAG nodes include schemas, conditions, permissions, effects, bounded retries/repeats, fallback and provenance. Arbitrary cycles/code and unverified writes are rejected. Explicit bounded repetition is supported only under graph step/token/time limits.
- Trace compilation preserves causal receipt links and requires an external literal-action contract before optimizing a callback. Order alone is insufficient.
- Reuse fingerprints bind exact inputs, dependency receipts, tenant, authorization, mutable-state version, tool schema, model, prompt, policy and expiry. Unknown/mismatched guards use the original metered actor; tool/approval controls still execute.
- Certificates bind the original callback/action, registered deterministic implementation, pre/postconditions, evidence and dependencies. They are auditable evidence, not formal semantic proofs or approval records.
- Initial operators are decision reuse, callback substitution, redundant pure-node elimination and branch specialization. Equivalent-pure-node merging and read-only parallelization require additional explicit admission. Approval/guard nodes and externally visible effects cannot be removed or reordered.

## Independent evaluation and recursion

Compare baseline/candidate on identical isolated cases; record actual model calls, word-token usage from MockLLM, elapsed time, estimated fixture cost, guards/fallback and native action receipts. Replays never write externally. A separate live read-only sandbox run checks behavior beyond replay. Heldout and adversarial cases belong only to the evaluator. Report finite-sample uncertainty and overfitting/query budgets; do not turn zero observed losses into a population safety guarantee.

An approved graph becomes the next parent. Generation, population, graph size, iterations, tokens, cost and time remain bounded by external settings. Dependency changes invalidate reuse/certificates; failed trials do not alter the active graph. Human approval remains mandatory, shadow is the default, and all real activation/rollback occurs through the existing deployer.

## Implemented interfaces and operator workflow

`src/bounded_rsi/harness/` supplies the typed graph, contract compiler, six constrained mutations, guarded executor, paired evaluator and existing-registry policy adapter. `isolated/harness_service.py` adapts existing role APIs. No new service or dependency is required. Old roots and the six-policy registry retain their defaults. Source-pinned feature roots need an externally authorized reprovisioning epoch when this implementation changes.

Provision a new externally controlled root with `rsi provision-isolated --directory isolated-state/harness --enable-harness`. This pins an enabled, shadow-only harness extension into `policy_system.harness_optimization`. The example YAML at `policies/harness_optimization.yaml` documents settings; it is not an optimizer-controlled runtime override. The existing root pin, evaluator key, authority key and deployer key govern the new target exactly as for other policy targets.

1. Runtime `execute` produces bounded public receipts; runtime `harness-traces` exports only recent traces of its latest version.
2. Optimizer `propose` accepts `{loop: "harness", baseline: <signed snapshot>, traces: [...], operator: "callback_substitution"}`. The compiler requires the declared contract and actual complete causal receipts. Policies create data-only graph proposals, never active pointer writes.
3. Evaluator `evaluate` owns private heldout/adversarial cohorts and performs paired replay plus fresh native-gateway sandbox execution. Its signed report is mandatory. Optimizer `record` persists verified outcomes through the existing statistics path.
4. External authority `approve`, deployer `activate` (bounded canary) and `promote` publish the graph. Shadow mode still returns the original baseline output and accounts for both executions. An external root setting controls whether the runtime can use active execution; the optimizer cannot change it.
5. Deployer `rollback` restores the prior graph atomically, including the preceding deployment pointer, enabling successive reverse-order rollback. `harness-revoke` marks a revoked active deployment after rollback. Graph-bound entries and certificates from the withdrawn version are no longer eligible; expired or changed dependency bindings fall back.

`harness-versions` exposes immutable graph, report and approval digests, lineage, lifecycle and rollback targets. Existing candidate/evaluation/approval/deployment artifacts retain the full graph, mutation history, certificates and evidence. Mutable lifecycle rows reference those immutable records; updates do not overwrite them. Proposed candidates undergo validation before being returned as VALIDATED. Approval and deployment transitions continue through APPROVED, CANARY, ACTIVE, REJECTED, REVOKED and ROLLED_BACK in existing stores/audits.

`harness-metrics` is available to runtime, optimizer and deployer under their existing credentials. Metric labels use only bounded release generations, operators and execution modes; execution/candidate IDs remain in immutable traces/audit records. `harness_execution_latency_seconds` records cumulative measured seconds; all other requested metrics are counters. Configure the existing OpenTelemetry/logging export stack externally.

The executor intentionally supports only explicitly registered catalog-read actions and deterministic native implementations. New adapters must declare schemas, effects, authoritative tenant/state versions and contracts; arbitrary tool code or automatically inferred equivalence is unsupported. HumanApprovalNode defaults to denial without a trusted approval verifier. Cycles are rejected; explicit bounded repeat/retry fields consume graph limits. Unknown/missing usage and evaluation evidence fail closed. Sample size and token-reduction intervals, zero-loss uncertainty bounds, total query/generation limits and persistent experiment budgets constrain overfitting; they cannot prove population generalization.

## Reproduce and measured results

```sh
.venv/bin/python -m pytest -q
rsi harness-demo --directory /tmp/new-harness-demo --simulate-external-authority --output /tmp/harness-report.json
# Rebuild the existing image first, then test its five-role mount/network boundaries:
.venv/bin/python deploy/verify_isolation.py --harness
```

The demo requires an empty directory and explicitly simulates approval using a trusted operator. It collects traces, compiles a graph, evaluates and externally approves two generations, executes each accepted version, rejects an authorization-bypass edit and rolls both versions back. Default provisioning stays in shadow mode; this disposable demonstration explicitly provisions active mode so activation behavior can be measured.

Actual captured results are in [harness-benchmark.json](harness-benchmark.json). Each row below covers 48 paired heldout tasks; both versions achieved quality 1.0, no observed incorrect reuse or unauthorized action. Generation 2 is evaluated against accepted generation 1, not against an unmodified baseline.

| Version | LLM calls | Input + output words | Aggregate execution seconds | Mock cost USD |
| --- | ---: | ---: | ---: | ---: |
| Original baseline, first comparison | 144 | 8,844 | 0.0448 | 0 |
| Generation 1, callback substitution | 96 | 5,064 | 0.0618 | 0 |
| Generation 1, second comparison | 96 | 5,064 | 0.0521 | 0 |
| Generation 2, guarded reuse | 48 | 1,284 | 0.1130 | 0 |

These are actual MockLLM invocations and provider word counts, not BPE tokens or paid-provider savings. Guard overhead increased measured latency for this inexpensive mock. Paired heldout word reductions were 42.74% and 74.64%; both retain the authoring callback and all three native reads. Evaluation development consumed another 67,656 words across paired heldout, adversarial and fresh sandbox runs. Training/runtime authoring and approved executions are additional, persisted separately. No end-to-end cost break-even, real model benefit, general semantic-equivalence proof or production rollout is claimed.

Verification captured in [harness-container-verification.json](harness-container-verification.json): all five existing services passed mount, key, dataset, root, network and credential checks, independent evaluation, shadow execution, two generations and chained rollback. `harness-versions.currently_active` identifies the current pointer; its lifecycle state also retains each deployment's last achieved phase. Full artifact digests, rather than short release labels, identify immutable graph/evidence records.

For the shared contract and comparisons with all other policies, see the [policy catalog](policies/README.md) and [Harness policy reference](policies/harness.md).
