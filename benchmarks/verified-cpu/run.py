"""Disposable CPU demo with explicitly simulated independent approval."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bounded_rsi.isolated.protocol import public_key, sha, sign
from bounded_rsi.verified.baseline import BaselineManifest, Cohort
from bounded_rsi.verified.frontier import VerifiedFrontier
from bounded_rsi.verified.integrity import IntegrityGuard, file_digest
from bounded_rsi.verified.judge import CleanImageJudge


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--simulate-external-authority", action="store_true", required=True)
    args = parser.parse_args()

    hardware = {"profile": "cpu-reference"}
    environment = sha({"image": args.image, "cpus": 1, "memory_mib": 256,
                       "network": "none", "hardware_profile": hardware})
    with TemporaryDirectory(dir=Path.cwd()) as directory:
        dataset = Path(directory) / "cases.json"
        dataset.write_text(json.dumps({"environment_digest": environment, "cases": [
            {"input": {"genre": "puzzle"}, "output": {"decision": "recommend", "games": ["g3", "g4", "g5"]}},
            {"input": {}, "output": {"decision": "clarify", "games": []}},
        ]}))
        dataset.chmod(0o444)
        cohort = Cohort(task_id="cpu-recommendations", task_version="1", cohort_version="1",
                        dataset_hash=file_digest(dataset), evaluator_hash=args.image.rsplit(":", 1)[-1],
                        environment_digest=environment, hardware_profile=hardware,
                        metric_schema={"quality": "maximize"})
        guard = IntegrityGuard({dataset: cohort.dataset_hash}, {"strategy": ("popular", "preferences")})
        judge = CleanImageJudge(args.image, dataset, guard)
        evaluator, authority = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
        frontier = VerifiedFrontier(Path(directory) / "state.db", public_key(evaluator), public_key(authority))
        manifests = []
        for strategy in ("popular", "preferences"):
            config = {"strategy": strategy}
            result = judge.evaluate(config, cohort)
            manifests.append(BaselineManifest(
                cohort=cohort, artifact_hash=sha(config), policy_version="cpu-reference-v1",
                source_commit=args.source_commit, baseline_metrics=result.metrics,
                created_at=datetime.now(timezone.utc),
            ))
        original, improved = manifests
        original_id = frontier.register_original(original)
        # Exact score differences on this fixed two-case fixture, not population intervals.
        delta = result.uncertainty["quality"][0] - original.baseline_metrics["quality"]
        evidence = sign(evaluator, "verified-evaluation-v1", {
            "candidate": improved.model_dump(mode="json"), "baseline_refs": [original_id, original_id],
            "revision": 0, "correct": result.correct, "integrity_passed": True, "within_budget": True,
            "improvement_lower_bounds": {"quality": delta},
        })
        trial, accepted = frontier.admit(evidence)
        if not accepted:
            raise RuntimeError("CPU verification rejected the candidate")
        frontier.promote(trial, sign(authority, "verified-promotion-v1", {
            "trial_id": trial, "cohort_id": cohort.identifier, "pointer": frontier.pointer(cohort.identifier),
        }))
        assert frontier.pair(cohort.identifier) == (original, improved)
        frontier.rollback(cohort.identifier, original_id, sign(authority, "verified-rollback-v1", {
            "cohort_id": cohort.identifier, "target_id": original_id, "pointer": frontier.pointer(cohort.identifier),
        }))
        print(json.dumps({"baseline_quality": original.baseline_metrics["quality"],
                          "candidate_quality": improved.baseline_metrics["quality"],
                          "rollback_restored_original": frontier.pair(cohort.identifier) == (original, original)}))


if __name__ == "__main__":
    main()
