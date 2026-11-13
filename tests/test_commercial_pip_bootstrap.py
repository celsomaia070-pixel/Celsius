"""Ensure installer bootstrap is pinned separately and fails closed."""

import json

import pytest

from scripts.prepare_commercial_wheel_manifest import (
    PIP_BOOTSTRAP_SHA256,
    PIP_BOOTSTRAP_URL,
    PIP_BOOTSTRAP_VERSION,
    PIP_BOOTSTRAP_WHEEL,
    ROOT,
    prepare_pip_bootstrap,
)


def test_bootstrap_source_and_hash_are_explicit():
    ledger = json.loads((ROOT / "tools/windows_pip_bootstrap.json").read_text("utf-8"))
    assert ledger["name"] == "pip"
    assert ledger["version"] == PIP_BOOTSTRAP_VERSION
    assert ledger["wheel"] == PIP_BOOTSTRAP_WHEEL
    assert ledger["sha256"] == PIP_BOOTSTRAP_SHA256
    assert ledger["source_url"] == PIP_BOOTSTRAP_URL


def test_bootstrap_rejects_tampered_ledger(tmp_path):
    (tmp_path / "tools").mkdir()
    ledger = json.loads((ROOT / "tools/windows_pip_bootstrap.json").read_text("utf-8"))
    ledger["sha256"] = "0" * 64
    (tmp_path / "tools/windows_pip_bootstrap.json").write_text(json.dumps(ledger), encoding="utf-8")
    with pytest.raises(ValueError, match="Metadados do bootstrap"):
        prepare_pip_bootstrap(tmp_path, tmp_path)


def test_bootstrap_rejects_missing_wheel(tmp_path):
    (tmp_path / "tools").mkdir()
    ledger = (ROOT / "tools/windows_pip_bootstrap.json").read_text("utf-8")
    (tmp_path / "tools/windows_pip_bootstrap.json").write_text(ledger, encoding="utf-8")
    (tmp_path / "wheelhouse").mkdir()
    with pytest.raises(ValueError, match="Wheel ausente"):
        prepare_pip_bootstrap(tmp_path, tmp_path)
