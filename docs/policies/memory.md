# MemoryPolicy

[All policies](README.md) · [Shared contract and configuration](configuration.md) · [System workflow](../POLICY_SYSTEM.md)

## Identity and scope

| Field | Current implementation |
| --- | --- |
| Registry name / version | `memory` / `1.0.0` |
| Target | `agent` (isolated loop `capability`) |
| Supported gaps | `too_many_results, insufficient_results` |
| Candidate fields | `retrieval_k` |
| Declared generation / evaluation units | 1 / 1 |

The units above are per-call estimates used by the planner, not measured tokens, dollars or a guarantee of accepted improvement. Actual experiment consumption is recorded separately.

## Proposal algorithm

Memory proposes `retrieval_k=1,2` when `too_many_results > 0`; otherwise it proposes `4,6` when `insufficient_results > 0`. If both gaps are positive, the too-many branch takes precedence, regardless of relative weight. With neither gap positive it returns no proposals. No-op patches are skipped; the remaining list is capped by `context.max_candidates`.

## When to use and evaluate

Use for excessive or insufficient result counts. The default configuration returns at most three games; a candidate with `retrieval_k=1` returns at most one. The legacy AgentRuntime also uses this same knob to bound retrieved memory supplied to its explanation provider.

Evaluate quantity and relevance using task-specific independent labels. The shipped relevance evaluator does not establish a general memory-quality benefit; a size-only change may fail its improvement gate.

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
    gaps={'too_many_results': 1.0},
    max_candidates=2,
    seed=0,
)
proposals = default_registry().get('memory').propose(context)
assert proposals[0].diff == {'retrieval_k': 1}
```

Direct `propose` calls are useful for development; production must use the engine and existing independent evaluation/approval/deployment path. Configure router `policy_order` with `'memory'` to make it eligible; registration alone does not select it. See [configuration](configuration.md).

## Boundaries and limitations

This policy tunes a shared retrieval limit. It does not ingest documents, delete experiences, rewrite memory records, change access scopes, or implement vector retrieval. Verified memory ingestion in the legacy experience pipeline is a separate mechanism.

No proposal may change `tools`, objectives, evaluation data, resource ceilings or approval authority. The policy cannot update an active version. No-op filtering, engine validation, source admission, signed holdout results, separate approval and reversible deployment remain mandatory.

## Source and verification

- [Implementation](../../src/bounded_rsi/policies/builtins.py)
- [Typed contracts](../../src/bounded_rsi/policies/models.py), [engine](../../src/bounded_rsi/policies/engine.py)
- [Contract tests](../../tests/policies/test_contract.py), [routing and meta tests](../../tests/policies/test_routing_meta.py), [matched-budget benchmark tests](../../tests/policies/test_benchmark.py)
