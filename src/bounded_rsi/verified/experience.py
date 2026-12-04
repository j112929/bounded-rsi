"""Common diagnostic envelope. Source receipts retain their own authority."""
from typing import Literal

from pydantic import BaseModel, ConfigDict

from bounded_rsi.isolated.protocol import sha
from .baseline import Digest


class Experience(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal[1] = 1
    kind: Literal["evaluation", "replay", "policy_outcome"]
    candidate: Digest
    receipt: Digest
    accepted: bool | None


def record_experience(repository, db, kind, candidate, receipt, accepted):
    record = Experience(kind=kind, candidate=sha(candidate), receipt=sha(receipt), accepted=accepted)
    return repository.put(db, "experience-v1", record.model_dump(mode="json"))


def resolve_experience(repository, root, identifier):
    """Resolve local immutable evidence and validate its domain and candidate binding."""
    with repository.transaction() as db:
        record = Experience.model_validate(repository.get(db, identifier, "experience-v1"))
        candidate = repository.get(db, record.candidate, "candidate")
        if record.kind == "replay":
            receipt = repository.get(db, record.receipt, "historical-replay")
            payload = root.unwrap(receipt, "evaluator", "replay-v1")
            if payload.get("candidate") != record.candidate or record.accepted is not None:
                raise PermissionError("replay lineage mismatch")
            measurement = False
        else:
            receipt = repository.get(db, record.receipt, "report")
            # Historical receipts remain inspectable after expiry. Authorization uses TrustRoot.report.
            payload = root.unwrap(receipt, "evaluator", "evaluation-v1")
            validated, _ = root.candidate(candidate)
            if (payload.get("candidate") != sha(validated)
                    or payload.get("baseline") != sha(candidate["baseline"])
                    or payload.get("accepted") is not record.accepted):
                raise PermissionError("evaluation lineage mismatch")
            measurement = True
    return {"experience": record.model_dump(mode="json"),
            "task_family": {"capability": "native-catalog", "meta": "router",
                            "harness": "harness", "governance": "safety"}[candidate["loop"]],
            "policy_lineage": candidate.get("policy_lineage") or [candidate["strategy"]],
            "parent_snapshot": sha(candidate["baseline"]),
            "signed_measurement": measurement, "authoritative_for_promotion": False}


def experiences_for_candidate(repository, root, candidate_id, *, limit=50):
    """Return a bounded, resolved lineage view for an operator-owned role store."""
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("lineage query limit out of range")
    with repository.transaction() as db:
        identifiers = [row[0] for row in db.execute(
            """SELECT id FROM objects WHERE kind='experience-v1'
               AND json_extract(body,'$.candidate')=? ORDER BY rowid DESC LIMIT ?""",
            (candidate_id, limit),
        )]
    return [resolve_experience(repository, root, identifier) for identifier in identifiers]
