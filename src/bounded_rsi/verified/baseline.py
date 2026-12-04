"""Content-addressed baseline manifests owned by the evaluation trust domain."""

import math
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from bounded_rsi.isolated.protocol import sha
from bounded_rsi.isolated.repository import Repository

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Name = Annotated[str, Field(min_length=1, max_length=160)]


class Cohort(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    task_id: Name
    task_version: Name
    cohort_version: Name
    dataset_hash: Digest
    evaluator_hash: Digest
    environment_digest: Digest
    hardware_profile: dict[str, str]
    metric_schema: dict[str, Literal["maximize", "minimize"]]

    @model_validator(mode="after")
    def require_contract(self):
        if not self.hardware_profile or not self.metric_schema:
            raise ValueError("hardware profile and metric schema are required")
        return self

    @property
    def identifier(self):
        return sha(self.model_dump(mode="json"))


class BaselineManifest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1] = 1
    cohort: Cohort
    source_commit: str = Field(pattern=r"^(?:[0-9a-f]{40}|[0-9a-f]{64})$")
    artifact_hash: Digest
    policy_version: Name
    baseline_metrics: dict[str, float]
    created_at: AwareDatetime

    @model_validator(mode="after")
    def validate_metrics(self):
        if set(self.baseline_metrics) != set(self.cohort.metric_schema):
            raise ValueError("metrics must match cohort schema")
        if not all(math.isfinite(value) for value in self.baseline_metrics.values()):
            raise ValueError("metrics must be finite")
        return self

    @property
    def baseline_id(self):
        return sha(self.model_dump(mode="json"))

    @property
    def task_id(self):
        return self.cohort.task_id


class BaselineStore:
    """Immutable original per explicit cohort version, with a separate current pointer."""
    def __init__(self, path):
        self.repository = Repository(path)
        with self.repository.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS verified_origins (
                task_id TEXT NOT NULL, task_version TEXT NOT NULL,
                cohort_version TEXT NOT NULL, cohort_id TEXT NOT NULL UNIQUE,
                baseline_id TEXT NOT NULL,
                PRIMARY KEY(task_id, task_version, cohort_version)
            )""")
            for operation in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS origins_no_{operation}
                    BEFORE {operation} ON verified_origins
                    BEGIN SELECT RAISE(ABORT, 'immutable origin'); END""")

    def register_original(self, manifest: BaselineManifest):
        manifest = BaselineManifest.model_validate(manifest.model_dump())
        cohort = manifest.cohort
        with self.repository.transaction() as db:
            row = db.execute(
                """SELECT cohort_id, baseline_id FROM verified_origins
                   WHERE task_id=? AND task_version=? AND cohort_version=?""",
                (cohort.task_id, cohort.task_version, cohort.cohort_version),
            ).fetchone()
            if row:
                if row != (cohort.identifier, manifest.baseline_id):
                    raise PermissionError("origin already pinned; explicitly version a new cohort")
                self.repository.get(db, row[1], "verified-baseline")
                return row[1]
            identifier = self.repository.put(db, "verified-baseline", manifest.model_dump(mode="json"))
            db.execute("INSERT INTO verified_origins VALUES (?, ?, ?, ?, ?)", (
                cohort.task_id, cohort.task_version, cohort.cohort_version, cohort.identifier, identifier,
            ))
            self.repository.audit(db, "evaluator", "baseline-origin-registered", identifier)
            return identifier

    def _pair(self, db, cohort_id):
        row = db.execute(
            "SELECT baseline_id FROM verified_origins WHERE cohort_id=?", (cohort_id,),
        ).fetchone()
        if row is None:
            raise ValueError("unknown evaluation cohort")
        original = row[0]
        current = self.repository.read(db, "verified-current:" + cohort_id, original)
        manifests = tuple(BaselineManifest.model_validate(
            self.repository.get(db, identifier, "verified-baseline")
        ) for identifier in (original, current))
        if any(manifest.cohort.identifier != cohort_id for manifest in manifests):
            raise PermissionError("baseline cohort mismatch")
        return manifests

    def pair(self, cohort_id):
        with self.repository.transaction() as db:
            return self._pair(db, cohort_id)


def compare_baselines(candidate: BaselineManifest, original: BaselineManifest, current: BaselineManifest):
    """Positive deltas mean improvement in the cohort's declared direction."""
    records = [BaselineManifest.model_validate(item.model_dump()) for item in (candidate, original, current)]
    candidate, original, current = records
    if any(parent.cohort != candidate.cohort for parent in (original, current)):
        raise PermissionError("incomparable evaluation cohorts")
    return {
        label: {
            name: (candidate.baseline_metrics[name] - parent.baseline_metrics[name])
            * (1 if direction == "maximize" else -1)
            for name, direction in candidate.cohort.metric_schema.items()
        }
        for label, parent in (("B0", original), ("Bt", current))
    }
