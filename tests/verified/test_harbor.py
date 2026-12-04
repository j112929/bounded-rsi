import pytest

from bounded_rsi.verified.harbor import verify_task_assets
from bounded_rsi.verified.integrity import file_digest


def test_pinned_harbor_inventory_rejects_changed_and_extra_assets(tmp_path):
    files = {
        "task.toml": '''schema_version = "1.4"
[task]
name = "cpu"
version = "1"
[environment]
cpus = 1
memory_mb = 256
storage_mb = 128
[verifier]
timeout_sec = 15
environment_mode = "shared"
network_mode = "no-network"
''',
        "instruction.md": "Fixed CPU fixture",
        "tests/test.sh": "# trusted fixture",
        "environment/Dockerfile": "# pinned fixture",
        "tests/dataset.json": "{}",
    }
    for name, content in files.items():
        file = tmp_path / name
        file.parent.mkdir(exist_ok=True)
        file.write_text(content)
    pins = {name: file_digest(tmp_path/name) for name in files}
    assert verify_task_assets(tmp_path, pins).gpus == 0
    extra = tmp_path / "tests" / "unpinned"
    extra.touch()
    with pytest.raises(PermissionError):
        verify_task_assets(tmp_path, pins)
    extra.unlink()
    (tmp_path/"tests"/"dataset.json").write_text("[]")
    with pytest.raises(PermissionError):
        verify_task_assets(tmp_path, pins)
