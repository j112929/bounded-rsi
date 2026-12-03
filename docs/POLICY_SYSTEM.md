# Bounded multi-policy improvement system

This opt-in extension reuses the existing isolated evaluator, approval authority, deployment controller, immutable repository, feedback classifier and runtime. It adds proposal-only policies and router data; it does not replace the runtime or grant optimizers signing/deployment authority.

## Feature gates and provisioning

Existing roots and clients continue to use `legacy` or `adaptive`. To provision a new **operator-controlled synthetic test environment**:

```bash
rsi provision-isolated --directory "$PWD/isolated-state/policies" --enable-policy-system
```

This enables policy proposals and statistics, not advanced meta evaluation or meta production promotion. After validating evaluation/governance infrastructure, an operator can provision an isolated qualification environment:

```bash
rsi provision-isolated --directory "$PWD/isolated-state/meta-test" \
  --enable-policy-system --enable-meta-evaluation
```

There is no CLI switch that autonomously enables meta promotion. Its root field defaults to `false`. Production router activation requires an externally released root permitting it, an accepted independently signed evaluation, separate external approval and a deployer operation. Tests explicitly simulate that authority on temporary roots. Changing a root requires coordinated external epoch migration; service databases refuse an unrelated root/role.

The [configuration reference](policies/configuration.md) documents defaults, bounds and rule-file ownership. The externally pinned `policy_system` configuration defines the framework digest, admitted policy versions/source digests, plugin allowlist, initial router, resource ceilings, generation budget, meta evaluation flag and promotion flag. An optimizer request/environment variable cannot raise these limits or admit a plugin.

## Public contract and versioned registry

`bounded_rsi.policies.ImprovementPolicy` exposes:

```python
name: str
version: str
gaps: tuple[str, ...]
def estimate(context: PolicyContext) -> ResourceEstimate: ...
def propose(context: PolicyContext) -> list[PolicyCandidate]: ...
```

Typed contexts include `target=agent|harness` and optional public harness development data, as well as a versioned baseline configuration/digest, a bounded category, development failure weights, feedback references, candidate count and deterministic seed. They contain no database, evaluator, signing key, production configuration handle or protected cases. The engine deep-copies contexts before calls.

Candidates include a parent digest, versioned source reference, typed configuration delta, falsifiable hypothesis and resource estimate. Outcomes include signed-report digest, baseline/category context, participating policy references, measured delta/confidence bound, acceptance, resource units and elapsed time. Raw feedback can guide proposal priority but cannot create a verified outcome.

`PolicyRegistry.register()` rejects replacement of the same name/version. `get(name, version)` resolves explicit versions; omitted versions resolve the newest registered version inside the externally fixed manifest. Discovery uses installed `bounded_rsi.improvement_policies` entry points **only when explicitly allowlisted by the operator** and verifies their source references. Adding a reviewed plugin needs no core runtime change. Adding code/versions to production requires external manifest admission; agents cannot upload executable code.

Example trusted plugin:

```python
from bounded_rsi.policies.builtins import ReflectionPolicy

class ProductReflection(ReflectionPolicy):
    name = 'product_reflection'
    version = '1.0.0'
```

Register it with `registry.register(ProductReflection())`, or package an installed entry point and have the external operator authorize its manifest. A plugin runs as trusted reviewed code, not as an untrusted Python sandbox; source admission and separate mounts are essential. New tools/executable workflows remain outside the proposal allowlist.

## Seven registered policy implementations

| Policy | Current bounded implementation | Current limitation |
| --- | --- | --- |
| Reflection | Repairs the dominant observable ranking or clarification failure | Deterministic structured reflection, not hidden model reasoning |
| Memory | Proposes existing retrieval-limit changes for too many/few results | Tunes the shared retrieval knob; no autonomous knowledge ingestion |
| Skill evolution | Composes a reusable declarative preference/clarification recipe | No new executable tool implementation |
| Prompt evolution | Generates a bounded curated prompt refinement | Pure simulator ranking ignores prompts, so ineffective changes are rejected |
| Evolutionary search | Seeded bounded crossover of declarative repair genes | Small finite search, no model training or self-modifying code |
| Workflow optimization | Repairs missing-preference clarification order | Uses existing allowlisted workflow enum only |

