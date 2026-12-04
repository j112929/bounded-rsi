"""Baseline manifests for the isolated native evaluator and its existing deployer."""
from datetime import datetime, timezone
import math

from bounded_rsi.isolated.protocol import sha
from bounded_rsi.verified.baseline import BaselineManifest, Cohort, compare_baselines


def baseline_manifest(root, configuration, score):
    policy = root.rules["verified_native"]
    cohort = Cohort(
        task_id="native-catalog", task_version="1", cohort_version=root.digest,
        dataset_hash=root.rules["holdout_digest"], evaluator_hash=policy["evaluator_digest"],
        environment_digest=policy["environment_digest"], hardware_profile={"profile": "native-cpu"},
        metric_schema={"success_rate": "maximize"},
    )
    return BaselineManifest(
        cohort=cohort, artifact_hash=sha(configuration), source_commit=policy["source_commit"],
        policy_version="native-catalog-v1", baseline_metrics={"success_rate": score},
        created_at=datetime.fromtimestamp(0, timezone.utc),
    )


def evidence_for(root, candidate, baseline, scores, consumption, execution):
    manifests = [
        baseline_manifest(root, config, score) for config, score in zip(
            (root.rules["initial_capability"], baseline["capability"], candidate["configuration"]),
            scores, strict=True,
        )
    ]
    origin, parent, trial = manifests
    return {
        "schema_version": 2,
        "declared_environment": root.rules["verified_native"]["environment_digest"],
        "execution_record": execution,
        "execution_digest": sha(execution),
        "manifests": [manifest.model_dump(mode="json") for manifest in manifests],
        "baseline_refs": [origin.baseline_id, parent.baseline_id],
        "artifact_digest": trial.artifact_hash,
        "policy_digest": sha(candidate.get("policy_lineage") or candidate["strategy"]),
        "evaluator_identity": sha(root.rules["public_keys"]["evaluator"]),
        "cohort_id": trial.cohort.identifier,
        "revision": baseline["revision"],
        "consumption": consumption,
        "changes": compare_baselines(trial, origin, parent),
    }


def verify_native_evidence(root, candidate, baseline, report):
    evidence = report.get("verified_native")
    if not isinstance(evidence, dict):
        raise PermissionError("verified native evidence required")
    try:
        scores = [BaselineManifest.model_validate(item).baseline_metrics["success_rate"]
                  for item in evidence["manifests"]]
        consumption = report["consumption"]
        elapsed = consumption["elapsed_seconds"]
        if (len(scores) != 3 or not all(0 <= score <= 1 for score in scores)
                or consumption["evaluation_units"] != 3 or not math.isfinite(elapsed) or elapsed < 0):
            raise ValueError("invalid native measurement")
        execution = evidence["execution_record"]
        if (execution["candidate"] != sha(candidate) or execution["revision"] != baseline["revision"]
                or execution["evaluation_id"] != report["id"]
                or execution["samples"] != report["samples"]
                or execution["scored_rows"] != 3 * report["samples"]
                or execution["consumption"] != consumption):
            raise ValueError("execution record binding mismatch")
        identity = execution["observed_runtime"]
        if set(identity) != {"python", "machine", "system"} or not all(
            isinstance(value, str) and 0 < len(value) <= 160 for value in identity.values()
        ):
            raise ValueError("missing observed runtime identity")
        if set(execution["intervals"]) != {"B0", "Bt"}:
            raise ValueError("missing paired uncertainty")
        for label, parent in (("B0", scores[0]), ("Bt", scores[1])):
            low, high = execution["intervals"][label]
            delta = scores[2] - parent
            if not all(math.isfinite(x) for x in (low, high)) or not low-1e-12 <= delta <= high+1e-12:
                raise ValueError("invalid paired uncertainty")
            if report["accepted"] and low <= root.rules["hard_limits"]["min_improvement"]:
                raise ValueError("insufficient paired uncertainty")
        if execution["intervals"]["Bt"][0] != report["lower_bound"]:
            raise ValueError("inconsistent reported lower bound")
        expected = evidence_for(root, candidate, baseline, scores, consumption, execution)
        if (expected != evidence or scores[1] != report["baseline_metrics"]["success_rate"]
                or scores[2] != report["candidate_metrics"]["success_rate"]
                or (report["accepted"] and min(expected["changes"][key]["success_rate"]
                                               for key in ("B0", "Bt")) <= 0)):
            raise ValueError("native evidence binding mismatch")
    except (KeyError, TypeError, ValueError) as exc:
        raise PermissionError("invalid verified native evidence") from exc
