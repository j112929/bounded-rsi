# Benchmark ownership

Development profiles use action, puzzle and strategy preferences. The deterministic holdout generator is owned by `IndependentEvaluator` and has a persisted query budget; APIs return aggregates, not profiles.

This repository is a transparent synthetic reference. Anyone with source/host access can inspect its generator. Production must replace it with separately hosted, access-controlled holdouts and independently verified labels. Do not treat its fixed-population descriptive intervals as production statistical evidence.

## Routing sensitivity matrix

After installing the project, run from the repository root:

```sh
python benchmarks/run_matrix.py --output /tmp/routing-matrix-v1.json
```

This runs seeds 7, 19 and 43 at five horizon and budget settings. Each run pairs all four arms on the same episodes and charges meta calibration. Compare ordered `result_digest` values when reproducing the checked-in matrix. Timing fields vary by machine. Raw scores, usage and calibration selections are retained per run. The matrix uses the fixed synthetic recommendation fixture and grants no deployment authority.

[Recorded matrix](routing-matrix-v1.json) · [Technical report](../docs/TECHNICAL_REPORT.md)