The optional seventh policy is [HarnessOptimizationPolicy](policies/harness.md), which proposes versioned decision graphs and reuses the same signed evaluation/approval infrastructure. It requires explicit external admission and defaults to shadow. See the [complete policy catalog](policies/README.md) for exact per-policy algorithms, examples, configuration, limitations and tests.

Agent-target patches are restricted to `prompt`, `retrieval_k`, `strategy` and `workflow`. `AgentConfig` validation and the external candidate checker preserve tool permissions. Policies cannot change objectives, holdouts, approvals, resource ceilings or deployment state.

## Routing and composition

The deterministic router ranks admitted policies by bounded failure coverage with stable tie-breaking. Routing output explains coverage scores, order and selected policies.

A router configured with `mode=bandit` initially falls back to deterministic routing. It uses cost-normalized contextual UCB only after enough verified observations exist for the same task category and at least two policy arms. Version/source mismatches and unverified history are ignored. Composite outcomes are not incorrectly attributed as independent single-policy causal evidence. Router decisions are reproducible from settings, context, version manifest and outcome history. The confidence/bonus is a search heuristic, not approval evidence.

Composition is bounded by external width/depth/candidate limits:

- **Parallel:** independent proposal calls run concurrently; results are collected/deduplicated in deterministic order.
- **Sequential:** subsequent policies see the previous tentative configuration; the engine returns complete and intermediate deltas against the original parent.
- **Hierarchical:** a bounded parent-to-child chain can skip an inapplicable parent and use a fallback child. This is a small hierarchy, not an unrestricted recursive DAG.

Tentative configurations never replace the active baseline. Unsafe or failing policy calls produce structured failed-generation records and consume their generation allocation. Every plan records policy calls, configuration deltas, lineage, routing explanation, resource use and elapsed time.

## Isolated API vertical slice

Existing service credentials and `Idempotency-Key` rules apply. JSON bodies use the direct `/v2` protocol, not the legacy `/v1` wrapper.

1. `deployer /v2/snapshot`: obtain the signed baseline. Enabled roots include the active `meta` router configuration.
2. `optimizer /v2/feedback`: submit untrusted observable development failures for that baseline.
3. `optimizer /v2/propose`: send `{"loop":"capability","planner":"policies","baseline":SIGNED_SNAPSHOT}`.
4. `evaluator /v2/evaluate`: independently evaluate the candidate on private mounted cases. Baseline and candidate evaluation consumption are reported; failed/regressive/inconclusive candidates are rejected.
5. `optimizer /v2/record`: ingest the signed report. The service verifies its signature/bindings and persists a typed policy outcome; repeated recording is denied.
6. External authority `/v2/approve`, then deployer `/v2/activate` and `/v2/promote`: ordinary independent approval, canary and deployment gates remain mandatory.
7. Deployer `/v2/rollback`: restore the previous compatible configuration with a monotonically increasing revision.

Candidate envelopes bind `policy_lineage` and `plan_digest` into the existing signed-report/approval chain. Each policy reference must be in the external manifest. Pre-extension signed candidates without these optional fields retain their original digest during verification.

`optimizer /v2/policies` returns the admitted registry/gates. `/v2/policy-statistics` returns immutable local plans, outcomes and aggregated acceptance/regression/delta/resource metrics. Independently rejected experiments are also retained in the evaluator's own database, even if the optimizer never records their reports.

`evaluator /v2/replay` accepts a candidate and at most 256 observable historical rows (`execution_id`, `input`). It persists a separately signed `replay-v1` diagnostic. It neither reads protected labels for the replay nor changes a baseline. That receipt **cannot** replace `evaluation-v1` evidence for approval. Replay has a persisted call budget; invalid/unavailable required evaluation fails closed.

