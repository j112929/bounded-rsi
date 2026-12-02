# Benchmark ownership

Development profiles use action, puzzle and strategy preferences. The deterministic holdout generator is owned by `IndependentEvaluator` and has a persisted query budget; APIs return aggregates, not profiles.

This repository is a transparent synthetic reference. Anyone with source/host access can inspect its generator. Production must replace it with separately hosted, access-controlled holdouts and independently verified labels. Do not treat its fixed-population descriptive intervals as production statistical evidence.
