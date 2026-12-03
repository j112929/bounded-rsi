# Contributing to Bounded RSI

Use Python 3.12 or newer. From the repository root:

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e '.[test]'
python -m pytest -q
```

For a bug report, include the commit, Python version, minimal reproduction and expected behavior. For a policy change, describe the proposal surface, the evaluator evidence and any effect on existing trust roots. For a benchmark change, include the workload, configuration, raw results and reproduction command. Keep local state, credentials and private evaluation data out of contributions.

The benchmark and report provide a common starting point for reviewing claims about policy quality or execution efficiency. [Benchmark protocol](benchmarks/README.md) · [Technical report](docs/TECHNICAL_REPORT.md)