## Bounded meta-policy optimization

`optimizer /v2/propose` with `loop=meta` generates a router-data candidate. An optional `diff` can select a specific authorized experiment; without it, a finite search proposes untried composition, routing/exploration or candidate/experiment-planning settings.

Authorized fields are router mode, composition, policy order, width, candidate limit, experiment allocation, exploration and minimum observation threshold. Values must satisfy fixed external ceilings. No permission, source-code, resource-ceiling, objective, evaluator or approval field is accepted.

The evaluator compares baseline and candidate routers on separately mounted routing episodes with identical total per-episode resource caps. It accounts for policy generation, baseline scoring and candidate trials, checks category regressions, confidence/evidence sufficiency and the persisted independent meta-trial budget. Candidate routing is simulated without changing the active router. Missing budget/evaluation evidence is rejected at the authority/deployment boundary as well.

Meta promotion stays off by default. If independently authorized for a release, the same signed approval, atomic consume, canary, global-revision and rollback rules apply. Publishing any loop invalidates outstanding evidence for the prior version pair/router. No benchmark result, optimizer method or policy registry registration grants promotion authority.

## Reproducible matched-budget benchmark

```bash
rsi policy-benchmark --seed 7 --episodes 512 --budget 4 \
  --output benchmarks/policy-system-v1.json
```

The trusted offline evaluator freezes meta selection on development episodes, then compares all four approaches on different episode IDs. Each arm has the same calibration allowance, total end-to-end ceiling and per-episode operating cap. **Actual usage can differ**. Meta calibration and baseline scoring are charged; they are not free hidden work. Resource units are declared policy-generation costs and simulator evaluations, not dollars. Elapsed time is measured separately and excluded from the reproducibility digest.

Recorded seed-7 result:

| Approach | Task success | Actual total units | Common total ceiling |
| --- | ---: | ---: | ---: |
| Static Agent | 0.250 | 512 | 2292 |
| Single-policy RSI | 0.750 | 1536 | 2292 |
| Adaptive RSI | 0.875 | 1792 | 2292 |
| Bounded Meta-RSI | 1.000 | 2006 | 2292 |

Meta's 2006 units include 214 units of development calibration. At this 512-episode horizon, measured gain per total unit exceeds Adaptive RSI. At a short 40-episode horizon the calibration cannot be amortized: the efficiency/rollout qualification flag is false. Tight budgets that cannot support a composition also fail qualification. These negative checks are tested.

The output provides score series, deterministic result digest, registry versions, development/holdout digests, actual cost, confidence summaries and qualification flags. `production_promotion_authorized` is always false. Qualification is evidence for an external review, not an activation command.

The shipped fixtures are transparent synthetic examples in a fixed task family. Disjoint episode IDs and descriptive normal intervals do not establish production generalization, secret datasets or mathematical convergence. Real production qualification needs independently held cases, calibrated resource/cost measurements and task-specific regression criteria.

## Validation and operational limits

Run `pytest -q`. For container checks after rebuilding `bounded-rsi:isolated`:

```bash
python deploy/verify_isolation.py --policy-system
```

The check validates five separate stores/credentials/mounts, a versioned policy publication, real runtime behavior, signed history/statistics, independent meta evaluation, disabled meta promotion, diagnostic replay and governance rollback. It removes its own temporary containers/network.

Structured JSON logging is enabled by the isolated environment factory. Routing/plans/outcomes and resource statistics are persisted; existing OpenTelemetry execution instrumentation remains available. External SDK/exporter setup is operator-controlled.

This remains a reference deployment with fixed side-effect-free tasks and reviewed plugins. It does not provide arbitrary hostile-code execution, dynamic code admission, external KMS/audit anchoring, root-epoch migrations, model-weight updates, production HA or proven real-world benefit. Existing `legacy`/`adaptive` behavior remains supported; the new policy and advanced-meta gates default off.
