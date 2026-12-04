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
