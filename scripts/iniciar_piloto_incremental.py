"""Abre o Celsius Web real em localhost com dados ficticios persistentes.

Este launcher nunca usa a pasta data/ do projeto principal. Para outra base,
passe --profile outro-identificador (nao apaga uma base existente).
"""

from __future__ import annotations

import argparse
import os
import re
import socket
import sys
import urllib.request
import webbrowser
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import core.settings as registry  # noqa: E402
from core.settings import Settings  # noqa: E402
from core.web_api.server import LocalWebApiServer  # noqa: E402
from scripts.benchmark_enterprise_firetest import offline_controls  # noqa: E402

PROFILE_RE = re.compile(r"[a-z][a-z0-9_-]{2,31}\Z")


def available_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def config(scratch: Path) -> Settings:
    cfg = Settings(
        base_dir=scratch,
        data_dir=scratch / "data",
        resources_dir=ROOT / "resources",
        logs_dir=scratch / "logs",
        memorias_file=scratch / "memorias.json",
        chats_file=scratch / "chats.json",
        inventory_file=scratch / "inventory.json",
        audio_temp_file=scratch / "audio_temp.mp3",
        audio_mic_file=scratch / "audio_mic.wav",
    )
    cfg.customer.company_name = "Celsius Piloto - Empresa Ficticia"
    cfg.customer.user_name = "Operador de Teste"
    cfg.mobile.allow_lan = False
    cfg.mobile.enabled = False
    cfg.modules.set_enabled(
        [
            *cfg.modules.enabled,
            "customers",
            "quotes",
            "financial",
            "products_services",
            "knowledge",
            "agenda",
        ]
    )
    cfg.model.llm_model = "qwen3-8b-q4km"
    cfg.model.enabled_llm_model_ids = ["qwen3-8b-q4km"]
    cfg.model.num_ctx = 4096
    cfg.model.num_predict = 768
    cfg.model.n_batch = 256
    cfg.model.n_threads = 4
    cfg.model.n_gpu_layers = -1
    cfg.model.use_mlock = False
    cfg.model.warm_up_on_load = False
    cfg.rag.enable_reranking = False
    cfg.rag.experimental_exact_cache = False
    cfg.initialize()
    return cfg


def profile_path(name: str, *, root: Path = ROOT) -> Path:
    """Fail closed on invalid profiles, symlinks, junctions and escapes."""
    if not PROFILE_RE.fullmatch(name):
        raise ValueError("Perfil deve ter 3 a 32 caracteres: a-z, 0-9, _ ou -.")
    temp_root = root / ".tmp"
    if temp_root.is_symlink() or os.path.isjunction(temp_root):
        raise ValueError("Pasta temporaria nao pode ser link ou juncao.")
    if temp_root.exists() and not temp_root.is_dir():
        raise ValueError("Pasta temporaria invalida.")
    if temp_root.resolve().parent != root.resolve():
        raise ValueError("Pasta temporaria fora da raiz de trabalho.")
    base = temp_root / "implantacao-incremental"
    if base.is_symlink() or os.path.isjunction(base):
        raise ValueError("Raiz de piloto nao pode ser link ou juncao.")
    if base.exists() and not base.is_dir():
        raise ValueError("Raiz de piloto invalida.")
    base.mkdir(parents=True, exist_ok=True)
    destination = base / name
    if destination.is_symlink() or os.path.isjunction(destination):
        raise ValueError("Perfil nao pode ser link ou juncao.")
    if destination.exists() and not destination.is_dir():
        raise ValueError("Perfil invalido: caminho nao e um diretorio.")
    if destination.resolve().parent != base.resolve():
        raise ValueError("Perfil fora da raiz de piloto.")
    destination.mkdir(exist_ok=True)
    return destination


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="piloto-001")
    parser.add_argument("--smoke", action="store_true", help="Verifica /app e encerra.")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument(
        "--qa-explicit-access",
        action="store_true",
        help="Exige permissao explicita por modulo, somente em perfil qa-*.",
    )
    args = parser.parse_args(argv)
    if args.qa_explicit_access and not args.profile.startswith("qa-"):
        parser.error("--qa-explicit-access requer perfil qa-* isolado.")
    try:
        scratch = profile_path(args.profile)
    except ValueError as exc:
        parser.error(str(exc))

    audit: dict = {}
    offline_controls(audit)
    cfg = config(scratch)
    if args.qa_explicit_access:
        cfg.agent.explicit_module_access = True
    registry._settings = cfg
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    if not server.start(timeout=30):
        print("ERRO: servidor web local nao iniciou.", flush=True)
        return 1

    address = f"{server.url}/app"
    try:
        if args.smoke:
            with urllib.request.urlopen(address, timeout=10) as response:
                html = response.read(1024 * 1024).decode("utf-8", errors="replace")
                ok = response.status == 200 and "Celsius" in html
            print(f"SMOKE={'PASS' if ok else 'FAIL'} URL={address} PERFIL={scratch}")
            return 0 if ok else 1

        print("CELSIUS PILOTO INCREMENTAL - SOMENTE DADOS FICTICIOS")
        print(f"Interface: {address}")
        print(f"Base isolada e persistente: {scratch}")
        print("Abrir novamente: iniciar com o mesmo --profile.")
        print("Use conta de teste. Nao insira informacoes empresariais reais.")
        print("Pressione Enter para encerrar o servidor.")
        if not args.no_browser:
            webbrowser.open(address)
        with suppress(EOFError, KeyboardInterrupt):
            input()
        return 0
    finally:
        server.stop(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
