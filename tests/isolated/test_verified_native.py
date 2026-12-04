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


def test_resume_after_lost_evaluation_and_promotion_replies(tmp_path, monkeypatch):
    import pytest

    path = tmp_path / "cluster"
    provision(path, verified_native={"source_commit": "a"*40, "evaluator_digest": "b"*64, "environment_digest": "c"*64})
    cluster = LocalCluster(path)
    try:
        cluster.start()
        call = cluster.call
        failures = ["evaluate", "promote"]

        def interrupted(role, action, body=None, key=None):
            result = call(role, action, body, key=key)
            if failures and action == failures[0]:
                failures.pop(0)
                raise ConnectionError("lost committed response")
            return result

        monkeypatch.setattr(cluster, "call", interrupted)
        kwargs = dict(max_rounds=1, approve=cluster.approve, checkpoint=tmp_path/"workflow.json")
        for _ in range(2):
            with pytest.raises(ConnectionError):
                run_verified_loop(cluster, ["preferences"], **kwargs)
        kwargs["approve"] = lambda *_: pytest.fail("persisted approval should be reused")
        finished = run_verified_loop(cluster, ["preferences"], **kwargs)
        assert finished["events"][0]["accepted"]
        assert cluster.snapshot()["payload"]["revision"] == 2
        assert run_verified_loop(cluster, ["preferences"], **kwargs) == finished
        evaluator = Repository(path/"evaluator"/"service.db")
        with evaluator.transaction() as db:
            assert len(evaluator.objects(db, "verified-native-execution")) == 1
            identifier, = db.execute("SELECT id FROM objects WHERE kind='experience-v1'").fetchone()
        from bounded_rsi.isolated.protocol import TrustRoot
        from bounded_rsi.verified.experience import resolve_experience
        root = TrustRoot(path/"root.json", cluster.manifest["root_digest"])
        resolved = resolve_experience(evaluator, root, identifier)
        assert resolved["signed_measurement"] and not resolved["authoritative_for_promotion"]
        assert resolved["task_family"] == "native-catalog"
    finally:
        cluster.close()
