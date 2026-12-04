"""Reproduce a diagnostic transfer comparison on fixed synthetic families."""
import json

from bounded_rsi.policies.builtins import default_registry
from bounded_rsi.policies.engine import PolicyCeilings
from bounded_rsi.policies.models import RouterConfiguration
from bounded_rsi.policies.transfer import evaluate_transfer
from bounded_rsi.runtime.models import AgentConfig


def episode(family, profile, gap, seed):
    return {
        "task_family": family, "category": "mixed", "seed": seed,
        "configuration": AgentConfig(workflow="recommend").model_dump(mode="json"),
        "gaps": {gap: 1},
        "tasks": [{"input": profile, "truth": profile}],
    }


def main():
    seeds = (7, 19, 43)
    development = [episode("explicit-preference", {"genre": "puzzle"}, "irrelevant_results", seed)
                   for seed in seeds]
    heldout = [episode("missing-preference", {}, "missing_preference", seed) for seed in seeds]
    # This diagnostic uses frozen operator-selected configurations and fixture construction.
    result = evaluate_transfer(
        development, heldout, holdout_digest="7c2cc2ba572678bf168283b9cfb5f27de95de59b805a3bb0ccdecc9d68d2e0f9",
        incumbent=RouterConfiguration(policy_order=("memory",), width=1),
        proposed=RouterConfiguration(policy_order=("workflow",), width=1),
        registry=default_registry(), ceilings=PolicyCeilings(), resource_budget=4,
    )
    print(json.dumps({"seeds": seeds, "synthetic": True, **result}, indent=2))


if __name__ == "__main__":
    main()
