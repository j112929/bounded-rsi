# SkillEvolutionPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `skill` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `irrelevant_results, missing_preference` |
| Candidate fields | `strategy; workflow` |
| Declared generation / evaluation units | 1 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Skill builds one declarative recipe. A positive irrelevant-results gap adds `strategy=preferences`; a positive missing-preference gap adds `workflow=clarify_missing`. Both can appear in the same candidate. With no supported positive gap it returns no candidates. Its routing `effect_width=2` lets the deterministic router count both supported gaps.

## When to use and evaluate

Use when a recurring task requires both preference-aware ranking and clarification. The compound recipe can address two independent failure categories within a single declared configuration candidate.

The evaluator must check both categories, including missing-input tasks. A composite improvement is attributed to the participating policy recipe; it does not prove causal credit for each field.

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
    gaps={'irrelevant_results': 1.0, 'missing_preference': 1.0},
    max_candidates=2,
    seed=0,
)
proposals = default_registry().get('skill').propose(context)
assert proposals[0].diff == {'strategy': 'preferences', 'workflow': 'clarify_missing'}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'skill'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

A skill is currently a reusable configuration recipe. No executable skill files, tool implementations, new credentials, arbitrary Python or model weights are generated.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
