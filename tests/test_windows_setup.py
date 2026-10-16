"""O diagnóstico do instalador não deve instalar nada nem mudar configurações."""

import shutil
import subprocess
import sys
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
