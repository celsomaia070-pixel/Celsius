"""Opt-in local Chrome rehearsal of event capacity, owner scope and slot reuse."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, offline_controls, stats
from scripts.benchmark_web_document_concurrency import PROBE, http, wait_browser

OPEN_STREAMS = """count=>{
  const probe=window.__capacity ||= {sockets:[],rows:[]};
  for(let i=0;i<count;i++){
    const row={id:probe.rows.length,status:'pending',messages:[],close_code:null};
    const socket=new WebSocket(`ws://${location.host}/api/v1/events`);
    probe.rows.push(row);probe.sockets.push(socket);
    socket.addEventListener('message',event=>{
      const message=JSON.parse(event.data);row.messages.push(message);
      if(message.type==='system.connected')row.status='connected';
    });
    socket.addEventListener('close',event=>{
      row.close_code=event.code;
      if(row.status==='pending')row.status='rejected';
    });
    socket.addEventListener('error',()=>{});
  }
}"""


def run(lab: Path, count: int) -> int:
    report = {
        "synthetic_only": True,
        "extra_connections_requested": count,
        "inference_or_document_ingestion": False,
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
    hub = server.app.state.event_hub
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
                    context = browser.new_context()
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
                        page.locator("#register-name").fill("Operador Ficticio Alpha")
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
                alpha_id = http(alpha, "GET", "/auth/me")["body"]["id"]
                baseline = hub.subscriber_count
                report["baseline_subscribers"] = baseline
                report["configured_limit_unchanged"] = hub.max_subscribers
                alpha.evaluate(OPEN_STREAMS, count // 2)
                beta.evaluate(OPEN_STREAMS, count - count // 2)
                for page in pages:
                    wait_browser(page, "()=>window.__capacity.rows.every(r=>r.status!=='pending')")
                report["subscribers_at_capacity"] = hub.subscriber_count
                rows = [page.evaluate("window.__capacity.rows") for page in pages]
                flat = [row for group in rows for row in group]
                accepted = sum(row["status"] == "connected" for row in flat)
                rejected = sum(row["status"] == "rejected" for row in flat)
                report["extra_admitted"] = accepted
                report["extra_refused"] = rejected
                report["refusal_close_codes"] = [
                    row["close_code"] for row in flat if row["status"] == "rejected"
                ]
                report["checks"]["existing_limit_enforced"] = (
                    accepted + baseline == hub.max_subscribers and rejected == count - accepted
                )
                report["checks"]["no_extra_subscription_leaked"] = (
                    hub.subscriber_count == hub.max_subscribers
                )
                report["checks"]["refusals_observed_without_success_frame"] = all(
                    row["messages"] == [] and row["close_code"] in {1006, 1013}
                    for row in flat
                    if row["status"] == "rejected"
                )
                observer = pw.request.new_context(base_url=server.url)
                try:
                    samples = []
                    statuses = []
                    for _ in range(6):
                        begin = time.perf_counter()
                        response = observer.get("/api/v1/health", timeout=5000)
                        samples.append((time.perf_counter() - begin) * 1000)
                        statuses.append(response.status)
                finally:
                    observer.dispose()
                report["anonymous_health_at_capacity"] = stats(samples)
                report["checks"]["independent_http_available_at_capacity"] = statuses == [200] * 6
                with bind_principal(
                    principal_for_user(server.app.state.user_service.get_user(alpha_id))
                ):
                    hub.publish("test.capacity.private", {"fictional": True})
                wait_browser(
                    alpha,
                    "()=>window.__concurrency.events.some(e=>e.type==='test.capacity.private')",
                )
                for page in pages:
                    page.evaluate("""()=>window.__capacity.sockets.forEach((s,i)=>{
                        if(window.__capacity.rows[i].status==='connected')s.send(JSON.stringify({type:'ping',payload:{capacitySlot:i}}));
                    })""")
                    wait_browser(
                        page,
                        "()=>window.__capacity.rows.every(r=>r.status!=='connected'||r.messages.some(m=>m.type==='pong'&&m.payload?.capacitySlot===r.id))",
                    )
                beta.evaluate(
                    "state.websocket.send(JSON.stringify({type:'ping',payload:{privateBarrier:1}}))"
                )
                wait_browser(
                    beta,
                    "()=>window.__concurrency.events.some(e=>e.type==='pong'&&e.payload?.privateBarrier===1)",
                )
                report["checks"]["all_admitted_streams_answer_ping"] = True
                report["checks"]["private_event_absent_from_other_account"] = beta.evaluate(
                    "!window.__concurrency.events.some(e=>e.type==='test.capacity.private')"
                )
                report["checks"]["private_event_reached_all_admitted_owner_streams"] = (
                    alpha.evaluate(
                        "window.__capacity.rows.every(r=>r.status!=='connected'||r.messages.some(m=>m.type==='test.capacity.private'))"
                    )
                )
                for page in pages:
                    page.evaluate("window.__capacity.sockets.forEach(s=>s.close())")
                deadline = time.perf_counter() + 5
                while hub.subscriber_count != baseline and time.perf_counter() < deadline:
                    alpha.wait_for_timeout(20)
                report["checks"]["closing_extras_releases_all_slots"] = (
                    hub.subscriber_count == baseline
                )
                for page in pages:
                    page.evaluate(OPEN_STREAMS, 1)
                    wait_browser(page, "()=>window.__capacity.rows.at(-1).status==='connected'")
                report["checks"]["slots_reusable_after_refusal_and_close"] = (
                    hub.subscriber_count == baseline + 2
                )
                report["checks"]["both_original_ui_streams_alive"] = all(
                    page.evaluate("state.websocket.readyState===WebSocket.OPEN") for page in pages
                )
                report["checks"]["no_javascript_errors"] = not report["javascript_errors"]
                report["checks"]["no_qt_application"] = QApplication.instance() is None
                for page in pages:
                    page.evaluate("window.__capacity.sockets.forEach(s=>s.close())")
                deadline = time.perf_counter() + 5
                while hub.subscriber_count != baseline and time.perf_counter() < deadline:
                    alpha.wait_for_timeout(20)
                report["checks"]["reused_slots_released"] = hub.subscriber_count == baseline
            finally:
                for page in pages:
                    page.evaluate("state.currentUser=null;state.websocket?.close()")
                deadline = time.perf_counter() + 5
                while pages and hub.subscriber_count > 1 and time.perf_counter() < deadline:
                    pages[0].wait_for_timeout(20)
                browser.close()
    except Exception as exc:
        report["exception"] = {"type": type(exc).__name__, "message": str(exc)[:400]}
    finally:
        server.stop(timeout=10)
        with bind_principal(SYSTEM):
            server.app.state.chat_coordinator.shutdown()
            server.app.state.document_service.shutdown()
    report["passed"] = (
        bool(report["checks"]) and all(report["checks"].values()) and "exception" not in report
    )
    atomic_write_json(validate_managed_path(lab / "event_capacity.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--connections", type=int, default=20)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if (
        not args.run
        or not 16 <= args.connections <= 32
        or not any(
            lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
        )
    ):
        parser.error(
            "Use --run, 16..32 extra connections and a new folder beneath output/ or .tmp/"
        )
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, args.connections)


if __name__ == "__main__":
    raise SystemExit(main())
