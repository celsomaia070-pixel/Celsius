"""Opt-in Chrome interruption after the first Qwen3 encoder layer has completed."""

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
        "encode_batches": [],
    }
    offline_controls(report)
    import numpy as np
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    from core.resource_access import SYSTEM, bind_principal, principal_for_user
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port

    batch_started, release_model = threading.Event(), threading.Event()
    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    documents = server.app.state.document_service
    rag = documents.rag_service
    if real_encoder:
        import torch

        torch.set_num_threads(4)
    else:

        class FakeCPU:
            device = "cpu"

            def encode(self, texts, **_kwargs):
                assert release_model.wait(30)
                return np.ones((len(texts), 2), dtype=np.float32)

        rag._get_model = lambda: fake_model
        fake_model = FakeCPU()
    original_model = rag._get_model
    wrapped = set()
    restore = []

    def observed_model():
        model = original_model()
        if id(model) not in wrapped:
            original_encode = model.encode

            def encode(texts, **kwargs):
                report["encode_batches"].append({"texts": len(texts)})
                if batch_started.is_set() or not real_encoder:
                    batch_started.set()
                    return original_encode(texts, **kwargs)
                layers = [
                    part for part in model.modules() if type(part).__name__ == "Qwen3DecoderLayer"
                ]
                if not layers:
                    raise RuntimeError(
                        "The mid-forward rehearsal requires the installed Qwen3 encoder"
                    )
                marker = [None]

                def first_layer_completed(*_args):
                    marker[0].remove()
                    report["first_layer_completed_before_request"] = True
                    batch_started.set()

                marker[0] = layers[0].register_forward_hook(first_layer_completed)
                try:
                    return original_encode(texts, **kwargs)
                finally:
                    marker[0].remove()

            restore.append((model, original_encode))
            model.encode = encode
            wrapped.add(id(model))
        return model

    rag._get_model = observed_model
    source = validate_managed_path(lab / "manual_cancelamento.pdf", data_root=lab)
    create_pdf(source, 2, company=77)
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
                page.locator("#register-email").fill("active@example.test")
                page.locator("#register-password").fill("Synthetic-password-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                wait_browser(
                    page, "()=>window.__concurrency.events.some(e=>e.type==='system.connected')"
                )
                navigation = page.evaluate("performance.timeOrigin")
                page.locator("#home-files").click()
                accepted = upload(page, source, library=True)
                assert accepted["status"] == 202
                job = accepted["body"]["job"]
                document = accepted["body"]["document"]
                deadline = time.perf_counter() + 90
                while not batch_started.is_set() and time.perf_counter() < deadline:
                    page.wait_for_timeout(25)
                assert batch_started.is_set(), "Encoder did not start its controlled batch"
                before = http(page, "GET", "/documents/jobs/" + job["id"])["body"]["job"]
                report["checks"]["interruption_available_before_commit"] = (
                    before.get("can_interrupt") is True
                )
                started = time.perf_counter()
                with page.expect_response(
                    lambda response: (
                        response.url.endswith("/jobs/" + job["id"] + "/cancel")
                        and response.request.method == "POST"
                    ),
                    timeout=15000,
                ) as requested:
                    page.get_by_role(
                        "button",
                        name="Interromper processamento de " + document["title"],
                        exact=True,
                    ).click()
                response = requested.value
                report["request_observed_ms"] = round((time.perf_counter() - started) * 1000, 3)
                body = response.json()
                report["checks"]["request_is_pending_not_falsely_terminal"] = (
                    response.status == 202
                    and body["job"]["status"] == "cancelling"
                    and not body["job"]["finished_at"]
                )
                observer = pw.request.new_context(base_url=server.url)
                try:
                    health_started = time.perf_counter()
                    health = observer.get("/api/v1/health", timeout=5000)
                    report["health_during_stop_ms"] = round(
                        (time.perf_counter() - health_started) * 1000, 3
                    )
                    report["checks"]["independent_http_available_while_stopping"] = (
                        health.status == 200
                    )
                finally:
                    observer.dispose()
                release_model.set()
                wait_browser(
                    page,
                    "id=>window.__concurrency.events.some(e=>e.type==='documents.job'&&e.payload?.job?.id===id&&['cancelled','failed'].includes(e.payload.job.status))",
                    argument=job["id"],
                    timeout=120,
                )
                report["terminal_stop_observed_ms"] = round(
                    (time.perf_counter() - started) * 1000, 3
                )
                stopped = http(page, "GET", "/documents/jobs/" + job["id"])["body"]["job"]
                report["stopped_job"] = stopped
                report["checks"]["worker_reached_cancelled_terminal"] = stopped[
                    "status"
                ] == "cancelled" and bool(stopped["finished_at"])
                owner = stopped["owner_id"]
                user = server.app.state.user_service.get_user(owner)
                with bind_principal(principal_for_user(user)):
                    count = rag.collection.count()
                report["vectors_after_stop"] = count
                report["checks"]["no_partial_index_persisted"] = count == 0
                original = page.request.get(
                    server.url + "/api/v1/documents/" + document["id"] + "/file"
                )
                digest = hashlib.sha256(source.read_bytes()).hexdigest()
                report["checks"]["original_hash_preserved"] = (
                    original.status == 200 and hashlib.sha256(original.body()).hexdigest() == digest
                )
                wait_browser(page, "()=>state.documentItems.some(i=>i.status==='Interrompido')")
                report["checks"]["interrupted_state_visible"] = True
                page.screenshot(path=str(lab / "interrupted_original_preserved.png"))
                with page.expect_response(
                    lambda reply: (
                        reply.url.endswith("/" + document["id"] + "/reindex")
                        and reply.request.method == "POST"
                    ),
                    timeout=15000,
                ) as reindexed:
                    page.get_by_role(
                        "button", name="Reindexar " + document["title"], exact=True
                    ).click()
                resumed = reindexed.value.json()["job"]
                wait_browser(
                    page,
                    "id=>window.__concurrency.events.some(e=>e.type==='documents.job'&&e.payload?.job?.id===id&&['completed','failed'].includes(e.payload.job.status))",
                    argument=resumed["id"],
                    timeout=120,
                )
                final = http(page, "GET", "/documents/jobs/" + resumed["id"])["body"]["job"]
                report["reindex_job"] = final
                report["checks"]["explicit_reindex_completes"] = final["status"] == "completed"
                with bind_principal(principal_for_user(user)):
                    summaries = rag.document_summaries()
                report["checks"]["verified_index_matches_original_after_reindex"] = (
                    len(summaries) == 1
                    and summaries[0]["metadata"].get("source_file_sha256") == digest
                    and summaries[0]["chunk_count"] > 0
                )
                report["checks"]["no_reload"] = (
                    page.evaluate("performance.timeOrigin") == navigation
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
            finally:
                release_model.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        release_model.set()
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            documents.shutdown()
            documents._executor.shutdown(wait=True)
            for model, original_encode in restore:
                model.encode = original_encode
            rag.close()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(
        validate_managed_path(lab / "encoder_midforward_cancel.json", data_root=lab), report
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
    if not args.real_encoder:
        parser.error("This mid-forward rehearsal requires --real-encoder")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, real_encoder=args.real_encoder)


if __name__ == "__main__":
    raise SystemExit(main())
