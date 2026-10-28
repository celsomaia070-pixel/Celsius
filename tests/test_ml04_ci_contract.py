"""ML.0.4: verify platform coverage, CPU-only provisioning and honest test scope."""

from __future__ import annotations

from pathlib import Path

import pytest

from tools.check_ml04_ci import inspect_workflow

ROOT = Path(__file__).resolve().parents[1]


def _source(tmp_path, source):
    path = tmp_path / "ci.yml"
    path.write_text(source, encoding="utf-8")
    return path


def test_current_workflow_contract():
    result = inspect_workflow(
        ROOT / ".github/workflows/ci.yml",
        development_branch="agent/consolida-web-seguranca",
    )
    assert result["ok"], result["errors"]
    assert result["runner_combinations"] == 6
    assert result["hosted_ci"] == "not_checked"
    assert result["real_model_evaluation"].startswith("separate_offline")


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        (
            'python-version: ["3.11", "3.12", "3.14"]',
            'python-version: ["3.10", "3.12", "3.14"]',
            "python_matrix_changed",
        ),
        (
            "agent/consolida-web-seguranca",
            "not-this-branch",
            "development_branch_not_tested_on_push",
        ),
        ('PIP_NO_CACHE_DIR: "1"', 'PIP_NO_CACHE_DIR: "0"', "runner_pip_cache_not_disabled"),
        (
            "python -m pip install --only-binary=:all: torch --index-url https://download.pytorch.org/whl/cpu",
            "python -m pip install torch",
            "test:torch_cpu_wheel_not_pinned_to_cpu_index",
        ),
        (
            '-m "not real_model"',
            '-m "not slow and not real_model"',
            "real_model_not_isolated_or_tests_skipped_too_broadly",
        ),
        ("--fail-under=50", "--skip-empty", "coverage_gate_disabled"),
        ("--run-native-smoke", "--not-running-native-smoke", "native_smoke_not_executed"),
        (
            "tools/audit_ci_dependencies.py",
            "tools/not_a_real_audit.py",
            "third_party_audit_inventory_missing",
        ),
        ("--no-deps --disable-pip", "--no-deps", "strict_third_party_vulnerability_gate_missing"),
        ("setuptools>=83.0.0", "setuptools>=78.0.0", "patched_setuptools_security_gate_missing"),
    ],
)
def test_unsafe_ci_edits_are_detected(tmp_path, old, new, expected):
    original = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert old in original
    mutated = _source(tmp_path, original.replace(old, new, 1))
    result = inspect_workflow(mutated, development_branch="agent/consolida-web-seguranca")
    assert not result["ok"]
    assert expected in result["errors"]


def test_rejects_unusable_workflow(tmp_path):
    path = _source(tmp_path, "jobs: []\n")
    assert not inspect_workflow(path, development_branch="dev")["ok"]


def test_no_runtime_or_model_downloads(tmp_path):
    result = inspect_workflow(
        ROOT / ".github/workflows/ci.yml", development_branch="agent/consolida-web-seguranca"
    )
    assert "hosted_ci" in result
    assert not list(tmp_path.iterdir())
