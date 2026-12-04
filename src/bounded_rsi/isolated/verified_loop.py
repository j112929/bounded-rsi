"""Operator-side orchestration through existing isolated role APIs."""
import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import os
from itertools import islice
from uuid import uuid4

from .bootstrap import provision
from .local import LocalCluster
from .protocol import sha


def run_verified_loop(cluster, strategies, *, max_rounds, approve, checkpoint=None):
    """Resume an operator-owned journal with one writer per checkpoint."""
    if type(max_rounds) is not int or not 1 <= max_rounds <= 10:
        raise ValueError("verified loop requires a round limit between 1 and 10")
    strategies = list(islice(strategies, max_rounds))
    path = Path(checkpoint) if checkpoint is not None else None
    if path is not None and path.exists():
        state = json.loads(path.read_text())
        if (state["strategies"] != strategies or state["max_rounds"] != max_rounds
                or state["snapshot"]["payload"]["root"] != cluster.snapshot()["payload"]["root"]):
            raise PermissionError("checkpoint belongs to another workflow")
    else:
        state = {"id": uuid4().hex, "strategies": strategies, "max_rounds": max_rounds,
                 "snapshot": cluster.snapshot(), "events": [], "approval": None}

    def save():
        if path is None:
            return
        with NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
            json.dump(state, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(stream.name, path)

    save()
    for index in range(len(state["events"]), len(strategies)):
        def call(role, action, body):
            return cluster.call(role, action, body, key=f'{state["id"]}:{index}:{action}')

        proposal = call("optimizer", "propose", {
            "loop": "capability", "baseline": state["snapshot"], "strategy": strategies[index],
        })
        if "candidate" not in proposal:
            return {"events": state["events"], "stop_reason": proposal.get("terminated", "proposal_unavailable")}
        candidate = proposal["candidate"]
        report = call("evaluator", "evaluate", {"candidate": candidate})
        evidence = report["payload"].get("verified_native")
        if evidence is None:
            raise PermissionError("verified capability evidence is required")
        call("optimizer", "record", {"candidate": candidate, "report": report})
        event = {"revision": evidence["revision"], "baseline_refs": evidence["baseline_refs"],
                 "artifact_digest": evidence["artifact_digest"], "changes": evidence["changes"],
                 "accepted": report["payload"]["accepted"]}
        if event["accepted"]:
            if state["approval"] is None:
                state["approval"] = approve(candidate, report)
                if state["approval"] is None:
                    return {"events": [*state["events"], event], "stop_reason": "approval_required"}
                save()
            deployment = call("deployer", "activate", {
                "candidate": candidate, "report": report, "approval": state["approval"],
            })
            published = call("deployer", "promote", {"id": deployment["id"]})
            event["deployment"] = deployment["id"]
            snapshot = cluster.snapshot()
            if (snapshot["payload"]["revision"] != published["revision"]
                    or sha(snapshot["payload"]["capability"]) != evidence["artifact_digest"]):
                raise PermissionError("published revision is no longer current")
            state["snapshot"] = snapshot
        state["events"].append(event)
        state["approval"] = None
        save()
    reason = "round_limit" if len(state["events"]) == max_rounds else "strategy_space_exhausted"
    return {"events": state["events"], "stop_reason": reason}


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
