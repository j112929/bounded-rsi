"""Inspect an operator-pinned Harbor task as data before considering admission."""
import hashlib
from pathlib import Path
import tomllib

from pydantic import BaseModel, ConfigDict, PositiveInt

from .baseline import Digest, Name
from .integrity import file_digest


class HarborTaskSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    name: Name
    version: Name
    manifest_digest: Digest
    cpus: PositiveInt
    memory_mb: PositiveInt
    storage_mb: PositiveInt
    gpus: int
    verifier_timeout_seconds: PositiveInt
    verifier_environment: Name
    verifier_network: Name
    verifier_script_digest: Digest


def inspect_task(directory: Path, *, manifest_digest: str, verifier_digest: str):
    manifest = directory / "task.toml"
    if manifest.is_symlink():
        raise ValueError("manifest must be a regular task file")
    with manifest.open("rb") as stream:
        content = stream.read(65537)
    if len(content) > 65536 or hashlib.sha256(content).hexdigest() != manifest_digest:
        raise PermissionError("Harbor manifest size or pin mismatch")
    raw = tomllib.loads(content.decode())
    if raw.get("schema_version") != "1.4":
        raise ValueError("unsupported Harbor task schema")
    script = directory / "tests" / "test.sh"
    if script.parent.is_symlink() or file_digest(script) != verifier_digest:
        raise PermissionError("Harbor verifier pin mismatch")
    task, env, verifier = (raw[key] for key in ("task", "environment", "verifier"))
    spec = HarborTaskSpec(
        name=task["name"], version=task["version"], manifest_digest=manifest_digest,
        cpus=env["cpus"], memory_mb=env["memory_mb"], storage_mb=env["storage_mb"],
        gpus=env.get("gpus", 0), verifier_timeout_seconds=verifier["timeout_sec"],
        verifier_environment=verifier["environment_mode"], verifier_network=verifier["network_mode"],
        verifier_script_digest=verifier_digest,
    )
    if spec.gpus < 0:
        raise ValueError("invalid GPU count")
    return spec


def verify_task_assets(directory: Path, asset_digests: dict[str, str]):
    """Verify a complete externally pinned package inventory before execution admission."""
    if directory.is_symlink():
        raise PermissionError("task root must not be a symlink")
    expected = set(asset_digests)
    required = {"task.toml", "instruction.md", "environment/Dockerfile", "tests/test.sh"}
    if not required <= expected:
        raise PermissionError("missing required Harbor asset pins")
    actual = set()
    for item in directory.rglob("*"):
        if item.is_symlink():
            raise PermissionError("task assets must not contain symlinks")
        if item.is_dir():
            continue
        name = item.relative_to(directory).as_posix()
        if name not in expected or file_digest(item) != asset_digests[name]:
            raise PermissionError("Harbor asset pin mismatch")
        actual.add(name)
    if actual != expected:
        raise PermissionError("task asset inventory mismatch")
    return inspect_task(directory, manifest_digest=asset_digests["task.toml"],
                        verifier_digest=asset_digests["tests/test.sh"])
