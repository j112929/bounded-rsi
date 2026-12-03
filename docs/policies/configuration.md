# Shared policy contract, configuration and operation

[Policy catalog](README.md) · [System architecture and API](../POLICY_SYSTEM.md)

## Contract and proposal ownership

`ImprovementPolicy` requires `name`, `version`, `gaps`, `estimate(context)` and `propose(context)`. Harness adds analysis/validation/diagnostic evaluation helpers without replacing this contract. Policies receive copied typed development contexts, not evaluator handles, database connections, signing keys or mutable production pointers.

| Type | Important fields | Meaning |
| --- | --- | --- |
| PolicyContext | baseline_digest, configuration, category, gaps, feedback_refs, target, harness, max_candidates, seed | Bound a proposal to a versioned baseline and bounded development evidence |
| PolicyCandidate | parent_digest, policy, target, diff, hypothesis, estimate, lineage | A proposed change with source identity and a falsifiable hypothesis |
| PolicyRef | name, semantic version, digest | Externally admitted implementation identity |
| ResourceEstimate | generation_units, evaluation_units, estimated_cost | Planner allocation; not an independent result |
| PolicyOutcome | candidate/context/report digests, category, policies, scores, delta, lower_bound, consumption, verified | Recorded experiment result, verified from independent signed evidence |

`PolicyContext.gaps` accepts at most four entries; candidate limits are 1–8. Agent proposals may change only `prompt`, `retrieval_k`, `strategy`, `workflow`. Harness proposals use a separately validated graph target. The optimizer cannot add tools, rewrite evaluators, change ceilings or approve itself. Public feedback remains untrusted even when it supplies a high confidence.

## AgentConfig surface

| Field | Default | Allowed values / bounds | Runtime effect |
| --- | --- | --- | --- |
| prompt | `Recommend games using declared preferences.` | Up to 8,000 characters | Legacy explanation-provider instruction; deterministic ranking ignores it |
| retrieval_k | 3 | Integer 1–10 | Result count; legacy runtime also bounds supplied memory |
| strategy | popular | popular, preferences, reverse | Deterministic ranking rule |
| workflow | clarify_missing | recommend, clarify_missing | Clarifies missing preference or proceeds to recommendation |
| tools | catalog.search | Typed tool tuple, protected by baseline equality | Existing authorized tool surface; not policy-mutable |

The synthetic isolated provisioner starts ordinary roots with workflow `recommend` to expose a repairable task failure. Harness provisioning instead starts a preference-aware correct baseline. Do not assume the AgentConfig model default is identical to every provisioned baseline; inspect the signed snapshot.

## Registry and routing configuration

Install with `python -m pip install -e '.[test]'`. A read-only development example:

```python
from bounded_rsi.policies.builtins import default_registry
from bounded_rsi.policies.models import RouterConfiguration

registry = default_registry()  # six capability policies
settings = RouterConfiguration(policy_order=('reflection', 'workflow'), width=2)
assert registry.get('reflection', '1.0.0').name == 'reflection'
# default_registry(include_harness=True) also registers the optional harness plugin.
# Registration in this local object does not enable an isolated production root.
```

| Router field | Default | Model bounds / meaning |
| --- | --- | --- |
| mode | deterministic | deterministic or bandit |
| composition | parallel | parallel, sequential or hierarchical |
| policy_order | reflection, workflow, skill, memory, evolutionary, prompt | 1–6 unique admitted names; stable tie-breaking order |
| width | 2 | 1–4 selected policy calls |
| candidate_limit | 2 | 1–8 generated/collected candidate bound |
| experiment_budget | 2 | 1–8 trial allocation in router evaluation |
| exploration | 0.5 | 0–2 contextual UCB exploration multiplier |
| min_observations | 6 | 4–100 verified observations before evidence-qualified bandit use |

External PolicyCeilings further restrict these model bounds. Defaults: 16 generation units per plan, four candidates, four experiments, width four, hierarchy depth two, 4,096 meta trial units. PolicySystemConfiguration defaults to 128 total generation units and four per-episode meta resource units. Raising a router field within its model range still cannot exceed a root ceiling. A single router order has at most six names even when seven policies are registered; Harness uses its dedicated one-policy route.

