"""Instalação explícita do runtime de voz, sem modificar o .venv principal.

Use --install --python CAMINHO_PYTHON_312. Os modelos devem ser baixados
separadamente de sua fonte oficial; nenhuma síntese faz download automático.
"""

from __future__ import annotations

import argparse
import importlib.util
import os
import shutil
import subprocess
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]


def managed_path(path: Path, data_root: Path) -> Path:
    # A ferramenta de instalação não deve inicializar o Celsius nem ler suas preferências.
    spec = importlib.util.spec_from_file_location(
        "kokoro_file_security", ROOT / "core/file_security.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.validate_managed_path(path, data_root=data_root)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true")
    parser.add_argument("--python", type=Path)
    args = parser.parse_args()
    target = ROOT / "voices/kokoro/runtime"
    if not args.install:
        print("Instalação não solicitada. Use --install e um Python 3.10–3.13 com --python.")
        return
    if args.python is None:
        parser.error(
            "Informe o Python compatível com --python; o ambiente principal será preservado."
        )
    uv = shutil.which("uv")
    if not uv:
        parser.error("Instale uv antes de preparar o runtime isolado.")
    version = subprocess.check_output(
        [
            str(args.python.resolve()),
            "-I",
            "-c",
            "import sys;print('.'.join(map(str,sys.version_info[:2])))",
        ],
        text=True,
        timeout=15,
    ).strip()
    if version not in ("3.10", "3.11", "3.12", "3.13"):
        parser.error("O Kokoro ONNX requer Python >=3.10 e <3.14.")
    with (ROOT / "pyproject.toml").open("rb") as handle:
        requirements = tomllib.load(handle)["project"]["optional-dependencies"]["kokoro"]
    # Esses caminhos não são fornecidos pela interface ou por mensagens dos agentes.
    target = managed_path(target, ROOT / "voices/kokoro")
    env = dict(os.environ, UV_CACHE_DIR=str(ROOT / ".tmp/kokoro-setup-cache"))
    executable = target / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not executable.is_file():
        subprocess.run(
            [
                uv,
                "venv",
                "--no-python-downloads",
                "--python",
                str(args.python.resolve()),
                str(target),
            ],
            check=True,
            env=env,
            timeout=60,
        )
    subprocess.run(
        [uv, "pip", "install", "--python", str(executable), *requirements],
        check=True,
        env=env,
        timeout=240,
    )
    print("Runtime instalado. Escolha Kokoro nas configurações após disponibilizar os modelos.")


if __name__ == "__main__":
    main()
