"""Security audit inventory preserves the third-party vulnerability gate."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

from tools.audit_ci_dependencies import pinned_inventory, public_audit_version


@dataclass
class FakeDist:
    label: str
    version: str

    @property
    def metadata(self):
        return {"Name": self.label}


def test_cpu_torch_is_audited_as_public_upstream_version():
    assert public_audit_version("torch", "2.14.1+cpu") == "2.14.1"
    assert public_audit_version("torch", "2.14.1") == "2.14.1"


def test_third_party_packages_are_all_included_even_with_cpu_torch():
    lines, report = pinned_inventory(
        [
            FakeDist("celsius", "1.0.0"),
            FakeDist("torch", "2.14.1+cpu"),
            FakeDist("NumPy", "2.4.0"),
            FakeDist("pip-audit", "2.10.0"),
        ],
        project_name="celsius",
    )
    assert lines == ["numpy==2.4.0", "pip-audit==2.10.0", "torch==2.14.1"]
    assert report["torch_cpu_tag_normalized"]
    assert report["third_party_distributions"] == 3
    assert report["local_project_distributions_excluded"] == 1
    assert report["audited_torch_public_version"] == "2.14.1"


@pytest.mark.parametrize(
    ("name", "version"),
    [
        ("torch", "2.14.1+custom"),
        ("numpy", "2.4.0+vendor"),
        ("torch", "invalid!"),
    ],
)
def test_unknown_local_builds_or_versions_fail_closed(name, version):
    with pytest.raises(ValueError):
        public_audit_version(name, version)


def test_different_versions_of_same_distribution_are_rejected():
    with pytest.raises(ValueError, match="Conflicting"):
        pinned_inventory(
            [FakeDist("torch", "2.14.1+cpu"), FakeDist("TORCH", "2.13.0")],
            project_name="celsius",
        )


def test_empty_or_missing_torch_audit_is_rejected():
    with pytest.raises(ValueError):
        pinned_inventory([FakeDist("celsius", "1.0.0")], project_name="celsius")
    with pytest.raises(ValueError, match="PyTorch"):
        pinned_inventory([FakeDist("numpy", "2.4.0")], project_name="celsius")


def test_cli_saves_pinned_versions_under_allowed_tmp_without_network(tmp_path):
    script = Path(__file__).resolve().parents[1] / "tools/audit_ci_dependencies.py"
    output = tmp_path / "pinned.txt"
    env = dict(os.environ, RUNNER_TEMP=str(tmp_path))
    command = [sys.executable, str(script), "--output", str(output)]
    result = subprocess.run(
        command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20
    )
    assert result.returncode == 0, result.stderr
    rows = output.read_text(encoding="utf-8").splitlines()
    assert any(line.startswith("torch==") for line in rows)
    assert not any(line.startswith("celsius==") for line in rows)
    assert all("==" in line for line in rows)

    repeated = subprocess.run(
        command, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=20
    )
    assert repeated.returncode != 0
    assert rows == output.read_text(encoding="utf-8").splitlines()


def test_cli_cannot_write_to_arbitrary_path(tmp_path):
    script = Path(__file__).resolve().parents[1] / "tools/audit_ci_dependencies.py"
    output = tmp_path / "outside.txt"
    safe = tmp_path / "safe"
    safe.mkdir()
    env = dict(os.environ, RUNNER_TEMP=str(safe))
    result = subprocess.run(
        [sys.executable, str(script), "--output", str(output)],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert not output.exists()
