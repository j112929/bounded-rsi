# EvolutionarySearchPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `evolutionary` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `irrelevant_results, missing_preference, too_many_results, insufficient_results` |
| Candidate fields | `strategy; workflow; retrieval_k` |
| Declared generation / evaluation units | 2 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Evolutionary Search constructs genes in this order: `strategy=preferences`, `workflow=clarify_missing`, `retrieval_k=2`, `retrieval_k=4`, including each only when its corresponding gap is positive. It enumerates two-gene combinations before single genes, rotates that ordered list by `seed % number_of_patches`, removes no-ops and caps the output.

When both retrieval gaps are positive, a pair may contain both retrieval genes; the later `retrieval_k=4` wins during dictionary construction. The engine deduplicates resulting configurations. Routing uses `effect_width=2`; generation costs two declared units per call.

## When to use and evaluate

Use when several supported failure categories justify trying combinations. With seed 0 and the two gaps in the example, the first proposal combines both repairs; later proposals include individual genes if the candidate limit permits.

Reproduce the population from the same baseline, gaps, seed, candidate cap and admitted source version. Every complete candidate still requires independent evaluation; fitness on development feedback alone cannot promote it.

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
proposals = default_registry().get('evolutionary').propose(context)
assert proposals[0].diff == {'strategy': 'preferences', 'workflow': 'clarify_missing'}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'evolutionary'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

The search is finite and declarative. It is not genetic model training, an unrestricted population optimizer or permission to recurse without budgets. Changing the seed changes proposal order, not evaluation standards.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
