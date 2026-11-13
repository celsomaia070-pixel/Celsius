"""Commercial Vulkan release gate must fail closed when runtime is incomplete."""

from __future__ import annotations

import importlib.metadata
import sys
import types

import pytest

from scripts.check_commercial_gpu_binding import check_gpu_binding


@pytest.fixture
def native_lock(tmp_path):
    file = tmp_path / "pylock.toml"
    file.write_text(
        'lock-version = "1.0"\n[[packages]]\nname = "llama-cpp-python"\nversion = "0.3.36"\n',
        encoding="utf-8",
    )
    return file


def test_absent_gpu_binding_is_rejected(monkeypatch, native_lock):
    def absent(_name):
        raise importlib.metadata.PackageNotFoundError("llama-cpp-python")

    monkeypatch.setattr(importlib.metadata, "version", absent)
    result = check_gpu_binding(lock=native_lock)
    assert result["status"] == "blocked"
    assert result["reason"] == "llama_cpp_not_installed"


def test_different_gpu_binding_version_is_rejected(monkeypatch, native_lock):
    monkeypatch.setattr(importlib.metadata, "version", lambda _n: "0.3.35")
    result = check_gpu_binding(lock=native_lock)
    assert result["status"] == "blocked"
    assert result["reason"] == "binding_version_mismatch"


@pytest.mark.parametrize("capable", [False, True])
def test_gpu_api_probe_never_claims_real_model_release(monkeypatch, native_lock, capable):
    monkeypatch.setattr(importlib.metadata, "version", lambda _n: "0.3.36")
    module = types.ModuleType("llama_cpp")
    module.llama_cpp = types.SimpleNamespace(llama_supports_gpu_offload=lambda: capable)
    monkeypatch.setitem(sys.modules, "llama_cpp", module)
    result = check_gpu_binding(lock=native_lock)
    assert result["status"] == ("candidate_gpu_capable" if capable else "blocked")
    assert result["real_model_inference_approved"] is False
    assert result["production_release_approved"] is False
