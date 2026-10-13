"""ML.1.1: model inventory never confuses cache, weights or a license."""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from core.model_catalog import get_model_spec
from scripts.inventory_ml11_models import hash_local_weight, inventory, model_entry

ROOT = Path(__file__).resolve().parents[1]


def _settings(tmp_path, resource: Path):
    return SimpleNamespace(
        resources_dir=tmp_path / "resources",
        bundled_resources_dir=tmp_path / "bundle",
        get_model_path=lambda model_id: resource,
    )


def test_inventory_does_not_expose_private_model_path_or_claim_license(tmp_path):
    folder = tmp_path / "resources"
    folder.mkdir()
    model = folder / "safe.gguf"
    model.write_bytes(b"not-actually-gguf")
    spec = get_model_spec("qwen3-8b-q4km")
    with patch("core.config.get_model_by_id", return_value=SimpleNamespace(id=spec.id)):
        data = inventory(_settings(tmp_path, model), specs=[spec])
    assert data["model_count"] == 1
    entry = data["models"][0]
    assert entry["availability"] == "file_present_not_load_verified"
    assert entry["file_bytes"] == len(b"not-actually-gguf")
    assert entry["license"] is None
    assert entry["license_status"].startswith("unverified")
    assert entry["gpu_offload_verified"] is False
    assert entry["multilingual_supported"] is None
    assert entry["sha256"] is None
    assert str(tmp_path) not in repr(data)


def test_explicit_opt_in_hashes_bounded_local_weight(tmp_path):
    folder = tmp_path / "resources"
    folder.mkdir()
    model = folder / "synthetic.gguf"
    model.write_bytes(b"tiny test weight")
    spec = get_model_spec("qwen3-8b-q4km")
    with patch("core.config.get_model_by_id", return_value=SimpleNamespace(id=spec.id)):
        entry = model_entry(spec, _settings(tmp_path, model), include_hash=True)
    assert entry["sha256"] == hashlib.sha256(b"tiny test weight").hexdigest()
    assert entry["digest_status"] == "sha256_verified"


def test_untrusted_outside_model_directory_is_never_read(tmp_path):
    private = tmp_path / "private.gguf"
    private.write_bytes(b"secret")
    spec = get_model_spec("qwen3-8b-q4km")
    with patch("core.config.get_model_by_id", return_value=SimpleNamespace(id=spec.id)):
        entry = model_entry(spec, _settings(tmp_path, private), include_hash=True)
    assert entry["availability"] == "untrusted_model_path"
    assert entry["sha256"] is None


def test_unmapped_model_id_does_not_use_model_gguf_fallback(tmp_path):
    folder = tmp_path / "resources"
    folder.mkdir()
    model = folder / "model.gguf"
    model.write_bytes(b"other model")
    spec = get_model_spec("qwen3-8b-q4km")
    with patch("core.config.get_model_by_id", return_value=None):
        entry = model_entry(spec, _settings(tmp_path, model))
    assert entry["availability"] == "unmapped_gguf_id"
    assert entry["file_bytes"] is None


def test_embedding_cache_metadata_is_not_reported_as_loaded_weights(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    spec = get_model_spec("qwen3-embedding-0.6b")
    with patch("huggingface_hub.try_to_load_from_cache", return_value=str(config)) as lookup:
        entry = model_entry(spec, _settings(tmp_path, config))
    lookup.assert_called_once_with("Qwen/Qwen3-Embedding-0.6B", "config.json")
    assert entry["availability"] == "cache_metadata_only"
    assert entry["gpu_offload_verified"] is False
    assert entry["sha256"] is None


def test_absent_embedding_cache_never_downloads(tmp_path):
    spec = get_model_spec("qwen3-embedding-0.6b")
    with patch("huggingface_hub.try_to_load_from_cache", return_value=None):
        entry = model_entry(spec, _settings(tmp_path, tmp_path / "missing"))
    assert entry["availability"] == "not_cached"


@pytest.mark.parametrize("bad_name", ["model.txt", "model.sqlite", "credentials.json"])
def test_hash_rejects_non_gguf_paths(tmp_path, bad_name):
    path = tmp_path / bad_name
    path.write_bytes(b"not weights")
    with pytest.raises(ValueError):
        hash_local_weight(path)


def test_hash_rejects_large_files_without_open(tmp_path):
    path = tmp_path / "tiny.gguf"
    path.write_bytes(b"larger than limit")
    with pytest.raises(ValueError):
        hash_local_weight(path, limit=1)


def test_cli_defaults_to_zero_access():
    script = ROOT / "scripts/inventory_ml11_models.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0
    assert "No models inspected" in result.stdout


def test_cli_rejects_output_outside_project_tmp(tmp_path):
    script = ROOT / "scripts/inventory_ml11_models.py"
    result = subprocess.run(
        [sys.executable, str(script), "--scan-local", "--output", str(tmp_path / "bad.json")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert not (tmp_path / "bad.json").exists()
