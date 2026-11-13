"""P2: real Celsius Web chat reads synthetic agenda and inventory, with denial.

Execute on a fresh qa-chat-p2-* profile only. The test creates fictitious records
with the browser, asks through the actual composer, and checks the job + UI.
This test does not run the language model or write to a customer database.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

import core.settings as registry
from core.web_api.server import LocalWebApiServer
from scripts.benchmark_enterprise_firetest import offline_controls
from scripts.iniciar_piloto_incremental import available_port, config, profile_path


def ask(page, message: str, *, timeout: int = 25) -> dict:
    # The new-chat control in the side panel can be hidden in the home layout.
    # Use the visible Home navigation, which calls resetConversation(), then chat.
    page.locator("#home-start").click()
    page.locator("#home-conversations").click()
    page.locator("#message-input").wait_for(state="visible", timeout=10000)
    page.locator("#message-input").fill(message)
    with page.expect_response(
        lambda response: (
            response.url.endswith("/api/v1/chat/messages") and response.request.method == "POST"
        ),
        timeout=15000,
    ) as submitted:
        page.locator("#send-button").click()
    response = submitted.value
    if response.status != 202:
        return {"submit_status": response.status, "status": "submit_failed"}
    job = response.json()["job"]
    end = time.monotonic() + timeout
    while job["status"] not in ("completed", "failed", "cancelled") and time.monotonic() < end:
        time.sleep(0.2)
        job = page.evaluate(
            """async id => {
              let token = state.authToken || '';
              let res = await fetch('/api/v1/chat/jobs/'+encodeURIComponent(id),
                 {headers:token ? {'Authorization':'Bearer '+token}: {}});
              return res.ok ? (await res.json()).job : {status:'http_'+res.status}
            }""",
            job["id"],
        )
    text = str(job.get("response") or "")
    return {
        "status": job["status"],
        "reply": text,
        "error": job.get("error"),
        "model_state": (job.get("timings") or {}).get("model_state"),
        "attachments": job.get("attachments") or [],
        "conversation_id": job.get("conversation_id"),
        "ui_text": page.locator("#messages").inner_text(),
    }


def run(profile: str) -> dict:
    if not profile.startswith("qa-chat-p2-"):
        raise ValueError("P2 requires a qa-chat-p2-* test-only profile.")
    folder = profile_path(profile)
    if (folder / "data").exists():
        raise ValueError("P2 integration must start from a new fictional-data profile.")
    cfg = config(folder)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    report = {"status": "failed", "steps": {}, "errors": [], "data_profile": str(folder)}
    if not server.start(timeout=30):
        report["errors"].append("server_start")
        return report
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="pt-BR")
                page.on("pageerror", lambda err: report["errors"].append("JS: " + str(err)[:160]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador Ficticio P2")
                page.locator("#register-email").fill("chat-p2@example.test")
                page.locator("#register-password").fill("SenhaFicticia-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                report["steps"]["login"] = "passed"

                page.locator("#home-tasks").click()
                page.locator("#agenda-add").click()
                page.locator("#agenda-title").fill("Reuniao Piloto Chat P2")
                date = (datetime.now() + timedelta(days=5)).replace(hour=15, minute=0)
                page.locator("#agenda-starts-at").fill(date.strftime("%Y-%m-%dT%H:%M"))
                page.locator("#agenda-save").click()
                page.locator("#agenda-dialog").wait_for(state="hidden", timeout=12000)
                page.locator("#agenda-list tr").filter(has_text="Reuniao Piloto Chat P2").wait_for(
                    state="visible", timeout=12000
                )
                report["steps"]["agenda_record_created_in_ui"] = "passed"

                page.locator("#home-tools").click()
                page.locator("#inventory-button").click()
                page.locator("#inventory-view").wait_for(state="visible", timeout=12000)
                page.locator("#inventory-add").click()
                page.locator("#inventory-name").fill("Valvula Ficticia P2")
                page.locator("#inventory-category").fill("Teste")
                page.locator("#inventory-quantity").fill("17")
                page.locator("#inventory-minimum").fill("2")
                page.locator("#inventory-maximum").fill("90")
                page.locator("#inventory-save").click()
                page.locator("#inventory-dialog").wait_for(state="hidden", timeout=12000)
                row = page.locator("#inventory-list tr").filter(has_text="Valvula Ficticia P2")
                row.wait_for(state="visible", timeout=12000)
                assert "17 un." in row.inner_text(), "Stock record quantity wrong"
                report["steps"]["stock_record_created_in_ui"] = "passed"

                cases = (
                    (
                        "agenda_without_access",
                        "liste meus compromissos",
                        "Sem permissão para acessar AGENDA",
                        False,
                    ),
                    (
                        "agenda_with_access",
                        "acesse agenda e liste meus compromissos",
                        "Reuniao Piloto Chat P2",
                        True,
                    ),
                    (
                        "stock_without_access",
                        "liste o estoque",
                        "Sem permissão para acessar ESTOQUE",
                        False,
                    ),
                    (
                        "stock_with_access",
                        "acesse estoque e liste o estoque",
                        "Valvula Ficticia P2",
                        True,
                    ),
                )
                for name, request, expected, granted in cases:
                    answer = ask(page, request)
                    reply = answer["reply"]
                    if answer["status"] != "completed":
                        raise AssertionError(
                            f"{name}: job={answer['status']}, response={reply[:160]}"
                        )
                    if answer["model_state"] != "not_used":
                        raise AssertionError(
                            f"{name}: unexpected model inference: {answer['model_state']}"
                        )
                    if expected.casefold() not in reply.casefold():
                        raise AssertionError(f"{name}: missing expected phrase in {reply[:230]}")
                    if granted and name.startswith("stock") and "17" not in reply:
                        raise AssertionError(f"{name}: missing 17 units")
                    if not granted and (
                        "Reuniao Piloto Chat P2" in reply or "Valvula Ficticia P2" in reply
                    ):
                        raise AssertionError(f"{name}: denied request leaked fictional record")
                    page.wait_for_function(
                        "(value)=> (document.querySelector('#messages')?.textContent||'').toLocaleLowerCase().includes(value)",
                        arg=expected.casefold(),
                        timeout=10000,
                    )
                    report["steps"][name] = "passed"
                    report["steps"][name + "_model_state"] = answer["model_state"] or "unknown"
            finally:
                browser.close()
    except Exception as exc:
        report["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:240])
    finally:
        server.stop(timeout=10)
    checks = [value for key, value in report["steps"].items() if not key.endswith("_model_state")]
    report["status"] = (
        "pass"
        if len(checks) == 7 and all(item == "passed" for item in checks) and not report["errors"]
        else "failed"
    )
    report["timestamp"] = datetime.now().isoformat()
    (folder / "p2_chat_e2e_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    result = run(args.profile)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
