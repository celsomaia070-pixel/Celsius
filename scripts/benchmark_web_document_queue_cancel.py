"""Opt-in Chrome queue withdrawal, with deterministic text or real local PDF embeddings."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, offline_controls
from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser


def run(lab: Path, *, real_encoder: bool = False) -> int:
    report = {
        "synthetic_only": True,
        "real_chrome_http_and_text_extraction": True,
        "deterministic_indexer": not real_encoder,
        "real_encoder": real_encoder,
        "gguf_inference": False,
        "checks": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    from core.resource_access import SYSTEM, bind_principal
    from core.web_api.server import LocalWebApiServer
    from processors import processar_arquivo
    from scripts.piloto_comercial_chrome_e2e import available_port

    extracting, release_extraction = threading.Event(), threading.Event()
    indexing, release_indexing = threading.Event(), threading.Event()

    indexed_names, extracted_inputs = [], []

    class SyntheticIndexer:
        def index_document(self, *_args):
            indexed_names.append(_args[1])
            indexing.set()
            assert release_indexing.wait(40)
            return 2

        def document_summaries(self):
            return []

    def extract(*args, **kwargs):
        extracted_inputs.append(Path(args[0]).name)
        extracting.set()
        assert release_extraction.wait(40)
        return processar_arquivo(*args, **kwargs)

    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    documents = server.app.state.document_service
    documents._processor = extract
    if real_encoder:
        import torch

        torch.set_num_threads(4)
        rag = documents.rag_service
        original_model = rag._get_model
        original_index = rag.index_document

        def prepare_model():
            indexing.set()
            assert release_indexing.wait(40)
            return original_model()

        def tracked_index(text, name, *args, **kwargs):
            indexed_names.append(name)
            return original_index(text, name, *args, **kwargs)

        rag._get_model = prepare_model
        rag.index_document = tracked_index
    else:
        documents._rag_service = SyntheticIndexer()
    sources = []
    for index in (1, 2):
        suffix = ".pdf" if real_encoder else ".txt"
        path = validate_managed_path(lab / f"fixture_ficticia_{index}{suffix}", data_root=lab)
        if real_encoder:
            from scripts.piloto_comercial_model_real_e2e import make_pdf

            make_pdf(path)
        else:
            path.write_text(
                f"CONTEUDO FICTICIO {index}: pedido interno e prazo de sete dias.", encoding="utf-8"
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

                def route_request(route):
                    url = urlparse(route.request.url)
                    if url.hostname not in {"127.0.0.1", "localhost"}:
                        route.abort()
                    else:
                        route.continue_()

                context.route("**/*", route_request)
                context.add_init_script("(" + PROBE + ")()")
                page = context.new_page()
                pending_requests = {}
                report["http_errors"] = []
                report["websocket_attempts"] = []
                page.on(
                    "request",
                    lambda request: pending_requests.__setitem__(
                        id(request), urlparse(request.url).path
                    ),
                )
                page.on("requestfinished", lambda request: pending_requests.pop(id(request), None))
                page.on("requestfailed", lambda request: pending_requests.pop(id(request), None))
                page.on(
                    "response",
                    lambda response: (
                        report["http_errors"].append(
                            {"path": urlparse(response.url).path, "status": response.status}
                        )
                        if response.status >= 400
                        else None
                    ),
                )
                page.on(
                    "websocket",
                    lambda socket: report["websocket_attempts"].append(urlparse(socket.url).path),
                )
                page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)))
                page.goto(server.url + "/app", wait_until="domcontentloaded")
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador Ficticio")
                page.locator("#register-email").fill("progress@example.test")
                page.locator("#register-password").fill("Synthetic-password-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                wait_browser(
                    page, "()=>window.__concurrency.events.some(e=>e.type==='system.connected')"
                )
                navigation = page.evaluate("performance.timeOrigin")
                page.locator("#home-files").click()
                page.locator("#documents-add").click()
                page.locator("#documents-files").set_input_files([str(path) for path in sources])
                page.locator("#documents-upload").click()
                page.locator("#documents-dialog").wait_for(state="hidden", timeout=20000)
                wait_browser(
                    page,
                    "()=>{const t=document.querySelector('#documents-list').textContent;return t.includes('Extraindo texto')&&t.includes('Na fila');}",
                )
                report["checks"]["extraction_and_queue_visible_together"] = extracting.is_set()
                first = http(page, "GET", "/documents")["body"]["items"]
                report["phases_while_held"] = sorted(item["processing"]["phase"] for item in first)
                page.screenshot(path=str(lab / "queue_and_extraction.png"))
                queued = next(item for item in first if item["processing"]["status"] == "queued")
                active = next(
                    item for item in first if item["processing"]["status"] == "processing"
                )
                controls = page.get_by_role(
                    "button", name="Retirar " + queued["title"] + " da fila", exact=True
                )
                report["checks"]["withdrawal_offered_for_queued_only"] = (
                    page.get_by_role("button", name=re.compile("^Retirar .* da fila$")).count() == 1
                )
                cancel_started = time.perf_counter()
                controls.click(timeout=5000)
                wait_browser(
                    page,
                    "id=>state.documentItems.some(i=>i.id===id&&i.status==='Interrompido')",
                    argument=queued["id"],
                )
                cancelled = http(page, "GET", "/documents/jobs/" + queued["processing"]["id"])[
                    "body"
                ]["job"]
                report["withdrawal_observed_ms"] = round(
                    (time.perf_counter() - cancel_started) * 1000, 3
                )
                report["cancelled_job"] = cancelled
                report["checks"]["queued_job_terminal_without_processing"] = (
                    cancelled["status"] == "cancelled"
                    and not cancelled["started_at"]
                    and cancelled["timings"]["processing_ms"] == 0
                )
                if not active["processing"].get("can_interrupt", False):
                    report["checks"]["active_cancellation_rejected"] = (
                        http(
                            page,
                            "POST",
                            "/documents/jobs/" + active["processing"]["id"] + "/cancel",
                            {},
                        )["status"]
                        == 409
                    )
                else:
                    report["checks"]["active_work_remains_independent"] = (
                        http(page, "GET", "/documents/jobs/" + active["processing"]["id"])["body"][
                            "job"
                        ]["status"]
                        == "processing"
                    )
                report["checks"]["active_job_still_processing"] = (
                    http(page, "GET", "/documents/jobs/" + active["processing"]["id"])["body"][
                        "job"
                    ]["status"]
                    == "processing"
                )
                saved = page.request.get(server.url + "/api/v1/documents/" + queued["id"] + "/file")
                report["checks"]["cancelled_original_downloadable"] = (
                    saved.status == 200 and saved.body() == sources[1].read_bytes()
                )
                page.locator("#documents-status-filter").select_option(label="Interrompido")
                report["checks"]["interrupted_filter_returns_queued_document"] = (
                    page.locator("#documents-list tr").count() == 1
                    and queued["title"] in page.locator("#documents-list").inner_text()
                )
                page.locator("#documents-status-filter").select_option("")
                page.screenshot(path=str(lab / "withdrawn_with_original_preserved.png"))
                release_extraction.set()
                wait_browser(
                    page,
                    "()=>document.querySelector('#documents-list').textContent.includes('Criando índice de pesquisa')",
                    timeout=25,
                )
                deadline = time.perf_counter() + 25
                while not indexing.is_set() and time.perf_counter() < deadline:
                    page.wait_for_timeout(25)
                report["checks"]["index_phase_visible_before_completion"] = (
                    indexing.is_set() and not release_indexing.is_set()
                )
                release_indexing.set()
                wait_browser(
                    page,
                    "id=>state.documentItems.some(i=>i.id===id&&i.status==='Indexado')",
                    argument=active["id"],
                    timeout=90 if real_encoder else 15,
                )
                documents._executor.submit(lambda: None).result(timeout=5)
                report["checks"]["cancelled_source_not_extracted_or_indexed"] = (
                    len(extracted_inputs) == 1 and queued["filename"] not in indexed_names
                )
                page.get_by_role("button", name="Reindexar " + queued["title"], exact=True).click()
                wait_browser(
                    page,
                    "()=>state.documentItems.length===2&&state.documentItems.every(i=>i.status==='Indexado')",
                    timeout=90 if real_encoder else 20,
                )
                rows = http(page, "GET", "/documents")["body"]["items"]
                report["jobs"] = [item["processing"] for item in rows]
                report["checks"]["withdrawn_document_reindexed_on_request"] = any(
                    item["id"] == queued["id"] and item["processing"]["id"] != cancelled["id"]
                    for item in rows
                )
                report["checks"]["both_jobs_completed_with_terminal_times"] = all(
                    job["status"] == "completed"
                    and job["finished_at"]
                    and job["timings"]["total_ms"] > 0
                    for job in report["jobs"]
                )
                for index, path in enumerate(sources, 1):
                    row = next(item for item in rows if item["filename"] == path.name)
                    downloaded = page.request.get(
                        server.url + "/api/v1/documents/" + row["id"] + "/file"
                    )
                    report["checks"][f"original_{index}_hash_preserved"] = (
                        downloaded.status == 200
                        and hashlib.sha256(downloaded.body()).digest()
                        == hashlib.sha256(path.read_bytes()).digest()
                    )
                report["checks"]["no_reload"] = (
                    page.evaluate("performance.timeOrigin") == navigation
                )
                report["checks"]["no_fake_percent"] = (
                    "%" not in page.locator("#documents-list").inner_text()
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                page.screenshot(path=str(lab / "completed.png"))
            finally:
                if not report["checks"].get("no_qt_application"):
                    report["pending_paths_at_exit"] = list(pending_requests.values())
                    report["ui_at_exit"] = page.evaluate("""()=>({
                        filter:document.querySelector('#documents-status-filter').value,
                        rows:document.querySelector('#documents-list').innerText,
                        items:state.documentItems,
                        events:window.__concurrency.events.slice(-12)
                        ,registrationError:document.querySelector('#register-error').textContent
                    })""")
                release_extraction.set()
                release_indexing.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
        report["job_states_on_error"] = [job.public_dict() for job in documents._jobs.values()]
        report["indexed_names_on_error"] = list(indexed_names)
    finally:
        release_extraction.set()
        release_indexing.set()
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            documents.shutdown()
            documents._executor.shutdown(wait=True)
            if real_encoder and documents._rag_service is not None:
                documents._rag_service.close()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(
        validate_managed_path(lab / "document_queue_cancel.json", data_root=lab), report
    )
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    parser.add_argument("--real-encoder", action="store_true")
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
