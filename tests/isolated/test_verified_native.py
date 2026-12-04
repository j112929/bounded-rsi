from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bounded_rsi.isolated.bootstrap import provision
from bounded_rsi.isolated.local import LocalCluster
from bounded_rsi.isolated.protocol import sign
from bounded_rsi.isolated.repository import Repository
from bounded_rsi.isolated.verified_loop import run_verified_loop


def test_verified_native_loop_and_artifact_binding(tmp_path):
    path = tmp_path / "cluster"
    provision(path, verified_native={"source_commit": "a"*40, "evaluator_digest": "b"*64, "environment_digest": "c"*64})
    cluster = LocalCluster(path)
    try:
        cluster.start()
        initial = cluster.snapshot()
        candidate = cluster.propose(strategy="reverse")
        report = cluster.evaluate(candidate)
        assert not report["payload"]["accepted"]
        assert "verified_native" in report["payload"]
        forged = {**report, "payload": {**report["payload"], "accepted": True}}
        request = {"candidate": candidate, "report": forged}
        assert cluster.request("authority", "approve", request).status_code == 403

        def approve(candidate, report):
            payload = report["payload"]
            bad = {**payload, "verified_native": {**payload["verified_native"], "artifact_digest": "0"*64}}
            key = Ed25519PrivateKey.from_private_bytes((path/"evaluator"/"signing.key").read_bytes())
            request = {"candidate": candidate, "report": sign(key, "evaluation-v1", bad)}
            assert cluster.request("authority", "approve", request).status_code == 403
            return cluster.approve(candidate, report)

        result = run_verified_loop(cluster, ("preferences", "clarify_missing"),
                                   max_rounds=2, approve=approve)
        first, second = result["events"]
        assert first["accepted"] and second["accepted"]
        assert first["baseline_refs"][0] == second["baseline_refs"][0]
        assert first["baseline_refs"][1] != second["baseline_refs"][1]
        assert second["revision"] > first["revision"]
        assert result["stop_reason"] == "round_limit"
        for event in reversed(result["events"]):
            cluster.call("deployer", "rollback", {"id": event["deployment"]})
        assert cluster.snapshot()["payload"]["capability"] == initial["payload"]["capability"]
        repository = Repository(path/"evaluator"/"service.db")
        with repository.transaction() as db:
            outcomes = repository.objects(db, "experience-v1")
        assert [row["accepted"] for row in outcomes] == [False, True, True]
    finally:
        cluster.close()
