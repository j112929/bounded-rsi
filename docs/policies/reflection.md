# ReflectionPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `reflection` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `irrelevant_results, missing_preference` |
| Candidate fields | `strategy; workflow` |
| Declared generation / evaluation units | 1 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Reflection performs structured repair of observable failures. It sorts its two supported gaps by descending weight, breaking ties in favor of `irrelevant_results`. It considers `strategy=preferences` for irrelevant results and `workflow=clarify_missing` for missing preference. Unchanged configurations are removed; it returns at most one useful candidate, even when the context allows more.

This means a dominant failure whose repair is already present can yield the next useful repair. No positive-gap prerequisite exists: direct invocation can explore these two fixes even with empty feedback.

## When to use and evaluate

Use when explicit genre preferences are ignored or missing preferences produce an unsolicited recommendation. For example, popular ranking may return action games for a puzzle request; preference ranking prioritizes puzzle games. An empty input with `workflow=clarify_missing` returns a clarification.

Success means independently measured task-quality improvement. Reflection scores only prioritize proposals; raw feedback never establishes acceptance.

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
    gaps={'irrelevant_results': 1.0},
    max_candidates=2,
    seed=0,
)
proposals = default_registry().get('reflection').propose(context)
assert proposals[0].diff == {'strategy': 'preferences'}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'reflection'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

The implementation uses deterministic gap weights and curated repairs. It does not inspect hidden reasoning, invoke a reflective LLM, change evaluator criteria or invent executable repairs.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
