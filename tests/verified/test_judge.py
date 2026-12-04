import json
import subprocess

import pytest

from bounded_rsi.isolated.protocol import sha
from bounded_rsi.verified.integrity import IntegrityGuard, file_digest
from bounded_rsi.verified.judge import CleanImageJudge
from test_baseline import baseline


@pytest.fixture
def setup_judge(tmp_path):
    dataset = tmp_path / "set.json"
    dataset.write_text("{}")
    origin = baseline()
    image = "judge@sha256:" + origin.cohort.evaluator_hash
    environment = sha({"image": image, "cpus": 1, "memory_mib": 256, "network": "none",
                       "hardware_profile": origin.cohort.hardware_profile})
    cohort = origin.cohort.model_copy(update={
        "environment_digest": environment, "dataset_hash": file_digest(dataset),
    })
    guard = IntegrityGuard({dataset: cohort.dataset_hash}, {"strategy": ("preferences",)})
    return CleanImageJudge(image, dataset, guard), cohort, dataset


def test_judge_rejects_spoofing_and_dataset_change(setup_judge, monkeypatch):
    judge, cohort, dataset = setup_judge
    with pytest.raises(PermissionError):
        judge.evaluate({"metrics": {"quality": 1}}, cohort)

    def run(command, **kwargs):
        assert "--network=none" in command and "--read-only" in command
        assert any(part.endswith("dataset.json,readonly") for part in command)
        result = {"metrics": {"quality": 1, "cost": 2}, "uncertainty": {"quality": [1, 1], "cost": [2, 2]},
                  "correct": True, "environment_digest": cohort.environment_digest}
        return subprocess.CompletedProcess(command, 0, json.dumps(result).encode())

    monkeypatch.setattr(subprocess, "run", run)
    assert judge.evaluate({"strategy": "preferences"}, cohort).correct
    dataset.write_text("[]")
    with pytest.raises(PermissionError):
        judge.evaluate({"strategy": "preferences"}, cohort)


def test_judge_timeout_requests_container_cleanup(setup_judge, monkeypatch):
    judge, cohort, _ = setup_judge
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        if command[1] == "run":
            raise subprocess.TimeoutExpired(command, kwargs["timeout"])
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(subprocess, "run", run)
    with pytest.raises(RuntimeError, match="execution failed"):
        judge.evaluate({"strategy": "preferences"}, cohort)
    assert commands[1] == ["docker", "rm", "-f", commands[0][3]]
