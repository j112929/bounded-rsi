import json
import subprocess

import pytest

from bounded_rsi.isolated.protocol import sha
from bounded_rsi.verified.integrity import IntegrityGuard, file_digest
import bounded_rsi.verified.judge as judge_module
from bounded_rsi.verified.judge import CleanImageJudge, collect_output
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

    def run(command, request, timeout):
        assert "--network=none" in command and "--read-only" in command
        assert any(part.endswith("dataset.json,readonly") for part in command)
        result = {"metrics": {"quality": 1, "cost": 2}, "uncertainty": {"quality": [1, 1], "cost": [2, 2]},
                  "correct": True, "environment_digest": cohort.environment_digest}
        return json.dumps(result).encode()

    monkeypatch.setattr(judge_module, "collect_output", run)
    assert judge.evaluate({"strategy": "preferences"}, cohort).correct
    dataset.write_text("[]")
    with pytest.raises(PermissionError):
        judge.evaluate({"strategy": "preferences"}, cohort)


def test_judge_timeout_requests_container_cleanup(setup_judge, monkeypatch):
    judge, cohort, _ = setup_judge
    commands = []

    def timeout(command, request, seconds):
        commands.append(command)
        raise subprocess.TimeoutExpired(command, seconds)

    def cleanup(command, **kwargs):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(judge_module, "collect_output", timeout)
    monkeypatch.setattr(subprocess, "run", cleanup)
    with pytest.raises(RuntimeError, match="execution failed"):
        judge.evaluate({"strategy": "preferences"}, cohort)
    assert commands[1] == ["docker", "rm", "-f", commands[0][3]]


def test_capture_is_bounded():
    import sys
    with pytest.raises(ValueError, match="output exceeds"):
        collect_output([sys.executable, "-c", "print('x' * 1000000)"], b"", 5, limit=128)
    with pytest.raises(subprocess.TimeoutExpired):
        collect_output([sys.executable, "-c", "import time; time.sleep(20)"], b"", 0.1)


def test_fixed_cpu_fixture_with_local_image():
    import os
    from pathlib import Path
    import sys

    image = os.environ.get("RSI_TEST_CPU_JUDGE_IMAGE")
    if not image:
        pytest.skip("requires the optional operator-built CPU judge image")
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "benchmarks/verified-cpu/run.py", "--image", image,
         "--source-commit", "a"*40, "--simulate-external-authority"],
        cwd=root, check=True, capture_output=True, timeout=90,
    )
    assert json.loads(result.stdout) == {
        "baseline_quality": 0.5, "candidate_quality": 1.0,
        "rollback_restored_original": True,
    }
