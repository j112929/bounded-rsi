from datetime import datetime, timezone
import sqlite3

import pytest

from bounded_rsi.verified.baseline import BaselineManifest, BaselineStore, Cohort, compare_baselines


def baseline():
    return BaselineManifest(
        cohort=Cohort(task_id="catalog", task_version="1", cohort_version="1",
                      dataset_hash="a"*64, evaluator_hash="b"*64, environment_digest="c"*64,
                      hardware_profile={"arch": "cpu"}, metric_schema={"quality": "maximize", "cost": "minimize"}),
        source_commit="a"*40, artifact_hash="d"*64, policy_version="1",
        baseline_metrics={"quality": 0.5, "cost": 3},
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def test_origin_persists_and_rejects_drift(tmp_path):
    origin = baseline()
    store = BaselineStore(tmp_path/"db")
    assert store.register_original(origin) == origin.baseline_id
    store = BaselineStore(tmp_path/"db")
    assert store.register_original(origin) == origin.baseline_id
    assert store.pair(origin.cohort.identifier) == (origin, origin)
    changed = origin.cohort.model_copy(update={"environment_digest": "e"*64})
    with pytest.raises(PermissionError, match="explicitly version"):
        store.register_original(origin.model_copy(update={"cohort": changed}))
    with pytest.raises(PermissionError, match="incomparable"):
        compare_baselines(origin.model_copy(update={"cohort": changed}), origin, origin)
    changed = changed.model_copy(update={"cohort_version": "2"})
    store.register_original(origin.model_copy(update={"cohort": changed}))
    assert store.pair(origin.cohort.identifier) == (origin, origin)


def test_tampering_and_dual_baseline_comparison(tmp_path):
    origin = baseline()
    store = BaselineStore(tmp_path/"db")
    identifier = store.register_original(origin)
    with store.repository.transaction() as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("UPDATE verified_origins SET baseline_id='wrong'")
        assert store.repository.verify_audit(db)
        db.execute("DROP TRIGGER objects_no_update")
        db.execute("UPDATE objects SET body='{}' WHERE id=?", (identifier,))
    with pytest.raises(PermissionError, match="integrity"):
        store.pair(origin.cohort.identifier)
    current = origin.model_copy(update={"baseline_metrics": {"quality": 0.75, "cost": 2}})
    assert compare_baselines(current, origin, current) == {
        "B0": {"quality": 0.25, "cost": 1}, "Bt": {"quality": 0, "cost": 0},
    }


def test_signed_frontier_cas_and_rollback(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from bounded_rsi.isolated.protocol import public_key, sign
    from bounded_rsi.verified.frontier import VerifiedFrontier

    evaluator, authority = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    store = VerifiedFrontier(tmp_path/"db", public_key(evaluator), public_key(authority))
    origin = baseline()
    original_id = store.register_original(origin)
    cohort = origin.cohort.identifier
    candidate = origin.model_copy(update={"baseline_metrics": {"quality": 0.75, "cost": 2}})
    report = {"candidate": candidate.model_dump(mode="json"), "baseline_refs": [original_id, original_id],
              "revision": 0, "correct": True, "integrity_passed": True, "within_budget": True,
              "improvement_lower_bounds": {"quality": 0.1}}
    rejected, qualified = store.admit(sign(evaluator, "verified-evaluation-v1", {**report, "correct": False}))
    assert not qualified
    with pytest.raises(PermissionError):
        store.promote(rejected, sign(authority, "verified-promotion-v1", {
            "trial_id": rejected, "pointer": store.pointer(cohort), "cohort_id": cohort,
        }))
    trial, qualified = store.admit(sign(evaluator, "verified-evaluation-v1", report))
    assert qualified
    assert store.select(cohort) == [trial]
    assert store.select(cohort, "cost") == [trial]
    approval = sign(authority, "verified-promotion-v1", {
        "trial_id": trial, "pointer": store.pointer(cohort), "cohort_id": cohort,
    })
    assert store.promote(trial, approval) == candidate.baseline_id
    with pytest.raises(PermissionError):
        store.promote(trial, approval)
    store = VerifiedFrontier(tmp_path/"db", public_key(evaluator), public_key(authority))
    assert store.pair(cohort) == (origin, candidate)
    store.rollback(cohort, original_id, sign(authority, "verified-rollback-v1", {
        "cohort_id": cohort, "target_id": original_id, "pointer": store.pointer(cohort),
    }))
    assert store.pair(cohort) == (origin, origin)
    assert store.pointer(cohort)["revision"] == 2
