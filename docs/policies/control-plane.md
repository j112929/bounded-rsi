# Policy routing, meta optimization and governance

[Policy catalog](README.md) · [Configuration reference](configuration.md) · [Isolated dual loop](../ISOLATED_DUAL_LOOP.md)

These mechanisms constrain or select policies. They are not additional registered capability plugins. All seven improvement policies remain subordinate to external evaluation and approval boundaries.

## Deterministic router

For each configured policy, look up its supported gaps, clamp each positive support weight to at most 2, and sum the largest `effect_width` contributions. Reflection, Memory, Prompt and Workflow count one gap; Skill and Evolutionary count up to two. Sort by descending score and then `policy_order`, selecting `width` policies. Even zero-score policies can be selected when width permits; individual proposal implementations decide whether they have work.

Persisted routing output includes scores, order, selection and fallback reason. Reproduce it with identical context, admitted implementations and settings. Coverage predicts where to search; it does not certify improved behavior.

## Contextual bandit router

A `mode=bandit` route only uses verified outcomes of the same category, positive generation/evaluation consumption, and an exact current policy reference. It ignores multi-policy outcomes for individual credit. At least `min_observations` eligible records and two observed policy arms are required; otherwise the deterministic router runs with reason `insufficient_independent_contextual_observations`.

The score is mean clipped reward plus exploration bonus. Reward is measured delta divided by generation plus evaluation units, clipped to [-1,1]. Bonus is `exploration * sqrt(log(total_observations + 1) / (arm_observations + 1))`. Stable configured order breaks ties. This UCB-style score is a search heuristic; it cannot replace an independent evaluation confidence bound or approval.

## Composition

| Mode | Current behavior | Boundary |
| --- | --- | --- |
| Parallel | Independent policy proposals, deterministic collection/deduplication | No production state mutation |
| Sequential | Later policy sees tentative prior configuration; complete/intermediate changes remain baseline-bound | External depth, generation and candidate limits |
| Hierarchical | Finite parent-child proposal chain with fallback for an inapplicable parent | Not an unrestricted recursive workflow |

Harness graph targets only use parallel candidate generation. Each next graph generation requires a separately evaluated/approved parent. A graph's admitted read-only execution parallelization is distinct from parallel policy proposal generation.

## Bounded MetaPolicyOptimizer

The meta optimizer proposes router data, not policy/evaluator source. Authorized fields are exactly `mode`, `composition`, `policy_order`, `width`, `candidate_limit`, `experiment_budget`, `exploration`, `min_observations`. A no-op, unknown field, unregistered policy or ceiling violation is rejected.

Its automatic finite search considers sequential width two, hierarchical width two, bandit with exploration 0.25, and candidate/experiment limits of one. Externally bounded candidate count and persisted history limit repeated trials. This is current implementation scope; it does not rewrite candidate-generator implementations or experiment objectives.

Isolated API example, with a signed snapshot substituted for the placeholder:

```json
{
  "loop": "meta",
  "baseline": "<signed snapshot object>",
  "diff": {"composition": "sequential", "width": 2}
}
```

The placeholder is explanatory, not a literal valid baseline. Meta proposals require externally enabled meta evaluation. The evaluator compares active/candidate routers on protected routing episodes under matched per-episode ceilings, charging both baseline and candidate trials. It checks task/category regressions, evidence sufficiency and a persisted trial budget. The active router remains unchanged during testing.

Meta promotion defaults off independently of evaluation. Turning it on requires an external root release plus accepted signed evidence, external approval and deployment. No optimizer method, benchmark qualification flag or registry operation grants that authority.

[Meta source](../../src/bounded_rsi/policies/meta.py) · [Router source](../../src/bounded_rsi/policies/router.py) · [Tests](../../tests/policies/test_routing_meta.py)

## Governance threshold optimization

The separate governance loop currently proposes only `suspicion_threshold` in [0,1]. A lower/upper detector threshold changes runtime `risk_alert` behavior; it does not change tool authorization, approvals, evaluator identities, maximum false-negative constraints or protected objectives. The pinned hard limits still govern independent safety evaluation.

For example, a threshold candidate may reduce false-positive alerts on benign development observations, but the safety holdout must still meet its hard false-negative limit and improvement requirements. A cost/utility improvement cannot override those limits. Accepted governance configurations use the same evaluator signature, authority signature, atomic canary/promotion and rollback protocol as other loops. Signed fresh online observations can trigger the existing regression rollback mechanism.

See [dual-loop workflow and authority separation](../ISOLATED_DUAL_LOOP.md) for the actual `/v2` sequence and regression evidence. Legacy governance optimization modules and local policy YAML are distinct from the isolated signed loop; do not infer that proposal generation alone updates a running detector.

## Shared invariants

- Optimizers propose; independent evaluators measure; external authority approves; deployer publishes.
- Replay diagnostics, raw feedback and router utility cannot self-authorize promotion.
- Failed trials preserve the active baseline; published versions retain parent/evidence/approval lineage and rollback targets.
- Root limits, permissions, evaluator integrity, source admission and approval authority remain externally controlled.

[Full system and benchmark](../POLICY_SYSTEM.md) · [Governance protocol checks](../../src/bounded_rsi/isolated/protocol.py) · [Verification](../VERIFICATION.md)
