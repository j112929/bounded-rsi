# PromptEvolutionPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `prompt` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `irrelevant_results, missing_preference` |
| Candidate fields | `prompt` |
| Declared generation / evaluation units | 1 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Prompt appends the fixed instruction `Respect explicit preferences and clarify missing preferences.` with a leading space, then truncates the complete prompt to 8,000 characters. If the stripped instruction already appears in the existing prompt, it returns no proposal. A truncated result that equals the baseline is also removed as a no-op.

Direct invocation does not require a positive gap. Routing can still prioritize other policies based on their coverage.

## When to use and evaluate

Use only with an evaluation path sensitive to the prompt's behavior. The legacy AgentRuntime passes this prompt to its explanation provider, but final game ranking still comes from deterministic `recommend`.

The isolated capability evaluator measures deterministic task correctness. It therefore cannot establish an improvement from this prompt-only patch; an ineffective prompt candidate must remain unpromoted.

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
proposals = default_registry().get('prompt').propose(context)
assert proposals[0].diff == {'prompt': 'Recommend games using declared preferences. Respect explicit preferences and clarify missing preferences.'}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'prompt'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

This is one curated bounded refinement, not free-form prompt search. There is no automatic jailbreak generation or evaluator editing. A changed explanation is not evidence that ranking improved, and provider costs can be unknown.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
