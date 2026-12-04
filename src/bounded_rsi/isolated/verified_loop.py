"""Operator-side orchestration through existing isolated role APIs."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from .bootstrap import provision
from .local import LocalCluster
from .protocol import sha


def run_verified_loop(cluster, strategies, *, max_rounds, approve):
    if type(max_rounds) is not int or not 1 <= max_rounds <= 10:
        raise ValueError("verified loop requires a round limit between 1 and 10")
    snapshot = cluster.snapshot()
    events = []
    for index, strategy in enumerate(strategies):
        if index >= max_rounds:
            break
        proposal = cluster.call("optimizer", "propose", {
            "loop": "capability", "baseline": snapshot, "strategy": strategy,
        })
        if "candidate" not in proposal:
            return {"events": events, "stop_reason": proposal.get("terminated", "proposal_unavailable")}
        candidate = proposal["candidate"]
        report = cluster.evaluate(candidate)
        evidence = report["payload"].get("verified_native")
        if evidence is None:
            raise PermissionError("verified capability evidence is required")
        cluster.call("optimizer", "record", {"candidate": candidate, "report": report})
        event = {"revision": evidence["revision"], "baseline_refs": evidence["baseline_refs"],
                 "artifact_digest": evidence["artifact_digest"], "changes": evidence["changes"],
                 "accepted": report["payload"]["accepted"]}
        events.append(event)
        if event["accepted"]:
            approval = approve(candidate, report)
            if approval is None:
                return {"events": events, "stop_reason": "approval_required"}
            deployment = cluster.deploy(candidate, report, approval)
            event["deployment"] = deployment["id"]
            snapshot = cluster.snapshot()
    return {"events": events, "stop_reason": "round_limit" if len(events) == max_rounds else "strategy_space_exhausted"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--simulate-external-authority", action="store_true", required=True)
    args = parser.parse_args()
    # Source hashes identify the trusted native CPU evaluator fixture in this run.
    package = Path(__file__).resolve().parents[1]
    files = ("isolated/services.py", "runtime/__init__.py", "evaluation/__init__.py", "verified/service_evidence.py")
    contract = {"source_commit": args.source_commit,
                "evaluator_digest": sha({name: (package / name).read_text() for name in files}),
                "environment_digest": sha({"workload": "native-catalog-v1", "profile": "cpu-reference"})}
    with TemporaryDirectory() as directory:
        path = Path(directory) / "cluster"
        provision(path, verified_native=contract)
        cluster = LocalCluster(path)
        try:
            cluster.start()
            result = run_verified_loop(cluster, ("preferences", "clarify_missing"),
                                       max_rounds=2, approve=cluster.approve)
            result["audit_valid"] = cluster.call("deployer", "audit")["valid"]
            print(json.dumps(result, indent=2))
        finally:
            cluster.close()


if __name__ == "__main__":
    main()
