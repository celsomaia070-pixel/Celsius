"""Synthetic release gate checks: prevent reverting to the unsafe native runtime."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from scripts import verify_native_release as gate


def distribution(name: str, version: str = "0.3.35"):
    return SimpleNamespace(metadata={"Name": name}, version=version)


def test_rejects_standard_binding_before_inspection(monkeypatch):
    monkeypatch.setattr(
        gate.metadata, "distribution", lambda _name: distribution("llama_cpp_python")
    )
    with pytest.raises(RuntimeError, match="not approved"):
        gate.verify_release_native()


def test_rejects_diskcache_even_with_provenance(monkeypatch):
    monkeypatch.setattr(
        gate.metadata, "distribution",
        lambda _name: distribution("llama_cpp_python", gate.VERSION),
    )
    monkeypatch.setattr(gate, "verify_distribution", lambda _dist: {"native_binaries_changed": False})
    monkeypatch.setattr(
        gate.metadata,
        "distributions",
        lambda: [distribution("llama_cpp_python"), distribution("diskcache")],
    )
    with pytest.raises(RuntimeError, match="diskcache"):
        gate.verify_release_native()


def test_rejects_modified_native_binaries(monkeypatch):
    monkeypatch.setattr(
        gate.metadata, "distribution",
        lambda _name: distribution("llama_cpp_python", gate.VERSION),
    )
    monkeypatch.setattr(gate, "verify_distribution", lambda _dist: {"native_binaries_changed": True})
    monkeypatch.setattr(gate.metadata, "distributions", lambda: [distribution("llama_cpp_python")])
    with pytest.raises(RuntimeError, match="Native libraries"):
        gate.verify_release_native()


def test_valid_custom_runtime_passes_synthetic_gate(monkeypatch):
    monkeypatch.setattr(
        gate.metadata, "distribution",
        lambda _name: distribution("llama_cpp_python", gate.VERSION),
    )
    monkeypatch.setattr(gate, "verify_distribution", lambda _dist: {"native_binaries_changed": False})
    monkeypatch.setattr(gate.metadata, "distributions", lambda: [distribution("llama_cpp_python")])
    gate.verify_release_native()
