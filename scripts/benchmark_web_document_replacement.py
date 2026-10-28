"""Opt-in replay of an old indexing result arriving after a replacement upload."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, create_pdf, offline_controls
from scripts.benchmark_web_document_concurrency import PROBE, http, upload, wait_browser


def run(lab: Path, *, real_encoder: bool = False) -> int:
    report = {
        "synthetic_only": True,
        "real_encoder": real_encoder,
        "gguf_inference": False,
        "checks": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    from core.resource_access import SYSTEM, bind_principal, principal_for_user
    from core.web_api.server import LocalWebApiServer
    from processors import processar_arquivo
    from scripts.piloto_comercial_chrome_e2e import available_port

    old_indexed, release_old = threading.Event(), threading.Event()
    new_extract, release_new = threading.Event(), threading.Event()
    extraction_calls = []

    def processor(*args, **kwargs):
        extraction_calls.append(Path(args[0]).name)
        if old_indexed.is_set():
            new_extract.set()
            assert release_new.wait(40)
        return processar_arquivo(*args, **kwargs)

    class SyntheticIndexer:
        def index_document(self, *_args, **_kwargs):
            return 1

        def document_summaries(self):
            return []

    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    documents = server.app.state.document_service
    documents._processor = processor
    if real_encoder:
        import torch

        torch.set_num_threads(4)
        rag = documents.rag_service
    else:
        rag = SyntheticIndexer()
        documents._rag_service = rag
    original_index = rag.index_document

    def delayed_result(*args, **kwargs):
        result = original_index(*args, **kwargs)
        if not old_indexed.is_set():
            old_indexed.set()
            assert release_old.wait(40)
        return result

    rag.index_document = delayed_result
    sources = []
    for index, label in enumerate(("old", "new"), 1):
        directory = validate_managed_path(lab / label, data_root=lab)
        directory.mkdir()
        path = directory / ("contrato.pdf" if real_encoder else "contrato.txt")
        if real_encoder:
            create_pdf(path, 1, company=90 + index)
        else:
            path.write_text(
                f"CONTEUDO FICTICIO {'ANTIGO' if index == 1 else 'NOVO'} DO CONTRATO",
                encoding="utf-8",
            )
        sources.append(path)
    try:
        assert server.start(timeout=25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking"],
            )
            try:
                context = browser.new_context(viewport={"width": 1365, "height": 900})
                context.route(
                    "**/*",
                    lambda route: (
                        route.continue_()
                        if urlparse(route.request.url).hostname in {"127.0.0.1", "localhost"}
                        else route.abort()
                    ),
                )
                context.add_init_script("(" + PROBE + ")()")
                page = context.new_page()
                page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)))
                page.goto(server.url + "/app", wait_until="domcontentloaded")
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador Ficticio")
                page.locator("#register-email").fill("replacement@example.test")
                page.locator("#register-password").fill("Synthetic-password-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                wait_browser(
                    page, "()=>window.__concurrency.events.some(e=>e.type==='system.connected')"
                )
                navigation = page.evaluate("performance.timeOrigin")
                page.locator("#home-files").click()
                first = upload(page, sources[0], library=True)
                assert first["status"] == 202
                deadline = time.perf_counter() + 90
                while not old_indexed.is_set() and time.perf_counter() < deadline:
                    page.wait_for_timeout(25)
                assert old_indexed.is_set(), "Old index did not reach the controlled return gate"
                second = upload(page, sources[1], library=True)
                assert second["status"] == 202
                document_id = second["body"]["document"]["id"]
                report["checks"]["replacement_keeps_document_identity"] = (
                    document_id == first["body"]["document"]["id"]
                )
                release_old.set()
                deadline = time.perf_counter() + 10
                while time.perf_counter() < deadline:
                    old_job = http(page, "GET", "/documents/jobs/" + first["body"]["job"]["id"])[
                        "body"
                    ]["job"]
                    if old_job["status"] in {"completed", "failed", "superseded"}:
                        break
                    page.wait_for_timeout(100)
                report["old_job_after_replacement"] = old_job
                report["checks"]["old_job_marked_superseded"] = old_job["status"] == "superseded"
                saved = page.request.get(server.url + "/api/v1/documents/" + document_id + "/file")
                report["checks"]["replacement_accessible_before_finishing_index"] = (
                    saved.status == 200
                    and hashlib.sha256(saved.body()).digest()
                    == hashlib.sha256(sources[1].read_bytes()).digest()
                )
                rows = http(page, "GET", "/documents")["body"]["items"]
                report["checks"]["one_current_document_remains_in_catalog"] = (
                    len(rows) == 1 and rows[0]["id"] == document_id
                )
                report["checks"]["newer_job_state_preserved"] = (
                    bool(rows)
                    and rows[0]["processing"]["id"] == second["body"]["job"]["id"]
                    and rows[0]["status"] == "Processando"
                )
                release_new.set()
                deadline = time.perf_counter() + (90 if real_encoder else 15)
                while time.perf_counter() < deadline:
                    new_job = http(page, "GET", "/documents/jobs/" + second["body"]["job"]["id"])[
                        "body"
                    ]["job"]
                    if new_job["status"] in {"completed", "failed", "superseded"}:
                        break
                    page.wait_for_timeout(150)
                report["new_job"] = new_job
                report["checks"]["replacement_index_completed"] = new_job["status"] == "completed"
                saved = page.request.get(server.url + "/api/v1/documents/" + document_id + "/file")
                report["checks"]["current_original_hash_preserved"] = (
                    saved.status == 200
                    and hashlib.sha256(saved.body()).digest()
                    == hashlib.sha256(sources[1].read_bytes()).digest()
                )
                if real_encoder and new_job["status"] == "completed":
                    owner = new_job["owner_id"]
                    with bind_principal(
                        principal_for_user(server.app.state.user_service.get_user(owner))
                    ):
                        catalog = rag.document_summaries()
                    report["checks"]["verified_index_matches_replacement_source"] = (
                        len(catalog) == 1
                        and catalog[0]["metadata"].get("source_file_sha256")
                        == hashlib.sha256(sources[1].read_bytes()).hexdigest()
                        and catalog[0]["chunk_count"] > 0
                    )
                if report["checks"]["replacement_index_completed"]:
                    wait_browser(
                        page,
                        "()=>state.documentItems.length===1&&state.documentItems[0].status==='Indexado'",
                    )
                report["checks"]["no_reload"] = (
                    page.evaluate("performance.timeOrigin") == navigation
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                page.screenshot(path=str(lab / "replacement_result.png"))
            finally:
                release_old.set()
                release_new.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        release_old.set()
        release_new.set()
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            documents.shutdown()
            documents._executor.shutdown(wait=True)
            if real_encoder:
                rag.close()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(
        validate_managed_path(lab / "document_replacement.json", data_root=lab), report
    )
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--real-encoder", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not args.run or not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use --run and a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, real_encoder=args.real_encoder)


if __name__ == "__main__":
    raise SystemExit(main())
