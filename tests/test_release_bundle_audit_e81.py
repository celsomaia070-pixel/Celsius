"""E8.1 no-build distribution audit: rejects private files, never copies data."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tools.release_bundle_audit_e81 import audit_directory, safety_violations

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "relative",
    [
        "data/customers.json",
        "_internal/logs/app.log",
        "backups/private.json",
        "memorias.json",
        "_internal/credentials.json",
        "_internal/store.sqlite3",
        "_internal/private_key.pem",
        "_internal/.env.production",
        "_internal/secrets.p12",
        "_internal/nested/../../db.sqlite",
        "resources/model.gguf",
        ".tmp/archive.bin",
    ],
)
def test_thin_release_rejects_private_assets(relative):
    assert safety_violations(Path(relative), thin=True)


@pytest.mark.parametrize(
    "relative",
    [
        "Celsius.exe",
        "_internal/llama_cpp/lib/llama.dll",
        "_internal/av-18.1.0.dist-info/licenses/__pycache__/AUTHORS.cpython-314.pyc",
        "_internal/faster_whisper/assets/__pycache__/__init__.cpython-314.pyc",
        "_internal/certifi/cacert.pem",
        "_internal/pyproject.toml",
        "_internal/core/web_api/static/main.js",
        "logo/logo.ico",
    ],
)
def test_bundled_dependencies_are_not_classified_as_user_secrets(relative):
    assert safety_violations(Path(relative), thin=True) == []


def test_offline_model_is_permitted_but_not_private_database():
    assert safety_violations(Path("resources/model.gguf"), thin=False) == []
    assert safety_violations(Path("_internal/data/customers.sqlite3"), thin=False)


def test_missing_distribution_is_blocked(tmp_path):
    result = audit_directory(tmp_path / "not-built")
    assert not result["ok"]
    assert result["status"] == "not_built"


def test_fixture_bundle_accepts_ordinary_dependencies(tmp_path):
    root = tmp_path / "bundle"
    (root / "_internal/pylib/__pycache__").mkdir(parents=True)
    (root / "Celsius.exe").write_bytes(b"fixture")
    (root / "_internal/pylib/__pycache__/__init__.pyc").write_bytes(b"fixture")
    result = audit_directory(root)
    assert result["ok"]
    assert result["file_count"] == 2
    assert result["violations"] == []


def test_fixture_bundle_fails_closed_if_database_or_key_present(tmp_path):
    root = tmp_path / "bundle"
    (root / "_internal").mkdir(parents=True)
    (root / "Celsius.exe").write_bytes(b"fixture")
    (root / "_internal/rag_vectors.sqlite3").write_bytes(b"fixture")
    (root / "_internal/.env.local").write_bytes(b"fixture")
    result = audit_directory(root)
    assert not result["ok"]
    assert len(result["violations"]) == 2
    assert all(not Path(item["path"]).is_absolute() for item in result["violations"])


def test_fixture_bundle_checks_model_policy(tmp_path):
    root = tmp_path / "bundle"
    root.mkdir()
    (root / "Celsius.exe").write_bytes(b"fixture")
    (root / "model.gguf").write_bytes(b"fixture")
    assert not audit_directory(root, flavor="thin")["ok"]
    assert audit_directory(root, flavor="offline")["ok"]


@pytest.mark.parametrize("flavor", ["", "bad", "production"])
def test_unknown_flavors_fail_closed(tmp_path, flavor):
    with pytest.raises(ValueError):
        audit_directory(tmp_path, flavor=flavor)


def test_script_defaults_to_no_scan():
    result = subprocess.run(
        [sys.executable, str(ROOT / "tools/release_bundle_audit_e81.py")],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0
    assert "No files scanned" in result.stdout


def test_script_rejects_output_outside_project_tmp():
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/release_bundle_audit_e81.py"),
            "--scan-existing",
            "--output",
            "C:\\outside.json",
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode != 0
