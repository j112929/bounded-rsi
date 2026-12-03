# Policy documentation

This catalog describes the code currently shipped, including finite search spaces and evaluation limits. All seven improvement policies are proposal-only. Six are registered by default in the opt-in multipolicy framework; Harness is admitted only when an external operator enables it. Registry admission does not authorize production promotion.

| Registry name | Implementation | Main purpose | Candidate target | Default availability |
| --- | --- | --- | --- | --- |
| [reflection](reflection.md) | ReflectionPolicy | Repair dominant ranking/clarification failures | AgentConfig | Six-policy registry |
| [memory](memory.md) | MemoryPolicy | Tune retrieval/result count | AgentConfig | Six-policy registry |
| [skill](skill.md) | SkillEvolutionPolicy | Combine preference and clarification repairs | AgentConfig | Six-policy registry |
| [prompt](prompt.md) | PromptEvolutionPolicy | Curated prompt refinement | AgentConfig | Six-policy registry |
| [evolutionary](evolutionary.md) | EvolutionarySearchPolicy | Seeded finite crossover of repairs | AgentConfig | Six-policy registry |
| [workflow](workflow.md) | WorkflowOptimizationPolicy | Clarify missing preferences | AgentConfig | Six-policy registry |
| [harness_optimization](harness.md) | HarnessOptimizationPolicy | Remove unnecessary metered callback work under guards | DecisionGraph | Explicit opt-in, shadow |

The entire multipolicy extension is off for ordinary legacy roots. Each policy page documents exact triggers, no-op behavior, mutable fields, estimates, a proposal example, evidence requirements and current limitations.

## Start here

1. Read [shared contracts, configuration and operation](configuration.md).
2. Choose a policy above based on the observed failure; its hypothesis is a proposal, not evidence of success.
3. Use the [existing signed evaluation/approval/deployment workflow](../POLICY_SYSTEM.md#isolated-api-vertical-slice). Failed, regressive or uncertain experiments leave the baseline unchanged.
4. Read [routing, meta optimization and governance controls](control-plane.md) before changing how policies are selected or evaluated.

## Related mechanisms

| Mechanism | Relationship to the policy registry | Reference |
| --- | --- | --- |
| Legacy/adaptive capability planners | Existing alternative proposal planners; not extra registered policies | [Capability strategies](../CAPABILITY_STRATEGIES.md) |
| Deterministic / contextual-bandit router | Selects admitted policies; no approval authority | [Control plane](control-plane.md) |
| MetaPolicyOptimizer | Proposes bounded router data; not a seventh/eighth capability plugin | [Control plane](control-plane.md) |
| Governance threshold optimization | Separate governance loop and evaluator; cannot weaken external hard limits | [Control plane](control-plane.md) |
| Constitutional / risk YAML | Externally controlled rules and classification; not improvement plugins | [Configuration](configuration.md#rule-files-and-trust-roots) |

## Evidence and maturity

The capability benchmark is a fixed recommendation workload; the Harness benchmark uses actual MockLLM callbacks and read-only native catalog operations. Neither establishes general memory learning, arbitrary skill synthesis, real model cost savings or safe autonomous production rollout.

- [Multipolicy benchmark and limitations](../POLICY_SYSTEM.md#reproducible-matched-budget-benchmark)
- [Harness design and measured results](../harness-optimization-policy.md)
- [Verification and container boundaries](../VERIFICATION.md)
