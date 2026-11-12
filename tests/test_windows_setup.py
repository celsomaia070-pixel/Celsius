"""O diagnóstico do instalador não deve instalar nada nem mudar configurações."""

import re
import shutil
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest


@pytest.mark.skipif(sys.platform != "win32", reason="Preparação específica para Windows")
def test_setup_check_only_handles_spaces_and_preserves_project(tmp_path):
    powershell = shutil.which("powershell.exe")
    if not powershell:
        pytest.skip("Windows PowerShell indisponível")
    root = tmp_path / "Outro PC Celsius"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    script = scripts / "setup-windows.ps1"
    shutil.copyfile(Path(__file__).resolve().parents[1] / "scripts/setup-windows.ps1", script)
    env_file = root / ".env"
    env_file.write_text("CONFIGURACAO_EXISTENTE=true\n", encoding="utf-8")
    result = subprocess.run(
        [
            powershell,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(script),
            "-Python",
            sys.executable,
            "-CheckOnly",
        ],
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    assert env_file.read_text(encoding="utf-8") == "CONFIGURACAO_EXISTENTE=true\n"
    assert not (root / ".venv").exists()
    assert not (root / "data").exists()


def test_setup_python_floor_matches_package_metadata():
    project = Path(__file__).resolve().parents[1]
    metadata = tomllib.loads((project / "pyproject.toml").read_text(encoding="utf-8"))
    floor = metadata["project"]["requires-python"]
    assert re.fullmatch(r">=\d+\.\d+", floor)
    expected = tuple(map(int, floor.removeprefix(">=").split(".")))
    script = (project / "scripts/setup-windows.ps1").read_text(encoding="utf-8-sig")
    match = re.search(r"sys\.version_info\s*<\s*\((\d+),\s*(\d+)\)", script)
    assert match is not None, "O instalador deve rejeitar versões anteriores ao mínimo."
    assert tuple(map(int, match.groups())) == expected
    assert f"Python {expected[0]}.{expected[1]} ou superior" in script


@pytest.mark.skipif(sys.platform != "win32", reason="Inicializador específico para Windows")
@pytest.mark.parametrize("name", ["Celsius.bat", "Celsius Web.bat"])
def test_launcher_never_uses_another_checkout_when_venv_is_missing(tmp_path, name):
    root = tmp_path / "Celsius sem ambiente"
    root.mkdir()
    source = Path(__file__).resolve().parents[1] / name
    launcher = root / name
    shutil.copyfile(source, launcher)
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", str(launcher)],
        cwd=tmp_path,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode == 1
    assert b".venv nao encontrado nesta pasta" in result.stdout


@pytest.mark.skipif(sys.platform != "win32", reason="Inicializador específico para Windows")
def test_web_launcher_refuses_occupied_port_without_opening_existing_server(tmp_path):
    root = tmp_path / "Celsius isolado"
    python_path = root / ".venv" / "Scripts" / "python.exe"
    python_path.parent.mkdir(parents=True)
    shutil.copyfile(sys.executable, python_path)
    source = Path(__file__).resolve().parents[1] / "Celsius Web.bat"
    launcher = root / source.name
    shutil.copyfile(source, launcher)
    text = launcher.read_text(encoding="utf-8")
    assert 'set "MODE=loopback"' in text
    assert 'if /i "%~1"=="--lan" set "MODE=lan"' in text
    with socket.socket() as listener:
        try:
            listener.bind(("127.0.0.1", 8790))
        except OSError:
            pytest.skip("Porta 8790 já ocupada por outro processo")
        listener.listen()
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", str(launcher)],
            cwd=tmp_path,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
        )
    assert result.returncode == 1
    assert b"porta 8790 ja esta em uso" in result.stdout
    assert b"Nenhum servidor foi iniciado ou aberto" in result.stdout
