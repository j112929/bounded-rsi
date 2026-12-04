"""Trusted CPU judge for a declarative recommendation policy."""
import json
from pathlib import Path
import sys

from bounded_rsi.runtime import recommend
from bounded_rsi.runtime.models import AgentConfig


def main():
    fixture = json.loads(Path("/judge/dataset.json").read_text())
    candidate = json.load(sys.stdin)
    cfg = AgentConfig.model_validate(candidate)
    cases = fixture["cases"]
    correct = sum(recommend(cfg, case["input"]) == case["output"] for case in cases)
    quality = correct / len(cases)
    print(json.dumps({
        "metrics": {"quality": quality},
        "uncertainty": {"quality": [quality, quality]},
        "correct": correct == len(cases),
        "environment_digest": fixture["environment_digest"],
    }))


if __name__ == "__main__":
    main()
