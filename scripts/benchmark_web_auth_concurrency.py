"""Opt-in local Chrome rehearsal of session storage contention with fictional accounts."""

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
from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser


def run(lab: Path) -> int:
    report = {
        "synthetic_only": True,
        "real_chrome_http_websocket": True,
        "inference_or_document_ingestion": False,
        "controlled_auth_storage_hold_seconds": 2,
        "checks": {},
        "javascript_errors": [],
    }
    offline_controls(report)
    from playwright.sync_api import sync_playwright
    from PySide6.QtWidgets import QApplication

    from core.resource_access import SYSTEM, bind_principal, principal_for_user
    from core.web_api.server import LocalWebApiServer
    from scripts.piloto_comercial_chrome_e2e import available_port

    cfg = config(lab / "instance")
    cfg.voice.enabled = False
    cfg.decision.enabled = False
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    service = server.app.state.user_service
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(2, release.set)
    original = service._save_tokens
    try:
        report["stage"] = "starting_server"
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
                    report["stage"] = f"opening_{label}_session"
                    context = browser.new_context(viewport={"width": 1365, "height": 900})
                    context.route(
                        "**/*",
                        lambda route: (
                            route.continue_()
                            if urlparse(route.request.url).hostname in {"127.0.0.1", "localhost"}
                            else route.abort()
                        ),
                    )
                    context.add_init_script(
                        "(" + PROBE + ")();"
                        "const AuthSocket=window.WebSocket;"
                        "window.WebSocket=class extends AuthSocket {constructor(...args){"
                        "super(...args);window.__authSocket=this;}};"
                    )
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
                        page, "()=>window.__concurrency.events.some(e=>e.type==='system.connected')"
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
                report["stage"] = "checking_account_identities"
                alpha_id = http(alpha, "GET", "/auth/me")["body"]["id"]
                beta_id = http(beta, "GET", "/auth/me")["body"]["id"]
                started_navigation = beta.evaluate("performance.timeOrigin")

                def gated_save():
                    with service._lock:
                        entered.set()
                        timer.start()
                        assert release.wait(5)
                        return original()

                service._save_tokens = gated_save
                report["stage"] = "starting_held_login"
                alpha.evaluate("""()=>{window.__authResult=null;
                    fetch('/api/v1/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},
                    body:JSON.stringify({email:'alpha@example.test',password:'Synthetic-password-2026!'})})
                    .then(async r=>window.__authResult={status:r.status,body:await r.json()});} """)
                deadline = time.perf_counter() + 3
                while not entered.is_set() and time.perf_counter() < deadline:
                    alpha.wait_for_timeout(20)
                if not entered.is_set():
                    report["login_http_status"] = alpha.evaluate(
                        "window.__authResult?.status??null"
                    )
                    raise RuntimeError("The synthetic login did not enter the storage gate")
                report["stage"] = "probing_independent_http"
                beta.evaluate("""()=>{window.__betaHistory=null;
                    window.__authSocket.send(JSON.stringify({type:'ping',payload:{authHold:1}}));
                    fetch('/api/v1/chat/conversations')
                    .then(async r=>window.__betaHistory={status:r.status,body:await r.json()});} """)
                observer = pw.request.new_context(base_url=server.url)
                try:
                    started = time.perf_counter()
                    health = observer.get("/api/v1/health", timeout=6000)
                    report["anonymous_health_ms"] = round((time.perf_counter() - started) * 1000, 3)
                    report["checks"]["anonymous_http_available_during_auth_lock"] = (
                        health.status == 200 and not release.is_set()
                    )
                finally:
                    release.set()
                    observer.dispose()
                wait_browser(alpha, "()=>window.__authResult!==null")
                report["stage"] = "checking_recovered_sessions"
                wait_browser(
                    beta,
                    "()=>window.__betaHistory!==null&&window.__concurrency.events.some(e=>e.type==='pong'&&e.payload?.authHold===1)",
                )
                report["checks"]["login_completed_after_storage_release"] = alpha.evaluate(
                    "window.__authResult.status===200"
                )
                report["checks"]["authenticated_history_waited_and_completed"] = beta.evaluate(
                    "window.__betaHistory.status===200"
                )
                report["checks"]["beta_identity_preserved"] = (
                    http(beta, "GET", "/auth/me")["body"]["id"] == beta_id
                )
                report["checks"]["alpha_identity_preserved"] = (
                    http(alpha, "GET", "/auth/me")["body"]["id"] == alpha_id
                )
                report["checks"]["beta_page_did_not_reload"] = (
                    beta.evaluate("performance.timeOrigin") == started_navigation
                )
                report["checks"]["websocket_pong_after_release"] = True
                user = service.get_user(alpha_id)
                with bind_principal(principal_for_user(user)):
                    server.app.state.event_hub.publish("test.auth.private", {"fictional": True})
                wait_browser(
                    alpha, "()=>window.__concurrency.events.some(e=>e.type==='test.auth.private')"
                )
                beta.wait_for_timeout(200)
                report["checks"]["private_event_absent_from_beta"] = beta.evaluate(
                    "!window.__concurrency.events.some(e=>e.type==='test.auth.private')"
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                report["stage"] = "completed"
            finally:
                release.set()
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        release.set()
        timer.cancel()
        if timer.ident is not None:
            timer.join(2)
        service._save_tokens = original
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            server.app.state.document_service.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "auth_browser.json", data_root=lab), report)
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