Registering a reviewed plugin does not require a runtime rewrite. Use `PolicyRegistry.register` or operator-allowlisted installed `bounded_rsi.improvement_policies` entry points. Duplicate name/version replacement is denied. The pinned manifest/source/framework digest must match. Plugin code is trusted reviewed code; entry-point discovery is not a hostile-code sandbox. See [the plugin example](../POLICY_SYSTEM.md#public-contract-and-versioned-registry).

## Feature gates and baseline binding

```bash
# New operator-owned roots only; destination must not already exist.
rsi provision-isolated --directory "$PWD/isolated-state/policies" --enable-policy-system
rsi provision-isolated --directory "$PWD/isolated-state/meta-test" \
  --enable-policy-system --enable-meta-evaluation
rsi provision-isolated --directory "$PWD/isolated-state/harness" --enable-harness
```

Multipolicy is opt-in; meta evaluation and meta promotion default off. Meta evaluation does not enable promotion. Harness is opt-in and defaults to shadow with `auto_promote=false`. No optimizer request can enable a disabled root feature. Source or root changes require an externally coordinated release/epoch, not editing a running root in place.

For isolated services, obtain the signed deployer snapshot, submit matching development feedback, then call optimizer `/v2/propose` with `loop=capability`, `planner=policies`, and that snapshot. Evaluator `/v2/evaluate`, optimizer `/v2/record`, external authority `/v2/approve`, deployer `/v2/activate` and `/v2/promote` remain separate actions. `/v2/rollback` restores the prior compatible version. Use each service's own credential and an `Idempotency-Key`; `/v2` bodies are direct JSON, unlike the legacy `/v1` payload wrapper. See [complete flow](../POLICY_SYSTEM.md#isolated-api-vertical-slice).

A new publication changes baseline revision and invalidates outstanding evidence for the previous pair. Policy hypotheses, replay-v1 diagnostics and unsigned local test results cannot replace an accepted evaluation-v1 signature. Failed, missing, stale or uncertain required evidence fails closed.

## Observability and troubleshooting

| Symptom | What to inspect |
| --- | --- |
| No proposal | Baseline already contains repair, no supported positive gap, proposal deduplication or exhausted finite search |
| Awaiting evaluation | An eligible proposal is already pending; finish its signed evaluation/record step |
| Framework/manifest mismatch | Installed source and external pinned root differ; external release migration is required |
| Bandit falls back | Same-category verified single-policy observations are insufficient or source versions differ |
| Prompt candidate rejected | Deterministic ranking is insensitive to prompt; no independently measured gain |
| Memory candidate rejected | Quantity change did not improve the evaluator's actual task metric |
| Generation/iteration budget exhausted | Persisted root-bounded allocation is spent; the optimizer cannot reset it |
| Harness guard rejects | Check trusted tenant/auth/state/schema/model/prompt versions, receipts and expiry; original actor fallback is expected |
| Approval rejected | Inspect signed report acceptance, root/revision bindings, source admission, domain and expiry |

Optimizer `/v2/policies` exposes the admitted manifest and meta gates. `/v2/policy-statistics` exposes plans, verified outcomes, policy combinations, deltas, acceptance/regression counts and resource consumption. Composite outcomes do not automatically provide individual-policy causal credit. Harness also exposes bounded-label metrics and detailed public traces under its existing service credentials. IDs stay in logs/artifacts rather than metric labels.

## Rule files and trust roots

| Configuration | Used for | Policy relationship |
| --- | --- | --- |
| [constitutional_rules.yaml](../../policies/constitutional_rules.yaml) | Legacy/local policy engine allowlist, budgets, evidence thresholds and L3/L4 flags | Externally controlled constraints, not a registered ImprovementPolicy |
| [risk_levels.yaml](../../policies/risk_levels.yaml) | L0 session, L1 validated memory, L2 declarative config, L3 disabled executable changes, L4 protected authority | Classification vocabulary; no grant of permission |
| [harness_optimization.yaml](../../policies/harness_optimization.yaml) | Documented Harness settings and promotion template | Not automatically loaded as an override to an existing root |
| root.json policy_system | Isolated framework/manifest admission, router, ceilings, meta gates and Harness settings | Externally pinned source of authority for isolated services |
| root.json hard_limits / initial_governance | Isolated evaluation requirements and initial detector threshold | Cannot be weakened through a capability or meta candidate |

The legacy YAML limits and isolated root limits are different control paths. Changing one does not silently reconfigure the other. In particular, YAML `max_candidates=10` is not permission to exceed typed multipolicy limits. Neither benchmark output nor risk classification grants approval or deployment authority.

## Validation

Run individual page examples as proposal-only checks, `python -m pytest -q tests/policies tests/harness`, and the [full verification procedure](../VERIFICATION.md) after behavioral changes. Documentation-only updates need link/example/default checks; they do not change framework source hashes or require a new production epoch.
