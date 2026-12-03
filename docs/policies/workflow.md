# WorkflowOptimizationPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `workflow` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `missing_preference` |
| Candidate fields | `workflow` |
| Declared generation / evaluation units | 1 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Workflow proposes exactly `workflow=clarify_missing`, unless the baseline already uses that workflow. It does not require a positive gap when invoked directly. A router normally raises its priority when missing-preference feedback is present.

## When to use and evaluate

Use when the agent recommends without enough declared preference information. Before: `recommend` on an empty profile returns ranked games. After: `clarify_missing` on the same profile returns `{'decision': 'clarify', 'games': []}`. Explicit-genre requests still take the recommendation path.

Verify empty-input and supplied-preference cases independently so clarification does not conceal regressions on ordinary recommendations.

## Reproducible proposal example

Run from the repository root after installing the package. This exercises proposal generation only and writes no production state. The baseline intentionally uses `workflow=recommend` so workflow repairs are observable.

```python
from bounded_rsi.policies import PolicyContext
from bounded_rsi.policies.builtins import default_registry
from bounded_rsi.runtime.models import AgentConfig
from bounded_rsi.storage import digest

baseline = AgentConfig(strategy='popular', workflow='recommend')
context = PolicyContext(
    baseline_digest=digest(baseline.model_dump(mode='json')),
    configuration=baseline,
    gaps={'missing_preference': 1.0},
    max_candidates=2,
    seed=0,
)
proposals = default_registry().get('workflow').propose(context)
assert proposals[0].diff == {'workflow': 'clarify_missing'}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'workflow'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

Only the existing workflow enum changes. It does not synthesize an arbitrary workflow DAG, reorder external side effects or remove approval steps. Harness graph transformations are a separate policy target.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
