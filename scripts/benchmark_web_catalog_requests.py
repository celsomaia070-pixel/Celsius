"""Opt-in local Chrome catalog request burst and account-transition rehearsal."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import shutil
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
from scripts.benchmark_web_document_concurrency import http, wait_browser

PROBE = """() => {
  const probe=window.__catalogRequests={requests:[],pending:0,peak:0,events:[]};
  const nativeFetch=window.fetch;
  window.fetch=function(input,...args) {
    const url=new URL(typeof input==='string'?input:input.url,location.href);
    if(url.pathname!=='/api/v1/documents')return nativeFetch.call(this,input,...args);
    const entry={start:performance.now()};probe.requests.push(entry);
    args[0]?.signal?.addEventListener('abort',()=>{entry.aborted=true;},{once:true});
    probe.pending++;probe.peak=Math.max(probe.peak,probe.pending);
    return nativeFetch.call(this,input,...args).then(response=>{
      entry.status=response.status;
      const json=response.json.bind(response);
      response.json=()=>json().catch(error=>{entry.bodyError=error.name;throw error;})
        .finally(()=>{entry.bodyFinish=performance.now();});
      return response;
    }).catch(error=>{entry.error=error.name;throw error;}).finally(()=>{
      entry.finish=performance.now();probe.pending--;
    });
  };
  const NativeSocket=window.WebSocket;
  window.WebSocket=class extends NativeSocket {
    constructor(...args){super(...args);this.addEventListener('message',event=>{
      try{probe.events.push(JSON.parse(event.data));}catch(_){}
    });}
  };
}"""


def run(lab: Path, *, assets: Path | None = None, body_timeout: bool = False) -> int:
    report = {
        "synthetic_only": True,
        "scope": "catalog metadata, controlled read delay, real Chrome/HTTP/WebSocket; no inference",
        "initial_entries": 1000,
        "burst_size": 20,
        "controlled_hold_seconds": 2,
        "checks": {},
        "javascript_errors": [],
        "phases": {},
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    import core.settings as registry
    import core.web_api.app as web_app
    from core.rag_isolation import rag_db_path, trusted_chunk_metadata
    from core.resource_access import SYSTEM, bind_principal, current_principal, principal_for_user
    from core.vector_store import LocalVectorCollection
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port

    if assets:
        target = lab / "candidate_assets"
        target.mkdir()
        for source in web_app.STATIC_DIR.iterdir():
            if source.is_file():
                shutil.copy2(source, target / source.name)
        for name in ("app.js", "index.html"):
            shutil.copy2(assets / name, target / name)
        web_app.STATIC_DIR = target
    cfg = config(lab / "instance")
    cfg.voice.enabled = cfg.decision.enabled = cfg.memory.auto_extract_facts = False
    registry._settings = cfg
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    if body_timeout:
        from starlette.responses import StreamingResponse

        @server.app.middleware("http")
        async def delayed_json_body(request, call_next):
            response = await call_next(request)
            if (
                request.headers.get("X-Celsius-Rehearsal-Body") != "1"
                or response.status_code != 200
            ):
                return response
            payload = b"".join([chunk async for chunk in response.body_iterator])

            async def stream():
                yield payload[:1]
                await asyncio.sleep(1)
                yield payload[1:]

            return StreamingResponse(
                stream(), status_code=response.status_code, headers=dict(response.headers)
            )

    documents = server.app.state.document_service
    original = documents.list_documents
    held, release, entered = threading.Event(), threading.Event(), threading.Event()
    counter_lock = threading.Lock()
    counters = {"calls": 0, "active": 0, "peak": 0}
    timers = []
    owner = ""

    def gated_list():
        result = original()
        if held.is_set() and current_principal().id == owner:
            stats = counters
            with counter_lock:
                stats["calls"] += 1
                stats["active"] += 1
                stats["peak"] = max(stats["peak"], stats["active"])
            entered.set()
            try:
                assert release.wait(12), "Synthetic catalog gate was not released"
            finally:
                with counter_lock:
                    stats["active"] -= 1
        return result

    try:
        assert server.start(timeout=25)
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking"],
            )
            try:
                pages = []
                for label in ("alpha", "beta"):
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
                    if label == "alpha":
                        page.locator("#show-register").click()
                        page.locator("#register-name").fill("Responsavel Ficticio Alpha")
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
                        "()=>window.__catalogRequests.events.some(e=>e.type==='system.connected')",
                    )
                    pages.append(page)
                    if label == "alpha":
                        assert (
                            http(
                                page,
                                "POST",
                                "/auth/register",
                                {
                                    "email": "beta@example.test",
                                    "password": "Synthetic-password-2026!",
                                },
                            )["status"]
                            == 201
                        )
                alpha, beta = pages
                owner = http(alpha, "GET", "/auth/me")["body"]["id"]
                beta_id = http(beta, "GET", "/auth/me")["body"]["id"]
                user = server.app.state.user_service.get_user(owner)
                collection = LocalVectorCollection(rag_db_path(cfg.data_dir, owner))

                def add_rows(start, count):
                    texts = [
                        f"FATO_FICTICIO_CATALOGO_{index:05d}"
                        for index in range(start, start + count)
                    ]
                    with bind_principal(principal_for_user(user)):
                        collection.add(
                            ids=[f"row-{index}" for index in range(start, start + count)],
                            documents=texts,
                            embeddings=[[1.0, 0.0] for _ in texts],
                            metadatas=[
                                trusted_chunk_metadata(
                                    owner=owner,
                                    doc_name=f"documento_{index:05d}.txt",
                                    text=text,
                                    chunk=text,
                                    chunk_index=0,
                                    untrusted_metadata=None,
                                )
                                for index, text in enumerate(texts, start)
                            ],
                        )

                add_rows(0, 1000)
                alpha.locator("#home-files").click()
                wait_browser(
                    alpha,
                    "()=>document.querySelector('#documents-total').textContent==='1000'&&window.__catalogRequests.pending===0&&!state.documentLoad",
                )
                navigation = alpha.evaluate("performance.timeOrigin")
                documents.list_documents = gated_list
                for index, phase in enumerate(("manual", "events"), start=1):
                    counters = {"calls": 0, "active": 0, "peak": 0}
                    entered.clear()
                    release.clear()
                    held.set()
                    from_request = alpha.evaluate("window.__catalogRequests.requests.length")
                    alpha.evaluate("window.__catalogRequests.peak=0")
                    alpha.locator("#documents-refresh").click()
                    deadline = time.monotonic() + 4
                    while not entered.is_set() and time.monotonic() < deadline:
                        alpha.wait_for_timeout(20)
                    assert entered.is_set(), "The held snapshot was not entered"
                    if phase == "manual":
                        alpha.evaluate(
                            "()=>{for(let i=0;i<19;i++)document.querySelector('#documents-refresh').click();}"
                        )
                    else:
                        with bind_principal(principal_for_user(user)):
                            for _ in range(19):
                                server.app.state.event_hub.publish(
                                    "documents.changed", {"nonce": "catalog-burst"}
                                )
                        wait_browser(
                            alpha,
                            "()=>window.__catalogRequests.events.filter(e=>e.type==='documents.changed'&&e.payload?.nonce==='catalog-burst').length===19",
                        )
                    add_rows(999 + index, 1)
                    timer = threading.Timer(2, release.set)
                    timers.append(timer)
                    timer.start()
                    other = http(beta, "GET", "/documents")
                    same = http(alpha, "GET", "/health")
                    wait_browser(
                        alpha,
                        "n=>document.querySelector('#documents-total').textContent===String(n)&&window.__catalogRequests.pending===0&&!state.documentLoad",
                        argument=1000 + index,
                        timeout=20,
                    )
                    timer.join(timeout=1)
                    requests = alpha.evaluate(
                        "n=>window.__catalogRequests.requests.slice(n)", from_request
                    )
                    data = {
                        "browser_catalog_requests": len(requests),
                        "browser_peak_pending": alpha.evaluate("window.__catalogRequests.peak"),
                        "server_read_calls": counters["calls"],
                        "server_peak_reads": counters["peak"],
                        "same_browser_health_ms": same["ms"],
                        "other_account_catalog_ms": other["ms"],
                    }
                    report["phases"][phase] = data
                    report["checks"][phase + "_requests_coalesced"] = (
                        data["browser_catalog_requests"] <= 2 and data["browser_peak_pending"] == 1
                    )
                    report["checks"][phase + "_same_browser_http_available"] = (
                        same["status"] == 200 and same["ms"] < 500
                    )
                    report["checks"][phase + "_other_account_isolated"] = (
                        other["status"] == 200 and other["body"]["items"] == []
                    )
                    report["checks"][phase + "_queued_snapshot_is_current"] = alpha.locator(
                        "#documents-total"
                    ).inner_text() == str(1000 + index)
                    held.clear()
                report["checks"]["private_event_absent_from_beta"] = beta.evaluate(
                    "!window.__catalogRequests.events.some(e=>e.payload?.nonce==='catalog-burst')"
                )
                report["checks"]["no_reload_before_account_change"] = (
                    alpha.evaluate("performance.timeOrigin") == navigation
                )

                if body_timeout:
                    from_request = alpha.evaluate("window.__catalogRequests.requests.length")
                    previous_ids = alpha.evaluate(
                        "JSON.stringify(state.documentItems.map(item=>item.id))"
                    )
                    alpha.route(
                        server.url + "/api/v1/documents",
                        lambda route: route.continue_(
                            headers={**route.request.headers, "X-Celsius-Rehearsal-Body": "1"}
                        ),
                    )
                    alpha.evaluate("""()=>{
                      window.__catalogNativeTimeout=window.setTimeout;
                      window.setTimeout=function(fn,ms,...args){
                        return window.__catalogNativeTimeout(fn,ms===30000?200:ms,...args);
                      };
                    }""")
                    try:
                        alpha.locator("#documents-refresh").click()
                        wait_browser(
                            alpha,
                            "n=>window.__catalogRequests.requests[n]?.bodyFinish!==undefined&&!state.documentLoad",
                            argument=from_request,
                        )
                        body = alpha.evaluate(
                            "n=>window.__catalogRequests.requests[n]", from_request
                        )
                        report["body_timeout"] = {
                            "configured_timeout_ms": 30000,
                            "accelerated_browser_test_timeout_ms": 200,
                            "controlled_body_delay_ms": 1000,
                            "request": body,
                        }
                        report["checks"]["body_timeout_is_after_successful_headers"] = (
                            body.get("status") == 200
                            and body.get("bodyError") == "AbortError"
                            and body.get("aborted") is True
                        )
                        report["checks"]["body_timeout_preserves_previous_catalog"] = (
                            alpha.evaluate(
                                "ids=>JSON.stringify(state.documentItems.map(item=>item.id))===ids",
                                previous_ids,
                            )
                        )
                        report["checks"]["body_timeout_informs_user"] = alpha.evaluate(
                            "document.body.textContent.includes('a consulta demorou além do limite')"
                        )
                    finally:
                        alpha.unroute(server.url + "/api/v1/documents")
                        alpha.evaluate("window.setTimeout=window.__catalogNativeTimeout")

                counters = {"calls": 0, "active": 0, "peak": 0}
                release.clear()
                entered.clear()
                held.set()
                from_request = alpha.evaluate("window.__catalogRequests.requests.length")
                alpha.locator("#documents-refresh").click()
                deadline = time.monotonic() + 4
                while not entered.is_set() and time.monotonic() < deadline:
                    alpha.wait_for_timeout(20)
                assert entered.is_set()
                alpha.locator("#user-avatar-btn").click()
                alpha.locator("#user-logout-btn").click()
                alpha.locator("#login-screen").wait_for(state="visible", timeout=10000)
                alpha.locator("#login-email").fill("beta@example.test")
                alpha.locator("#login-password").fill("Synthetic-password-2026!")
                alpha.locator("#login-form button[type=submit]").click()
                alpha.locator("#app-shell").wait_for(state="visible", timeout=10000)
                report["checks"]["new_account_can_load_before_old_read_finishes"] = (
                    http(alpha, "GET", "/auth/me")["body"]["id"] == beta_id
                )
                release.set()
                wait_browser(alpha, "()=>window.__catalogRequests.pending===0&&!state.documentLoad")
                pending = alpha.evaluate(
                    "n=>window.__catalogRequests.requests.slice(n)", from_request
                )
                report["checks"]["old_account_fetch_aborted_on_logout"] = bool(
                    pending and pending[0].get("error") == "AbortError"
                )
                report["checks"]["old_catalog_not_rendered_for_new_account"] = alpha.evaluate(
                    "()=>state.documentItems.length===0&&state.currentUser?.id!==null"
                )
                report["checks"]["no_rag_model_initialized"] = documents._rag_service is None
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                alpha.screenshot(path=str(lab / "account_change.png"))
            finally:
                release.set()
                with contextlib.suppress(Exception):
                    alpha.screenshot(path=str(lab / "last_state.png"))
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:500]}
    finally:
        held.clear()
        release.set()
        for timer in timers:
            timer.cancel()
        server.stop(timeout=10)
        documents.list_documents = original
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            documents.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "catalog_requests.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--assets-dir")
    parser.add_argument("--body-timeout", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not args.run or not any(
        lab.is_relative_to(ROOT / part) and lab != ROOT / part for part in ("output", ".tmp")
    ):
        parser.error("Use --run and a new folder beneath output/ or .tmp/")
    assets = (ROOT / args.assets_dir).resolve() if args.assets_dir else None
    if assets is not None and not assets.is_relative_to(ROOT / ".tmp"):
        parser.error("Candidate assets must remain beneath .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, assets=assets, body_timeout=args.body_timeout)


if __name__ == "__main__":
    raise SystemExit(main())
