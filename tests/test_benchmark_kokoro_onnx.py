"""Segurança do ensaio; a inferência real é opt-in e registrada separadamente."""

import socket
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import benchmark_kokoro_onnx as bench


@pytest.fixture
def local_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "ROOT", tmp_path)
    assets = tmp_path / "voices/kokoro"
    assets.mkdir(parents=True)
    model, voices = assets / "model.onnx", assets / "voices.bin"
    model.write_bytes(b"synthetic")
    voices.write_bytes(b"synthetic")
    return model, voices, assets / "output"


def test_rejects_output_outside_voice_area(local_assets, tmp_path):
    model, voices, _ = local_assets
    with pytest.raises(PermissionError):
        bench.validate_inputs(model, voices, tmp_path / "documents", 2, 2)
    assert not (tmp_path / "documents").exists()


def test_preserves_previous_measurements(local_assets):
    model, voices, output = local_assets
    output.mkdir()
    previous = output / "medicoes.json"
    previous.write_text("registro anterior", encoding="utf-8")
    with pytest.raises(FileExistsError):
        bench.validate_inputs(model, voices, output, 2, 2)
    assert previous.read_text(encoding="utf-8") == "registro anterior"


@pytest.mark.parametrize("threads,repeats", [(16, 2), (2, 100)])
def test_limits_test_resource_usage(local_assets, threads, repeats):
    with pytest.raises(ValueError):
        bench.validate_inputs(*local_assets, threads, repeats)


def test_dns_guard_is_restored_without_actual_network():
    previous = socket.getaddrinfo
    with bench.offline_guard(), pytest.raises(RuntimeError, match="Rede bloqueada"):
        socket.getaddrinfo("invalid.example", 443)
    assert socket.getaddrinfo is previous


def test_command_requires_explicit_opt_in(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            str(Path(bench.__file__)),
            "--model",
            "missing.onnx",
            "--voices",
            "missing.bin",
            "--output",
            str(tmp_path / "output"),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 2
    assert "--run" in result.stderr
    assert not (tmp_path / "output").exists()
