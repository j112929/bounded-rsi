"""Signed evaluator admission and separately approved atomic pointer changes."""
from bounded_rsi.isolated.protocol import sha, verify

from .baseline import BaselineManifest, BaselineStore, compare_baselines


class VerifiedFrontier(BaselineStore):
    def __init__(self, path, evaluator_key, authority_key):
        super().__init__(path)
        if evaluator_key == authority_key:
            raise ValueError("independent evaluator and authority keys required")
        self.evaluator_key = evaluator_key
        self.authority_key = authority_key

    def admit(self, evidence):
        payload = verify(self.evaluator_key, evidence, "verified-evaluation-v1")
        candidate = BaselineManifest.model_validate(payload["candidate"])
        cohort_id = candidate.cohort.identifier
        with self.repository.transaction() as db:
            original, current = self._pair(db, cohort_id)
            expected = [original.baseline_id, current.baseline_id]
            pointer = self._pointer(db, cohort_id)
            if payload.get("baseline_refs") != expected or payload.get("revision") != pointer["revision"]:
                raise PermissionError("evaluation baseline is stale")
            changes = compare_baselines(candidate, original, current)
            lower = payload.get("improvement_lower_bounds", {})
            qualified = (
                all(payload.get(key) is True for key in ("correct", "integrity_passed", "within_budget"))
                and all(delta >= 0 for metrics in changes.values() for delta in metrics.values())
                and any(delta > 0 and type(lower.get(key)) in (int, float) and 0 < lower[key] <= delta
                        for key, delta in changes["Bt"].items())
            )
            identifier = self.repository.put(db, "verified-trial", {
                "evidence": evidence, "qualified": qualified, "cohort_id": cohort_id,
                "baseline_refs": expected, "pointer": pointer,
            })
            self.repository.audit(db, "evaluator", "trial-admitted" if qualified else "trial-rejected", identifier)
            return identifier, qualified

    def pointer(self, cohort_id):
        with self.repository.transaction() as db:
            return self._pointer(db, cohort_id)

    def _pointer(self, db, cohort_id):
        _, current = self._pair(db, cohort_id)
        pointer = self.repository.read(db, "verified-pointer:" + cohort_id, {
            "revision": 0, "baseline_id": current.baseline_id,
        })

        if pointer["baseline_id"] != current.baseline_id:
            raise PermissionError("inconsistent frontier pointer")
        return pointer

    def promote(self, trial_id, approval):
        authorized = verify(self.authority_key, approval, "verified-promotion-v1")
        with self.repository.transaction() as db:
            trial = self.repository.get(db, trial_id, "verified-trial")
            cohort_id = trial["cohort_id"]
            pointer = self._pointer(db, cohort_id)
            original, current = self._pair(db, cohort_id)
            if authorized != {"trial_id": trial_id, "pointer": pointer, "cohort_id": cohort_id}:
                raise PermissionError("approval does not bind the current pointer")
            if (not trial["qualified"] or trial["pointer"] != pointer
                    or trial["baseline_refs"] != [original.baseline_id, current.baseline_id]):
                raise PermissionError("trial is rejected or stale")
            payload = verify(self.evaluator_key, trial["evidence"], "verified-evaluation-v1")
            manifest = BaselineManifest.model_validate(payload["candidate"])
            identifier = self.repository.put(db, "verified-baseline", manifest.model_dump(mode="json"))
            self._publish(db, cohort_id, pointer, identifier, "frontier-promoted")
            return identifier

    def rollback(self, cohort_id, target_id, approval):
        authorized = verify(self.authority_key, approval, "verified-rollback-v1")
        with self.repository.transaction() as db:
            pointer = self._pointer(db, cohort_id)
            if authorized != {"cohort_id": cohort_id, "target_id": target_id, "pointer": pointer}:
                raise PermissionError("rollback approval does not bind the current pointer")
            target = BaselineManifest.model_validate(self.repository.get(db, target_id, "verified-baseline"))
            if target.cohort.identifier != cohort_id or target_id == pointer["baseline_id"]:
                raise PermissionError("rollback target must be a different verified baseline in this cohort")
            self._publish(db, cohort_id, pointer, target_id, "frontier-rolled-back")

    def select(self, cohort_id, metric=None):
        """Rank qualified historical trials for analysis; promotion still checks revision."""
        with self.repository.transaction() as db:
            original, _ = self._pair(db, cohort_id)
            schema = original.cohort.metric_schema
            if metric is not None and metric not in schema:
                raise ValueError("unknown objective")
            rows = []
            for identifier, in db.execute("SELECT id FROM objects WHERE kind='verified-trial'"):
                trial = self.repository.get(db, identifier, "verified-trial")
                if not trial["qualified"] or trial["cohort_id"] != cohort_id:
                    continue
                report = verify(self.evaluator_key, trial["evidence"], "verified-evaluation-v1")
                values = BaselineManifest.model_validate(report["candidate"]).baseline_metrics
                scores = {key: values[key] * (1 if direction == "maximize" else -1)
                          for key, direction in schema.items()}
                rows.append((identifier, scores))
            if metric is not None:
                ranked = sorted(rows, key=lambda row: (-row[1][metric], row[0]))
                return [ranked[0][0]] if ranked else []
            return sorted(identifier for identifier, scores in rows if not any(
                all(other[key] >= scores[key] for key in schema)
                and any(other[key] > scores[key] for key in schema)
                for _, other in rows
            ))

    def _publish(self, db, cohort_id, pointer, identifier, action):
        self.repository.write(db, "verified-current:" + cohort_id, identifier)
        self.repository.write(db, "verified-pointer:" + cohort_id, {
            "baseline_id": identifier, "revision": pointer["revision"] + 1,
        })
        self.repository.audit(db, "authority", action, sha([cohort_id, pointer, identifier]))
