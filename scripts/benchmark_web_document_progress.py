"""Opt-in Chrome queue/phase rehearsal; fictional text and a deterministic indexer."""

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
from scripts.benchmark_enterprise_firetest import config, offline_controls
from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser


def run(lab: Path, *, javascript_override: Path | None = None) -> int:
    report = {
        "synthetic_only": True,
        "real_chrome_http_and_text_extraction": True,
        "deterministic_indexer": True,
        "real_encoder_or_llm": False,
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

    class SyntheticIndexer:
        def index_document(self, *_args):
            indexing.set()
            assert release_indexing.wait(40)
            return 2

        def document_summaries(self):
            return []

    def extract(*args, **kwargs):
        extracting.set()
        assert release_extraction.wait(40)
        return processar_arquivo(*args, **kwargs)

    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    documents = server.app.state.document_service
    documents._processor = extract
    documents._rag_service = SyntheticIndexer()
    sources = []
    for index in (1, 2):
        path = validate_managed_path(lab / f"fixture_ficticia_{index}.txt", data_root=lab)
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
                    elif javascript_override and url.path == "/app/assets/app.js":
                        route.fulfill(
                            path=str(
                                validate_managed_path(javascript_override, data_root=ROOT / ".tmp")
                            ),
                            content_type="application/javascript",
                        )
                    else:
                        route.continue_()

                context.route("**/*", route_request)
                context.add_init_script("(" + PROBE + ")()")
                page = context.new_page()
                page.on("pageerror", lambda exc: report["javascript_errors"].append(str(exc)))
                page.goto(server.url + "/app", wait_until="domcontentloaded")
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador Ficticio")
                page.locator("#register-email").fill("progress@example.test")
                page.locator("#register-password").fill("Synthetic-password-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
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
                    "()=>state.documentItems.length===2&&state.documentItems.every(i=>i.status==='Indexado')",
                    timeout=20,
                )
                rows = http(page, "GET", "/documents")["body"]["items"]
                report["jobs"] = [item["processing"] for item in rows]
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
                release_extraction.set()
                release_indexing.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        release_extraction.set()
        release_indexing.set()
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            documents.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "document_progress.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not args.run or not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use --run and a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab)


if __name__ == "__main__":
    raise SystemExit(main())
