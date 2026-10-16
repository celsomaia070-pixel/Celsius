"""Testa a aceleração WSOLA no runtime de voz do Supertonic, sem carregar modelo."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest


def test_wsola_stays_available_for_supertonic():
    root = Path(__file__).resolve().parents[1]
    runtime = root / "voices" / "supertonic" / "runtime" / "Scripts" / "python.exe"
    if not runtime.is_file():
        pytest.skip("Runtime Supertonic não está instalado nesta máquina.")
    code = """
import importlib.util
import numpy as np
from pathlib import Path
root=Path.cwd()
spec=importlib.util.spec_from_file_location('runtime',root/'tools'/'extra_voice_runtime.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
fs=44100
samples=(0.1*np.sin(2*np.pi*240*np.arange(fs*2,dtype=np.float32)/fs)).astype('float32')
for speed in (1.0,1.2,1.4):
    output=module.natural_wsola_speed(samples,speed)
    assert len(output)>0 and np.isfinite(output).all()
    assert abs(len(output)/fs - 2/speed)<0.1
print('WSOLA_TEST_OK')
"""
    result = subprocess.run(
        [str(runtime), "-c", code],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=12,
        check=False,
    )
    assert result.returncode == 0, result.stdout + "\n" + result.stderr
    assert "WSOLA_TEST_OK" in result.stdout
