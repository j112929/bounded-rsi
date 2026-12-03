# Bounded RSI 2.0 — Governed Agent Improvement on Controlled Workloads

## Abstract

Bounded RSI separates agent improvement proposals from independent evaluation, approval and deployment. We study when policy selection improves task quality under a shared resource ceiling, and whether guarded harness optimization can remove metered callbacks while preserving task outputs. Across 15 routing configurations, bounded meta selection met the synthetic qualification criteria in three runs, all at 512 episodes and a budget of four units per episode. In a separate 48-task harness experiment, two successive approved graph mutations reduced mock callbacks from 144 to 48 while observed task quality stayed at 1.0. Measured harness latency increased.

## System design

The capability loop generates declarative agent configuration or decision graph candidates. The governance loop separately evaluates detector-threshold proposals under externally pinned safety limits. The five-role deployment isolates optimizer, evaluator, authority, deployer and runtime credentials. Signed evaluation and approval bind evidence to a candidate and baseline. The deployer owns canary publication and rollback. Graph optimization starts in shadow mode and retains the baseline actor path for guard misses. [Architecture and protocol](ISOLATED_DUAL_LOOP.md) · [Policy catalog](policies/README.md)

## Experiment A — Policy selection under matched ceilings

Each run compares static execution, fixed Reflection, adaptive routing and bounded meta routing on identical holdout episodes. Meta chooses a router using 12 development episodes. The episode IDs are disjoint. The suite changes generator seed, evaluation horizon and per-episode budget. It charges baseline scoring, policy generation, candidate trials and meta calibration. Resource units are simulator accounting units. The shared ceiling permits different actual consumption per arm.

The table reports observed task success. All three seeds share the same values at each setting. Qualification also checks paired improvement evidence and whether meta improves gain per total unit after calibration.

| Episodes | Budget | Static | Reflection | Adaptive | Meta | Meta qualified |
| ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 40 | 4 | 25% | 75% | 87.5% | 100% | 0/3 |
| 128 | 2 | 25% | 25% | 25% | 25% | 0/3 |
| 128 | 4 | 25% | 75% | 87.5% | 100% | 0/3 |
| 128 | 8 | 25% | 100% | 87.5% | 100% | 0/3 |
| 512 | 4 | 25% | 75% | 87.5% | 100% | 3/3 |

At budget two, the arms tied. At budget eight, Reflection matched meta quality and exceeded adaptive quality. At budget four, the meta quality gain appeared at every horizon, but calibration only paid off by the measured efficiency criterion at 512 episodes. In the seed-7 long run, the four arms used 512, 1,536, 1,792 and 2,006 units. The common ceiling was 2,292 units, and meta used 214 units for calibration. [Raw matrix](../benchmarks/routing-matrix-v1.json) · [Reproduction protocol](../benchmarks/README.md)

## Experiment B — Guarded callback optimization

The mock harness uses a read-only recommendation catalog. It compares each candidate with its immediate parent on paired heldout tasks, with separate adversarial and fresh gateway checks. Generation one substitutes a deterministic callback under a certificate. Generation two adds guarded decision reuse. Each accepted version serves as the next parent after simulated external approval. The demonstration restores the baseline via two rollbacks.

| Comparison | Calls | Input and output words | Aggregate execution seconds |
| --- | --- | --- | --- |
| Baseline → generation 1 | 144 → 96 | 8,844 → 5,064 | 0.0448 → 0.0618 |
| Generation 1 → generation 2 | 96 → 48 | 5,064 → 1,284 | 0.0521 → 0.1130 |

Observed heldout quality remained 1.0. Evaluation itself consumed 67,656 words across its cohorts. The mock provider has zero inference cost, and word counts measure its actual usage. The recorded latency reflects local execution with very inexpensive callbacks. [Harness measurements](harness-benchmark.json) · [Harness protocol and limitations](harness-optimization-policy.md)

## Reproducibility and validity

The routing suite retains per-episode scores and consumption, deterministic digests and elapsed timing. Identical seed results reflect the small fixed fixture family and balanced workload. They provide a repeatability check with limited coverage of task variation. Paired intervals describe these synthetic cases. The benchmark does not estimate real model billing or production generalization. The harness experiment is a separate workload and its results cannot be pooled with the routing arms. Container checks establish the tested credential, mount and network boundaries under a trusted host operator. [Verification](VERIFICATION.md)
