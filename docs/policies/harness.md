# HarnessOptimizationPolicy

[All policies](README.md) · [Shared configuration](configuration.md) · [Full design and operation](../harness-optimization-policy.md)

## Identity and input/output

Registry name `harness_optimization`, version `1.0.0`, target `harness`, category `harness`, gap `redundant_callbacks`. Unlike the six AgentConfig policies, its candidate contains `diff={'graph': ...}` and the isolated service uses loop `harness`.

The context includes a versioned parent graph, complete public execution traces, externally pinned HarnessSettings and optionally an operator name. `analyze` requires a declared native-action contract and verifies causal receipts. `propose` emits bounded graph candidates. `validate` checks schemas, graph structure, parent lineage and mutation scope. Optional policy-level `evaluate` produces a development diagnostic, explicitly non-authoritative for promotion. The separate evaluator owns authoritative heldout/adversarial data and signing credentials.

A planner call declares one generation unit and two evaluation units; measured model usage and experiment limits are separate. Existing engine composition for graph targets is parallel proposal generation only. Successive graph generations need separate independent gates; they cannot be chained inside a sequential proposal to skip approval.

## Supported mutations

| Operator | Admission | Required evidence / restriction |
| --- | --- | --- |
| `decision_reuse` | Initial default | Exact input fingerprint, tenant/auth/context/model/prompt/schema/policy versions, dependency receipts and expiry |
| `callback_substitution` | Initial default | Non-authoring literal callback contract, bound evidence certificate and original actor fallback |
| `redundant_node_elimination` | Initial default | Pure identity equivalence with matching schemas; dependencies rewired through verified alias |
| `deterministic_branch_specialization` | Initial default | Explicit stable true predicate and original false-path fallback; false-branch specialization unsupported |
| `equivalent_pure_merge` | Extra external admission | Identical pure semantics and dependency structure |
| `parallel_read_only` | Extra external admission | Independent causal read-only operations; no writes or approval bypass |

All six are implemented, but admission and independent acceptance are separate. Pure/parallel operators that do not meet configured token/quality requirements will not be promoted merely because static validation succeeds. Historical order alone cannot prove equivalence. Unknown conditions use the original callback; a genuinely new semantic action outside the fixed contract fails closed rather than executing an invented continuation.

## Configuration and execution

```bash
rsi provision-isolated --directory "$PWD/isolated-state/harness" --enable-harness
```

Provisioning enables the existing policy system, includes the seventh registry entry and pins its initial graph/settings. Ordinary roots remain unchanged. `mode=shadow`, `auto_promote=false`; approval, canary and rollback reuse existing services. The [YAML template](../../policies/harness_optimization.yaml) documents settings but cannot override a pinned root.

Initial settings include three optimization iterations, four candidates, 200,000 aggregate evaluation words/tokens, experiment cost 1, and graph ceilings of 64 nodes, 128 steps, four explicit repeats, 20,000 tokens, five seconds and cost 0.1. The Mock provider meters words, not BPE. Acceptance defaults require at least 40 samples, 10% token reduction, zero observed success regression/unauthorized actions/approval bypasses, finite-sample uncertainty bounds, and independent heldout/adversarial/fresh sandbox evidence. See the [typed defaults](../../src/bounded_rsi/harness/models.py) for exact limits and externally configurable ranges.

Shadow mode returns the original baseline output and charges both baseline and candidate executions. Active use requires an externally permitted mode and signed publication. Runtime tenant and authorization come from trusted configuration, not user-provided tenant fields.

## Reproduce and inspect

```bash
rsi harness-demo --directory /tmp/new-harness-demo \
  --simulate-external-authority --output /tmp/harness-report.json
python -m pytest -q tests/harness tests/isolated/test_harness_policy.py
```

Use a new directory. The trusted demo operator explicitly simulates external approval, activates two generations on a disposable active-mode root and rolls back to baseline. It never grants the optimizer authority credentials.

Runtime `harness-traces` and `harness-metrics`, optimizer `harness-metrics`, and deployer `harness-versions`, `harness-revoke`, `harness-metrics` retain existing service authentication. Full immutable digests identify versions; `currently_active` distinguishes the production pointer from historical lifecycle phases. Dependency changes and expiry invalidate reuse/certificates.

## Current evidence and limits

The recorded 48-task heldout comparisons measured 144 → 96 → 48 MockLLM calls and 8,844 → 5,064 → 1,284 input/output words, with quality 1.0. Latency increased; mock inference cost was zero. Evaluation overhead consumed 67,656 additional words. These are reference-mechanism results, not real-model savings or formal equivalence guarantees.

Only registered catalog-read native actions are supported. The live sandbox uses fresh trusted gateway execution inside the evaluator's isolation boundary; it is not arbitrary-code isolation. Broader actions need reviewed adapters, authoritative mutable-state versions and independent workload validation.

[Source](../../src/bounded_rsi/harness/policy.py) · [Graph validation](../../src/bounded_rsi/harness/validation.py) · [Tests](../../tests/harness) · [Measured report](../harness-benchmark.json) · [Five-container verification](../harness-container-verification.json)
