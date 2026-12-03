"""Run a fixed sensitivity matrix over routing budgets and horizons."""
import argparse
import json
from pathlib import Path

from bounded_rsi.policies.benchmark import benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    for seed in (7, 19, 43):
        for episodes, budget in ((40, 4), (128, 2), (128, 4), (128, 8), (512, 4)):
            result = benchmark(seed, episodes, budget)
            runs.append({
                "seed": seed, "episodes": episodes, "budget": budget,
                "result_digest": result["result_digest"],
                "metrics": result["metrics"], "comparisons": result["comparisons"],
                "qualified": result["rollout_evidence_sufficient"],
                "meta_amortized_efficiency_improved": result["meta_amortized_efficiency_improved"],
                "reproducible": result["reproducible"],
            })
    args.output.write_text(json.dumps({
        "schema_version": 1, "synthetic": True,
        "production_promotion_authorized": False, "runs": runs,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
