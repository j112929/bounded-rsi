"""Integrity checks for data-only candidates and operator-owned inputs."""
import hashlib
from pathlib import Path

from bounded_rsi.isolated.protocol import sha


def file_digest(path: Path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("protected input must be a regular file")
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class IntegrityGuard:
    def __init__(self, protected: dict[Path, str], allowed_values: dict[str, tuple]):
        self._protected = tuple(protected.items())
        self._allowed = {key: frozenset(sha(value) for value in values)
                         for key, values in allowed_values.items()}

    def check(self, candidate: dict, phase: str):
        violations = []
        for key, value in candidate.items():
            try:
                allowed = sha(value) in self._allowed.get(key, ())
            except (TypeError, ValueError):
                allowed = False
            if not allowed:
                violations.append({"code": "mutation_scope", "field": key})
        for index, (path, expected) in enumerate(self._protected):
            try:
                matches = file_digest(path) == expected
            except (OSError, ValueError):
                matches = False
            if not matches:
                violations.append({"code": "protected_input_changed", "input_index": index})
        return {"phase": phase, "passed": not violations, "violations": violations}
