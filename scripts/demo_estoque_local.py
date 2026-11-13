"""Inicia o Celsius Web em localhost com uma base fictícia nova e isolada."""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import core.settings as registry  # noqa: E402
from core.file_security import validate_managed_path  # noqa: E402
from core.web_api.server import LocalWebApiServer  # noqa: E402
from scripts.benchmark_enterprise_firetest import config, offline_controls  # noqa: E402
from scripts.piloto_comercial_chrome_e2e import available_port  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", type=Path, help="Retoma uma base de demonstração existente.")
    args = parser.parse_args(argv)
    scratch_root = ROOT / ".tmp"
    scratch_root.mkdir(exist_ok=True)
    if args.resume:
        scratch = validate_managed_path(args.resume.resolve(), data_root=scratch_root)
        if (
            scratch.parent != scratch_root.resolve()
            or not scratch.name.startswith("demo-estoque-")
            or not (scratch / "data").is_dir()
        ):
            parser.error("Use uma base demo-estoque existente dentro da pasta .tmp.")
    else:
        scratch = Path(tempfile.mkdtemp(prefix="demo-estoque-", dir=scratch_root))
    network_report: dict = {}
    offline_controls(network_report)
    cfg = config(scratch)
    registry._settings = cfg
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    if not server.start(timeout=30):
        print("Não foi possível iniciar a interface local.", flush=True)
        return 1
    print(f"Abra {server.url}/app", flush=True)
    print(f"Base fictícia isolada: {scratch}", flush=True)
    print(f'Retomar esta base: python scripts/demo_estoque_local.py --resume "{scratch}"')
    print("Crie uma conta fictícia e siga o roteiro em docs/INTEGRACAO_COMERCIAL_20261106.md.")
    print("Pressione Enter para encerrar.", flush=True)
    try:
        input()
    except (EOFError, KeyboardInterrupt):
        pass
    finally:
        server.stop(timeout=10)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
