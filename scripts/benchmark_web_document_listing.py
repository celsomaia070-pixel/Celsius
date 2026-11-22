"""Opt-in browser reproduction of catalog contention, with a gated toy encoder."""

from __future__ import annotations

import argparse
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
from scripts.benchmark_web_document_concurrency import PROBE, http, upload, wait_browser


class GatedEncoder:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def encode(self, values, **_kwargs):
        import numpy as np

        self.entered.set()
        if not self.release.wait(30):
            raise TimeoutError("Synthetic encoder gate was not released")
        return np.asarray([[1.0, 0.0] for _ in values], dtype=np.float32)


def run(lab):
    from unittest.mock import patch

    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    import core.settings as registry
    from ai.rag import RAGService
    from core.resource_access import SYSTEM, bind_principal
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port
    from scripts.piloto_comercial_model_real_e2e import make_pdf

    report = {
        "synthetic_data_only": True,
        "real_chrome_http_sqlite_and_pdf": True,
        "real_encoder_or_llm": False,
        "gate_seconds_after_request_start": 3,
        "checks": {},
        "errors": [],
    }
    offline_controls(report)
    cfg = config(lab / "instance")
    cfg.decision.enabled = False
    cfg.memory.auto_extract_facts = False
    cfg.agent.explicit_module_access = False
    registry._settings = cfg
    source = lab / "documento_ficticio.pdf"
    make_pdf(source)
    gate = GatedEncoder()
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    timer = None
    started = time.perf_counter()
    with patch.object(RAGService, "_get_model", lambda self: gate):
        try:
            assert server.start(timeout=30)
            with sync_playwright() as pw:
                browser = pw.chromium.launch(
                    executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                    headless=True,
                    args=["--disable-background-networking", "--disable-extensions"],
                )
                try:
                    pages = []
                    for label in ("alpha", "beta"):
                        context = browser.new_context(viewport={"width": 1365, "height": 900})
                        context.route(
                            "**/*",
                            lambda route: (
                                route.continue_()
                                if urlparse(route.request.url).hostname
                                in {"127.0.0.1", "localhost"}
                                else route.abort()
                            ),
                        )
                        context.add_init_script("(" + PROBE + ")()")
                        page = context.new_page()
                        page.on("pageerror", lambda exc: report["errors"].append(str(exc)[:200]))
                        page.goto(server.url + "/app", wait_until="domcontentloaded")
                        if label == "alpha":
                            page.locator("#show-register").click()
                            page.locator("#register-name").fill("Alpha Ficticio")
                            page.locator("#register-email").fill("alpha@example.test")
                            page.locator("#register-password").fill("Synthetic-password-2026!")
                            page.locator("#register-form button[type=submit]").click()
                        else:
                            page.locator("#login-email").fill("beta@example.test")
                            page.locator("#login-password").fill("Synthetic-password-2026!")
                            page.locator("#login-form button[type=submit]").click()
                        page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                        wait_browser(
                            page,
                            "() => window.__concurrency.events.some(e=>e.type==='system.connected')",
                        )
                        pages.append(page)
                        if label == "alpha":
                            registered = http(
                                page,
                                "POST",
                                "/auth/register",
                                {
                                    "email": "beta@example.test",
                                    "password": "Synthetic-password-2026!",
                                    "display_name": "Beta Ficticio",
                                },
                            )
                            assert registered["status"] == 201
                            granted = http(
                                page,
                                "PUT",
                                "/auth/users/" + registered["body"]["id"],
                                {"module_permissions": {"knowledge": ["read"]}},
                            )
                            assert granted["status"] == 200
                    alpha, beta = pages
                    for page in pages:
                        page.locator("#home-files").click()
                    accepted = upload(alpha, source, library=True)
                    assert accepted["status"] == 202, accepted
                    job = accepted["body"]["job"]
                    doc = accepted["body"]["document"]
                    assert gate.entered.wait(5), "Indexing did not reach the encoder"
                    report["checks"]["indexing_reached_real_rag_lock"] = True
                    # Start both requests without awaiting their results, then release the
                    # encoder after a fixed delay. Neither account depends on the other.
                    for page in pages:
                        page.evaluate(
                            """() => {
                              window.__catalogResult=null;
                              const started=performance.now();
                              fetch('/api/v1/documents').then(async res=>{
                                window.__catalogResult={status:res.status,
                                  body:await res.json(),ms:performance.now()-started};
                              }).catch(e=>{window.__catalogResult={error:e.name};});
                            }"""
                        )
                    timer = threading.Timer(3, gate.release.set)
                    timer.start()
                    for label, page in zip(("alpha", "beta"), pages, strict=True):
                        wait_browser(page, "() => window.__catalogResult!==null", timeout=15)
                        report[label] = page.evaluate("window.__catalogResult")
                    report["checks"]["owner_catalog_under_500ms"] = report["alpha"]["ms"] < 500
                    report["checks"]["other_account_catalog_under_500ms"] = (
                        report["beta"]["ms"] < 500
                    )
                    owner_rows = report["alpha"]["body"]["items"]
                    foreign_rows = report["beta"]["body"]["items"]
                    report["checks"]["owner_sees_processing_while_encoder_held"] = any(
                        row["id"] == doc["id"] and row["status"] == "Processando"
                        for row in owner_rows
                    )
                    report["checks"]["other_authorized_account_cannot_see_document"] = not any(
                        row["id"] == doc["id"] for row in foreign_rows
                    )
                    report["checks"]["both_catalog_requests_succeeded"] = all(
                        report[key]["status"] == 200 for key in ("alpha", "beta")
                    )
                    gate.release.set()
                    timer.join(5)
                    wait_browser(
                        alpha,
                        "id=>window.__concurrency.events.some(e=>e.type==='documents.job'&&e.payload?.job?.id===id&&e.payload.job.status==='completed')",
                        argument=job["id"],
                        timeout=20,
                    )
                    wait_browser(
                        alpha,
                        "() => document.querySelector('#documents-list').textContent.includes('Indexado')",
                    )
                    final = http(alpha, "GET", "/documents")
                    report["checks"]["index_and_ui_recovered"] = any(
                        row["id"] == doc["id"]
                        and row["status"] == "Indexado"
                        and row["chunk_count"] > 0
                        for row in final["body"]["items"]
                    )
                    report["checks"]["no_javascript_errors"] = not report["errors"]
                    report["checks"]["no_qt_application"] = QApplication.instance() is None
                    alpha.screenshot(path=str(lab / "indexed.png"))
                finally:
                    browser.close()
        except Exception as exc:
            report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
        finally:
            gate.release.set()
            if timer:
                timer.join(5)
            server.stop(timeout=10)
            with bind_principal(SYSTEM):
                if server.app is not None:
                    library = server.app.state.document_service
                    library._executor.shutdown(wait=True)
                    if library._rag_service:
                        library._rag_service.close()
    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "listing.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    if not args.run:
        parser.error("This synthetic browser benchmark is opt-in; pass --run")
    lab = (ROOT / args.output_dir).resolve()
    if not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab)


if __name__ == "__main__":
    raise SystemExit(main())
