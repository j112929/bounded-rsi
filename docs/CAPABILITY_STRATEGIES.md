# Adaptive capability improvement strategies

The isolated optimizer now supports `planner: "adaptive"` on `POST /v2/propose`. Existing requests keep the legacy planner for compatibility. `BoundedOptimizer.propose()` opts into the adaptive planner by default; callers can explicitly select `legacy`.

## Behavior

1. Read structured development feedback associated with the current capability configuration. Infer preference mismatch from observable input/output/score, or use one of four bounded failure categories.
2. Generate small typed configuration deltas. Ranking, missing-preference clarification and retrieval size are supported. No generated executable code, tool permission change or policy change is permitted.
3. Filter no-op configurations and configurations already proposed against the same baseline capability configuration. Pending work is not submitted twice.
4. Prioritize with bounded feedback support and signed evaluation outcomes. History from incompatible contexts is ignored; compatible history that differs only in the component being changed is transferred at half weight. These are search heuristics, not acceptance evidence.
5. Return a falsifiable hypothesis, relevant feedback references, a configuration diff and selection metadata. Independent evaluation, authority approval and deployment are unchanged.
6. Return `status: "awaiting_evaluation"` when eligible work is already pending, or `terminated: "strategy_space_exhausted"` when there are no remaining useful untried configurations. Existing iteration, depth, evaluation-budget, pause and no-progress limits still apply.

| Feedback category | Candidate changes |
| --- | --- |
| `irrelevant_results` | `strategy=preferences` |
| `missing_preference` | `workflow=clarify_missing` |
| `too_many_results` | `retrieval_k=1` or `2` |
| `insufficient_results` | `retrieval_k=4` or `6` |

Without relevant feedback, ranking and clarification are explored if they change the baseline. Retrieval changes require matching feedback. Prompt optimization is not included because the isolated deterministic runtime does not use an LLM prompt for ranking; changing it would not establish a measurable capability gain.

Raw feedback remains untrusted even if it claims high confidence or an authoritative source. Confidence support is capped. Instruction text is never interpreted as policy or executable code. Poisoned retrieval advice can generate an experiment, but a candidate that fails independent evaluation cannot be approved.

## Usage

Ingest feedback with the optimizer's credential:

```json
{
  "loop": "capability",
  "baseline": "REPLACE_WITH_SIGNED_SNAPSHOT_OBJECT",
  "source": "user",
  "confidence": 0.8,
  "observed": {
    "failure_type": "missing_preference",
    "execution_id": "OBSERVED_EXECUTION_ID"
  }
}
```

Then request a proposal with the same signed snapshot object:

```json
{
  "loop": "capability",
  "baseline": "REPLACE_WITH_SIGNED_SNAPSHOT_OBJECT",
  "planner": "adaptive"
}
```

The placeholder must be replaced with the actual JSON snapshot envelope, not a string. `strategy` cannot be supplied together with the adaptive planner; its selection must go through the bounded planning rules. `selection.score`, `gap`, `configuration_diff`, `context` and `feedback_support` explain the adaptive choice. The existing `scores` map is retained as a legacy-history diagnostic and is not the adaptive ranking score.

Retrieve an already returned candidate by retaining its proposal/idempotent response. After transient evaluator failure, retry that same candidate rather than creating a duplicate. Completed signed reports are submitted through `/v2/record` before requesting the next experiment. Old history records without context metadata are retained but do not supply transferable evidence.

The external-authority simulation can exercise the full loop:

```bash
.venv/bin/rsi dual-loop-demo --planner adaptive \
  --simulate-external-authority --directory /tmp/rsi-adaptive-example
```

Use a new directory. The explicit demo flag simulates external operators; it does not grant approval credentials to the optimizer.

## Measured result and limits

See [adaptive result](adaptive-capability-result.json) and [query comparison](capability-strategy-comparison.json). On the same deterministic synthetic task population, adaptive planning reaches success rate 1.00 in two capability evaluations, compared with four evaluations before the legacy planner first reaches 1.00. No-op filtering then stops further capability holdout queries. An integration test also prioritizes a clarification failure and measures the alternative valid path 0.25 → 0.50 → 1.00.

This measures query efficiency for the reference workload, not general optimization efficiency or real-world generalization. Retrieval changes are generated and tested, but the current holdout objective can reject them; no retrieval-improvement claim is made. Broad prompt optimization, learned retrieval policies, tool-selection strategies, external task adapters and statistical validation across diverse datasets remain future work. Safety and deployment authority remain external to the optimizer.
