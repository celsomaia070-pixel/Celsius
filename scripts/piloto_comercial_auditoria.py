"""Auditoria repetivel do Celsius para preparar a Versao Comercial Piloto 1.0.

Somente testes automatizados existentes, executados com fixtures isoladas.
Nao inicia servidor externo, nao altera dados empresariais e nao instala nada.
Nenhum resultado automatizado implica demonstracao real ou release aprovada.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AUDIT_DIR = ROOT / ".tmp" / "piloto_comercial"

# Piloto COMERCIAL WEB: nao inclui GUI PySide6, GUI desktop ou instalador.
# Testes de core abaixo so entram quando sustentam fluxos disponiveis no /app.
CHECKS = {
    "interface_web": (
        "tests/test_web_api.py",
        "tests/test_web_api_server.py",
        "tests/test_sidebar_preferences.py",
        "tests/test_web_agents.py",
    ),
    "chat_web": (
        "tests/test_chat_service.py",
        "tests/test_chat_queue.py",
        "tests/test_chat_outputs.py",
        "tests/test_web_agents.py",
    ),
    "documentos_web": (
        "tests/test_large_scanned_pdf_summary.py",
        "tests/test_documents.py",
        "tests/test_document_task_e55.py",
        "tests/test_document_evidence_provenance.py",
    ),
    "estoque_web": (
        "tests/test_inventory_persistence.py",
        "tests/test_spoken_stock_h2.py",
        "tests/test_stock_quantity_h3.py",
        "tests/test_module_access_ingress.py",
    ),
    "voz_e_celular_web": (
        "tests/test_mobile_voice.py",
        "tests/test_mobile_access.py",
        "tests/test_mobile_bridge.py",
        "tests/test_mobile_delivery.py",
    ),
    "gestao_web": (
        "tests/test_web_agenda.py",
        "tests/test_agenda_http_pages.py",
        "tests/test_business_records.py",
        "tests/test_quote_exports.py",
        "tests/test_relationship_http_pages.py",
    ),
    "autenticacao_e_servidor_web": (
        "tests/test_users.py",
        "tests/test_web_api_server.py",
        "tests/test_http_read_control.py",
        "tests/test_web_api.py",
    ),
}
COUNTS = re.compile(r"(?P<count>\d+)\s+(?P<kind>passed|failed|skipped|error|errors|xfailed)\b")


def equipment_snapshot(root: Path = ROOT) -> dict:
    models = list((root / "resources").rglob("*.gguf")) if (root / "resources").is_dir() else []
    packages = ("llama_cpp", "fastapi", "pypdf", "faster_whisper", "sounddevice")
    return {
        "gguf_files_found": len(models),
        "gguf_total_gib": round(sum(p.stat().st_size for p in models) / 1024**3, 2),
        "ffmpeg_on_path": shutil.which("ffmpeg") is not None,
        "importable_dependencies": {
            name: importlib.util.find_spec(name) is not None for name in packages
        },
        "model_inference_executed": False,
        "microphone_real_recording_executed": False,
        "web_server_opened_in_real_browser": False,
        "real_web_jarvis_response_verified": False,
        "llm_response_verified": False,
    }


def safe_report_destination(value: str, root: Path = ROOT) -> Path:
    folder = root / ".tmp" / "piloto_comercial"
    target = (root / value).absolute()
    if target.suffix.lower() != ".json":
        raise ValueError("Relatorio deve ser JSON.")
    if target.parent != folder.absolute():
        raise PermissionError("Relatorios somente em .tmp/piloto_comercial.")
    if any(p.is_symlink() for p in (target, folder, folder.parent)):
        raise PermissionError("Links simbolicos nao sao permitidos.")
    if target.exists():
        raise FileExistsError("Relatorio existente nunca sera sobrescrito.")
    return target


def run_checks(groups: tuple[str, ...] | None = None, *, timeout_seconds: int = 240) -> dict:
    selected = groups or tuple(CHECKS)
    if any(name not in CHECKS for name in selected):
        raise ValueError("Grupo desconhecido.")
    results: dict[str, dict] = {}
    for group in selected:
        test_paths = CHECKS[group]
        if any(not (ROOT / path).is_file() for path in test_paths):
            results[group] = {"status": "blocked", "reason": "Teste declarado ausente."}
            continue
        started = time.monotonic()
        try:
            result = subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "--disable-warnings", *test_paths],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=timeout_seconds,
                check=False,
            )
            lines = (result.stdout + "\n" + result.stderr).splitlines()
            summary = next(
                (line for line in reversed(lines) if " passed" in line or " failed" in line),
                "",
            )
            counts = {
                kind: sum(
                    int(m.group("count"))
                    for m in COUNTS.finditer(summary)
                    if m.group("kind") == kind
                )
                for kind in ("passed", "failed", "skipped", "errors")
            }
            results[group] = {
                "status": "automated_pass" if result.returncode == 0 else "automated_fail",
                "exit_code": result.returncode,
                "counts": counts,
                "duration_seconds": round(time.monotonic() - started, 2),
                "test_files": len(test_paths),
                # No stdout/stderr in JSON: test logs could contain local paths.
                "manual_end_to_end_verified": False,
            }
        except subprocess.TimeoutExpired:
            results[group] = {
                "status": "timeout",
                "duration_seconds": round(time.monotonic() - started, 2),
                "manual_end_to_end_verified": False,
            }
    all_pass = all(r["status"] == "automated_pass" for r in results.values())
    return {
        "program": "Celsius",
        "milestone": "piloto_comercial_1_0",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "status": "automated_gates_pass_manual_pending"
        if all_pass
        else "automated_gates_incomplete",
        "groups": results,
        "environment": equipment_snapshot(),
        "all_selected_automated_groups_pass": all_pass,
        "target_interface": "web_local_browser",
        "commercial_demo_approved": False,
        "web_demo_end_to_end_verified": False,
        "voice_microphone_tested": False,
        "sale_ready": False,
        "limitations": (
            "Fixtures e mocks nao provam inferencia GGUF, audio do navegador, "
            "UI web no navegador, qualidade de PDFs, rede LAN ou vendas."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Executa os testes selecionados")
    parser.add_argument("--group", action="append", choices=tuple(CHECKS))
    parser.add_argument("--timeout-seconds", type=int, default=240)
    parser.add_argument("--output", default=".tmp/piloto_comercial/auditoria.json")
    args = parser.parse_args(argv)
    if not args.run:
        print("Grupos disponíveis:")
        for group, paths in CHECKS.items():
            print(f"- {group} ({len(paths)} arquivos de teste)")
        print("Use --run e --output para gerar relatório. Não aprova uma release.")
        return 0
    if not 30 <= args.timeout_seconds <= 900:
        parser.error("Tempo por grupo deve estar entre 30 e 900 segundos.")
    target = safe_report_destination(args.output, root=ROOT)
    report = run_checks(
        tuple(args.group) if args.group else None, timeout_seconds=args.timeout_seconds
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation: never replace another run's audit report.
    with target.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, ensure_ascii=False, indent=2)
    for group, outcome in report["groups"].items():
        print(f"{group}: {outcome['status']} {outcome.get('counts', {})}", flush=True)
    print(f"Relatorio: {target.relative_to(ROOT)}")
    return 0 if report["all_selected_automated_groups_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
