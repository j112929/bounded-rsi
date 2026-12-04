"""Run a trusted verifier image against inert declarative input."""
import json
import os
import selectors
import time
from tempfile import TemporaryFile
from pathlib import Path
import re
import subprocess
from typing import Protocol
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, FiniteFloat

from bounded_rsi.isolated.protocol import canonical, sha
from .baseline import Cohort, Digest
from .integrity import IntegrityGuard, file_digest


def collect_output(command, request, timeout, limit=65536):
    """Drain stdout with one shared deadline and at most limit + 1 captured bytes."""
    deadline = time.monotonic() + timeout
    with TemporaryFile() as stdin:
        stdin.write(request)
        stdin.seek(0)
        with subprocess.Popen(command, stdin=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL) as child:
            try:
                data = bytearray()
                with selectors.DefaultSelector() as selector:
                    selector.register(child.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            raise subprocess.TimeoutExpired(command, timeout)
                        block = os.read(child.stdout.fileno(), min(8192, limit+1-len(data)))
                        if not block:
                            break
                        data.extend(block)
                        if len(data) > limit:
                            raise ValueError("judge output exceeds protocol limit")
                code = child.wait(timeout=max(0, deadline-time.monotonic()))
                if code:
                    raise subprocess.CalledProcessError(code, command)
                return bytes(data)
            finally:
                if child.poll() is None:
                    child.kill()


class JudgeResult(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    metrics: dict[str, FiniteFloat]
    uncertainty: dict[str, tuple[FiniteFloat, FiniteFloat]]
    correct: bool
    environment_digest: Digest


class Judge(Protocol):
    def evaluate(self, candidate: dict, cohort: Cohort) -> JudgeResult: ...


class CleanImageJudge:
    """Operator-owned Docker client and digest-pinned image; no candidate code runs here."""

    def __init__(self, image: str, dataset: Path, guard: IntegrityGuard, timeout: int = 30):
        if not re.fullmatch(r"(?:[a-z0-9][a-z0-9./:_-]*@)?sha256:[0-9a-f]{64}", image):
            raise ValueError("judge image requires an immutable OCI digest")
        if not 1 <= timeout <= 300:
            raise ValueError("judge timeout out of range")
        self.image, self.dataset, self.guard, self.timeout = image, dataset.absolute(), guard, timeout
        if "," in str(self.dataset):
            raise ValueError("dataset mount path contains delimiter")

    def evaluate(self, candidate, cohort):
        request = canonical(candidate)
        if len(request) > 16384:
            raise ValueError("candidate exceeds payload limit")
        candidate = json.loads(request)
        pre = self.guard.check(candidate, "pre")
        if (not pre["passed"] or file_digest(self.dataset) != cohort.dataset_hash
                or self.image.rsplit(":", 1)[-1] != cohort.evaluator_hash):
            raise PermissionError("judge inputs failed integrity checks")
        name = "bounded-judge-" + uuid4().hex
        command = [
            "docker", "run", "--name", name, "--rm", "--pull=never", "-i",
            "--network=none", "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
            "--user=65534:65534", "--cpus=1", "--memory=256m", "--memory-swap=256m",
            "--pids-limit=32", "--log-driver=none", "--tmpfs=/tmp:rw,noexec,nosuid,size=16m",
            "--mount", f"type=bind,src={self.dataset},dst=/judge/dataset.json,readonly", self.image,
        ]
        try:
            output = collect_output(command, request, self.timeout)
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            subprocess.run(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10, check=False)
            raise RuntimeError("clean judge execution failed") from exc
        if (not self.guard.check(candidate, "post")["passed"]
                or file_digest(self.dataset) != cohort.dataset_hash):
            raise PermissionError("judge inputs changed during execution")
        result = JudgeResult.model_validate_json(output)
        expected_environment = sha({"image": self.image, "cpus": 1, "memory_mib": 256,
                                    "network": "none", "hardware_profile": cohort.hardware_profile})
        if result.environment_digest != cohort.environment_digest or result.environment_digest != expected_environment:
            raise PermissionError("judge environment mismatch")
        if set(result.metrics) != set(cohort.metric_schema) or set(result.uncertainty) != set(result.metrics):
            raise ValueError("judge returned incomplete metrics")
        if any(not bounds[0] <= result.metrics[key] <= bounds[1]
               for key, bounds in result.uncertainty.items()):
            raise ValueError("judge returned invalid uncertainty")
        return result
