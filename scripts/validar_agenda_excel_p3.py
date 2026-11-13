"""P3 real Chrome: authorized agenda -> XLSX download with actual stored events.

Use only a previously generated qa-chat-p2-* fictional-data profile. This
reads existing QA agenda records and creates derived XLSX output in QA cache.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

import core.settings as registry
from core.web_api.server import LocalWebApiServer
from scripts.benchmark_enterprise_firetest import offline_controls
from scripts.iniciar_piloto_incremental import available_port, config, profile_path
from scripts.validar_chat_empresarial_p2 import ask


def run(profile: str) -> dict:
    if not profile.startswith("qa-chat-p2-"):
        raise ValueError("P3 only works with isolated qa-chat-p2-* profiles.")
    folder = profile_path(profile)
    if not (folder / "data").is_dir():
        raise ValueError("Run the synthetic-data P2 UI setup first.")
    cfg = config(folder)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    report = {"status": "failed", "steps": {}, "errors": [], "profile": profile}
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
                page.on("pageerror", lambda err: report["errors"].append("JS:" + str(err)[:160]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("chat-p2@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                report["steps"]["login"] = "passed"
                page.locator("#home-tasks").click()
                page.locator("#agenda-list tr").filter(has_text="Reuniao Piloto Chat P2").wait_for(
                    timeout=12000
                )
                report["steps"]["agenda_record_persists"] = "passed"

                denied = ask(page, "gere uma planilha de minha agenda")
                if (
                    denied["status"] != "completed"
                    or ("Sem permissão para acessar AGENDA" not in denied["reply"])
                    or denied["attachments"]
                ):
                    raise AssertionError(f"Denied export not safe: {denied['reply'][:170]}")
                if denied["model_state"] != "not_used":
                    raise AssertionError("Denial must not run the model")
                report["steps"]["export_without_authorization_denied"] = "passed"

                granted = ask(page, "acesse agenda e gere uma planilha de minha agenda")
                if granted["status"] != "completed":
                    raise AssertionError(
                        f"Export not completed: {granted['status']}; {granted.get('error')}"
                    )
                if granted["model_state"] != "not_used":
                    raise AssertionError(f"Export loaded LLM: {granted['model_state']}")
                if "agenda-celsius.xlsx" not in granted["reply"]:
                    raise AssertionError(f"No real download announced: {granted['reply'][:240]}")
                attachments = granted["attachments"]
                if len(attachments) != 1 or attachments[0]["name"] != "agenda-celsius.xlsx":
                    raise AssertionError(f"Missing real attached workbook: {attachments}")
                report["steps"]["xlsx_attached_in_chat"] = "passed"
                attachment_id = attachments[0]["id"]
                page.wait_for_function(
                    "(value)=>(document.querySelector('#messages')?.textContent||'').includes(value)",
                    arg="agenda-celsius.xlsx",
                    timeout=15000,
                )
                report["steps"]["download_visible_in_chat"] = "passed"

                token = page.evaluate("state.authToken || ''")
                fetched = page.request.get(
                    server.url + "/api/v1/chat/attachments/" + attachment_id,
                    headers={"Authorization": "Bearer " + token},
                )
                if fetched.status != 200:
                    raise AssertionError(f"Download returned HTTP {fetched.status}")
                book = load_workbook(io.BytesIO(fetched.body()), data_only=True)
                sheet = book.active
                titles = [sheet.cell(row, 1).value for row in range(2, sheet.max_row + 1)]
                if "Reuniao Piloto Chat P2" not in titles:
                    raise AssertionError(f"XLSX does not contain agenda data: {titles[:5]}")
                report["steps"]["real_xlsx_contents"] = "passed"
                report["exported_rows"] = sheet.max_row - 1
            finally:
                browser.close()
    except Exception as exc:
        report["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:200])
    finally:
        server.stop(timeout=10)
    report["status"] = "pass" if len(report["steps"]) == 6 and not report["errors"] else "failed"
    report["timestamp"] = datetime.now().isoformat()
    (folder / "p3_xlsx_e2e_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    result = run(args.profile)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    raise SystemExit(0 if result["status"] == "pass" else 1)
