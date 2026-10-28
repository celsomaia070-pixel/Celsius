"""Opt-in Chrome/HTTP concurrency rehearsal with real local GGUF and document embeddings."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import (
    Resources,
    config,
    create_pdf,
    offline_controls,
    stats,
)

PROBE = """() => {
  const probe = window.__concurrency = {events: [], health: [], ticks: [], last: performance.now()};
  const NativeWebSocket = window.WebSocket;
  window.WebSocket = class extends NativeWebSocket {
    constructor(...args) {
      super(...args);
      this.addEventListener('message', event => {
        try { const data = JSON.parse(event.data);
          if (probe.events.length < 6000) probe.events.push({at: performance.now(), ...data});
        } catch (_) {}
      });
    }
  };
  setInterval(() => { const now = performance.now();
    probe.ticks.push(now-probe.last); probe.last=now;
  }, 100);
  setInterval(async () => { const start = performance.now();
    try { const res = await fetch('/api/v1/health', {signal: AbortSignal.timeout(4000)});
      probe.health.push({at:start, ms:performance.now()-start, status:res.status});
    } catch (e) { probe.health.push({at:start, ms:performance.now()-start, status:0, error:e.name}); }
  }, 4000);
}"""


def http(page, method, path, payload=None):
    return page.evaluate(
        """async ({method,path,payload}) => {
          const begin=performance.now();
          const res=await fetch('/api/v1'+path,{method,
            headers:{'Content-Type':'application/json'},
            signal:AbortSignal.timeout(8000),
            body:payload===null?undefined:JSON.stringify(payload)});
          return {status:res.status,body:await res.json(),ms:performance.now()-begin};
        }""",
        {"method": method, "path": path, "payload": payload},
    )


def upload(page, path, *, library=False):
    return page.evaluate(
        """async ({data,name,library}) => {
          const start=performance.now();
          const res=await fetch('/api/v1/'+(library?'documents/upload':'chat/attachments'),{
            method:'POST', headers:{'X-Celsius-Filename':encodeURIComponent(name)},
            body:Uint8Array.from(atob(data), c=>c.charCodeAt(0))});
          return {status:res.status,body:await res.json(),ms:performance.now()-start};
        }""",
        {
            "data": base64.b64encode(path.read_bytes()).decode(),
            "name": path.name,
            "library": library,
        },
    )


def wait_browser(page, expression, *, argument=None, timeout=15):
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        if page.evaluate(expression, argument):
            return
        page.wait_for_timeout(150)
    raise TimeoutError("Browser condition did not become true within its bounded wait")


def submit_ui(page, prompt, attachment=None):
    wait_browser(page, "() => !state.busy && !state.sendPending")
    if attachment:
        page.locator("#file-input").set_input_files(str(attachment))
    page.locator("#message-input").fill(prompt)
    started = time.perf_counter()
    with page.expect_response(
        lambda res: res.url.endswith("/api/v1/chat/messages") and res.request.method == "POST",
        timeout=25000,
    ) as accepted:
        page.locator("#send-button").click()
    response = accepted.value
    if response.status != 202:
        raise RuntimeError(f"UI submission refused: {response.status} {response.text()[:180]}")
    return {**response.json()["job"], "submit_ack_ms": (time.perf_counter() - started) * 1000}


def wait_job(page, initial, *, timeout=180):
    start = time.perf_counter()
    while time.perf_counter() - start < timeout:
        result = http(page, "GET", "/chat/jobs/" + initial["id"])
        if result["status"] == 429:
            page.wait_for_timeout(4000)
            continue
        if result["status"] != 200:
            raise RuntimeError(f"Job polling refused: {result['status']}")
        current = result["body"]["job"]
        if current["status"] in {"completed", "failed", "cancelled"}:
            return current
        page.wait_for_timeout(1800)
    raise TimeoutError("Chat exceeded the bounded rehearsal window")


def cancel_ui(page, job):
    start = time.perf_counter()
    with page.expect_response(
        lambda res: res.url.endswith("/chat/jobs/" + job["id"] + "/cancel"), timeout=20000
    ) as response:
        page.locator("#send-button").click()
    acknowledgement = response.value
    ack_ms = (time.perf_counter() - start) * 1000
    final = wait_job(page, job, timeout=90)
    wait_browser(page, "() => !state.busy", timeout=10)
    return {
        "ack_status": acknowledgement.status,
        "ack_ms": round(ack_ms, 3),
        "terminal_ms": round((time.perf_counter() - start) * 1000, 3),
        "terminal_status": final["status"],
        "timings": final.get("timings", {}),
    }


def run(lab):
    report = {
        "stage": "web_document_concurrency",
        "synthetic_only": True,
        "real_model_and_encoder": True,
        "not_a_production_sla": True,
        "checks": {},
        "phases": [],
        "errors": [],
    }
    offline_controls(report)

    def save(phase):
        report["phases"].append(
            {"phase": phase, "elapsed_s": round(time.perf_counter() - started, 3)}
        )
        atomic_write_json(validate_managed_path(lab / "concurrency.json", data_root=lab), report)
        print(json.dumps({"phase": phase, "checks": report["checks"]}), flush=True)

    started = time.perf_counter()
    import torch
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    import core.settings as registry
    from core.llama_cpp import get_multi_model_manager
    from core.resource_access import SYSTEM, bind_principal
    from core.settings import get_settings
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port
    from scripts.piloto_comercial_model_real_e2e import make_pdf

    installed = get_settings()
    params = {
        name: getattr(installed.model, name)
        for name in ("llm_model", "num_ctx", "num_predict", "n_gpu_layers", "n_threads", "n_batch")
    }
    cfg = config(lab / "instance", params)
    cfg.decision.enabled = False
    cfg.memory.auto_extract_facts = False
    cfg.model.embedding_model = installed.embedding_model
    cfg.model.enabled_llm_model_ids = [cfg.llm_model]
    registry._settings = cfg
    torch.set_num_threads(4)
    report["configuration"] = {
        **params,
        "embedding_model": cfg.embedding_model,
        "encoder_cpu_threads": torch.get_num_threads(),
        "experimental_cache": False,
        "fixture_decision_enabled": False,
        "fixture_memory_learning": False,
    }
    report["checks"]["local_model_available"] = cfg.get_model_path(cfg.llm_model).is_file()
    if not report["checks"]["local_model_available"]:
        raise FileNotFoundError("Configured local GGUF missing; downloads are disabled")
    fixtures = lab / "fixtures"
    fixtures.mkdir()
    library_pdf = fixtures / "manual_empresa_alpha_12_paginas.pdf"
    markers = create_pdf(library_pdf, 12, company=731)
    private_pdf = fixtures / "contrato_alpha_privado.pdf"
    make_pdf(private_pdf)
    report["fixtures"] = {
        "library_source_pages": 12,
        "library_bytes": library_pdf.stat().st_size,
        "library_sha256": hashlib.sha256(library_pdf.read_bytes()).hexdigest(),
        "markers": markers,
    }
    monitor = Resources().start()
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    browsers = []
    try:
        if not server.start(timeout=30):
            raise RuntimeError("Local server did not start")
        report["qt_application_created"] = QApplication.instance() is not None
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            browsers.append(browser)
            pages = []
            for label in ("alpha", "beta"):
                context = browser.new_context(
                    viewport={"width": 1365, "height": 900}, locale="pt-BR"
                )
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
                page.on("pageerror", lambda exc: report["errors"].append(str(exc)[:180]))
                page.goto(server.url + "/app", wait_until="domcontentloaded")
                if label == "alpha":
                    page.locator("#show-register").click()
                    page.locator("#register-name").fill("Operador Alpha Ficticio")
                    page.locator("#register-email").fill("alpha@example.test")
                    page.locator("#register-password").fill("Synthetic-password-2026!")
                    page.locator("#register-form button[type=submit]").click()
                else:
                    page.locator("#login-email").fill("beta@example.test")
                    page.locator("#login-password").fill("Synthetic-password-2026!")
                    page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                wait_browser(
                    page, "() => window.__concurrency.events.some(e=>e.type==='system.connected')"
                )
                pages.append(page)
                if label == "alpha":
                    beta = http(
                        page,
                        "POST",
                        "/auth/register",
                        {
                            "email": "beta@example.test",
                            "password": "Synthetic-password-2026!",
                            "display_name": "Operador Beta Ficticio",
                        },
                    )
                    assert beta["status"] == 201, beta
                    rights = http(
                        page,
                        "PUT",
                        "/auth/users/" + beta["body"]["id"],
                        {"module_permissions": {"knowledge": []}},
                    )
                    assert rights["status"] == 200, rights
            alpha, beta = pages
            save("two_independent_browser_sessions")
            cold = submit_ui(alpha, "Diga apenas: preparação local concluída.")
            cold_final = wait_job(alpha, cold)
            report["cold_control"] = {
                "status": cold_final["status"],
                "timings": cold_final["timings"],
            }
            save("real_gguf_control_finished")
            document_started = time.perf_counter()
            for page in pages:
                page.evaluate("window.__concurrency.indexStarted=performance.now()")
            uploaded = upload(alpha, library_pdf, library=True)
            assert uploaded["status"] == 202, uploaded
            document_job = uploaded["body"]["job"]
            report["document_submit_ack_ms"] = round(uploaded["ms"], 3)
            save("real_pdf_indexing_submitted")
            alpha_job = submit_ui(
                alpha,
                "Resuma o PDF anexado em até 120 palavras. Informe o prazo de atendimento e a quantidade inicial.",
                private_pdf,
            )
            report["document_chat_submit_ack_ms"] = round(alpha_job["submit_ack_ms"], 3)
            beta_fast = submit_ui(beta, "Quem é você?")
            beta_fast_final = wait_job(beta, beta_fast, timeout=45)
            report["checks"]["other_account_fast_chat_during_indexing"] = (
                beta_fast_final["status"] == "completed"
            )
            denied = {
                "chat_job": http(beta, "GET", "/chat/jobs/" + alpha_job["id"])["status"],
                "conversation": http(
                    beta, "GET", "/chat/conversations/" + alpha_job["conversation_id"]
                )["status"],
                "cancel_foreign_job": http(
                    beta, "POST", "/chat/jobs/" + alpha_job["id"] + "/cancel"
                )["status"],
                "knowledge_without_permission": http(
                    beta, "GET", "/documents/jobs/" + document_job["id"]
                )["status"],
            }
            report["cross_account_http"] = denied
            report["checks"]["cross_account_http_denied"] = denied == {
                "chat_job": 404,
                "conversation": 404,
                "cancel_foreign_job": 404,
                "knowledge_without_permission": 403,
            }
            beta_queued = submit_ui(beta, "Explique em detalhes o documento anexado.", private_pdf)
            report["beta_job_accepted_status"] = beta_queued["status"]
            report["beta_cancel"] = cancel_ui(beta, beta_queued)
            report["checks"]["beta_cancel_terminal"] = (
                report["beta_cancel"]["terminal_status"] == "cancelled"
            )
            save("parallel_session_and_queued_cancel_measured")
            summary = wait_job(alpha, alpha_job, timeout=240)
            report["document_summary"] = {
                "status": summary["status"],
                "response": summary["response"],
                "timings": summary["timings"],
            }
            report["checks"]["summary_facts_correct"] = (
                summary["status"] == "completed"
                and "3 dias" in summary["response"]
                and "12" in summary["response"]
            )
            save("real_pdf_summary_finished")
            long_job = submit_ui(
                alpha,
                "Produza uma análise longa do PDF anexado, com 60 tópicos numerados e exemplos para cada tópico. Desenvolva detalhadamente cada tópico.",
                private_pdf,
            )
            report["long_analysis_job"] = {
                "id": long_job["id"],
                "accepted_status": long_job["status"],
                "submit_ack_ms": round(long_job["submit_ack_ms"], 3),
            }
            save("long_analysis_submitted")
            wait_browser(
                alpha,
                "id=>window.__concurrency.events.some(e=>e.type==='chat.chunk'&&e.payload?.job_id===id)",
                argument=long_job["id"],
                timeout=180,
            )
            report["alpha_stream_cancel"] = cancel_ui(alpha, long_job)
            report["checks"]["active_inference_cancelled"] = (
                report["alpha_stream_cancel"]["terminal_status"] == "cancelled"
            )
            save("visible_stream_and_active_cancel_measured")
            while time.perf_counter() - document_started < 420:
                status = http(alpha, "GET", "/documents/jobs/" + document_job["id"])
                if status["status"] == 200 and status["body"]["job"]["status"] in {
                    "completed",
                    "failed",
                }:
                    report["document_index_job"] = status["body"]["job"]
                    break
                alpha.wait_for_timeout(5000)
            report["document_index_elapsed_s"] = round(time.perf_counter() - document_started, 3)
            for page in pages:
                page.evaluate("window.__concurrency.indexEnded=performance.now()")
            listing = http(alpha, "GET", "/documents")
            report["indexed_documents"] = listing["body"].get("items", [])
            report["checks"]["real_index_completed"] = (
                report.get("document_index_job", {}).get("status") == "completed"
            )
            recovery = submit_ui(beta, "Diga apenas: operação Beta recuperada.")
            report["checks"]["model_queue_recovers"] = (
                wait_job(beta, recovery)["status"] == "completed"
            )
            for label, page, own, foreign in (
                ("alpha", alpha, alpha_job, [beta_fast, beta_queued, recovery]),
                ("beta", beta, beta_fast, [cold, alpha_job, long_job]),
            ):
                probe = page.evaluate("window.__concurrency")
                report[label + "_health"] = stats(
                    [h["ms"] for h in probe["health"] if h["status"] == 200]
                )
                report[label + "_health"]["errors"] = sum(
                    h["status"] != 200 for h in probe["health"]
                )
                report[label + "_ui_heartbeat"] = stats(probe["ticks"])
                report[label + "_health_during_index"] = stats(
                    [
                        h["ms"]
                        for h in probe["health"]
                        if h["status"] == 200
                        and probe["indexStarted"] <= h["at"] <= probe["indexEnded"]
                    ]
                )
                report["checks"][label + "_own_stream_received"] = any(
                    e["type"] == "chat.chunk" and e.get("payload", {}).get("job_id") == own["id"]
                    for e in probe["events"]
                )
                forbidden_ids = {
                    value for job in foreign for value in (job["id"], job["conversation_id"])
                }
                report["checks"][label + "_foreign_stream_absent"] = not any(
                    e.get("payload", {}).get("job_id") in forbidden_ids
                    or e.get("payload", {}).get("conversation_id") in forbidden_ids
                    for e in probe["events"]
                )
                page.screenshot(path=str(lab / (label + "_final.png")))
                if label == "alpha":
                    completions = [
                        event["at"]
                        for event in probe["events"]
                        if event["type"] == "documents.job"
                        and event.get("payload", {}).get("job", {}).get("id") == document_job["id"]
                        and event["payload"]["job"]["status"] == "completed"
                    ]
                    report["index_browser_observed_seconds"] = (
                        round((min(completions) - probe["indexStarted"]) / 1000, 3)
                        if completions
                        else None
                    )
            report["checks"]["no_javascript_errors"] = not report["errors"]
            report["checks"]["no_qt_application"] = not report["qt_application_created"]
            report["status"] = "measured"
            browser.close()
            browsers.clear()
    except Exception as exc:
        report["status"] = "failed_or_bounded"
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:500]}
        save("bounded_failure")
    finally:
        server.stop(timeout=10)
        library = server.app.state.document_service
        with bind_principal(SYSTEM):
            library._executor.shutdown(wait=True)
            if library._rag_service:
                library._rag_service.close()
            coordinator = server.app.state.chat_coordinator
            coordinator._executor.shutdown(wait=True)
            coordinator._read_executor.shutdown(wait=True)
        manager = get_multi_model_manager()
        manager.main_manager.stop()
        manager.fast_manager.stop()
        report["resources"] = monitor.finish()
        report["total_seconds"] = round(time.perf_counter() - started, 3)
        save("finished")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if not args.run:
        parser.error("Use --run para executar apenas com dados fictícios e modelos já instalados.")
    lab = args.output_dir.resolve()
    if not any(lab.is_relative_to(ROOT / name) for name in ("output", ".tmp")):
        parser.error("Use uma pasta nova em output/ ou .tmp/.")
    lab.mkdir(parents=True, exist_ok=False)
    report = run(lab)
    return 0 if report.get("status") == "measured" and all(report["checks"].values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
