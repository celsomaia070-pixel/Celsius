"""P3 Chrome: estoque autorizado -> planilha Excel real; isolamento entre contas.

Use --profile qa-chat-p2-* já preparado com dados fictícios por
validar_chat_empresarial_p2.py. Somente servidor 127.0.0.1.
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
        raise ValueError("Somente base QA fictícia qa-chat-p2-*.")
    root = profile_path(profile)
    if not (root / "data").is_dir():
        raise ValueError("Primeiro execute validar_chat_empresarial_p2.py.")
    cfg = config(root)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    result = {"status": "failed", "steps": {}, "errors": [], "profile": profile}
    if not server.start(timeout=30):
        result["errors"].append("server_start")
        return result
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            try:
                context = browser.new_context(locale="pt-BR")
                page = context.new_page()
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("chat-p2@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                result["steps"]["original_account_logged_in"] = "passed"

                page.locator("#home-tools").click()
                page.locator("#inventory-button").click()
                row = page.locator("#inventory-list tr").filter(has_text="Valvula Ficticia P2")
                row.wait_for(state="visible", timeout=12000)
                assert "17 un." in row.inner_text()
                result["steps"]["original_stock_visible"] = "passed"

                denied = ask(page, "gere uma planilha do meu estoque")
                assert denied["status"] == "completed", denied
                assert "Sem permissão para acessar ESTOQUE" in denied["reply"], denied
                assert not denied["attachments"]
                assert denied["model_state"] == "not_used"
                result["steps"]["unauthorized_export_denied"] = "passed"

                granted = ask(page, "acesse estoque e gere uma planilha do meu estoque")
                assert granted["status"] == "completed", granted
                assert granted["model_state"] == "not_used", granted
                assert "estoque-celsius.xlsx" in granted["reply"], granted
                assert len(granted["attachments"]) == 1, granted
                file = granted["attachments"][0]
                assert file["name"] == "estoque-celsius.xlsx"
                page.wait_for_function(
                    "(name)=>(document.querySelector('#messages')?.textContent||'').includes(name)",
                    arg="estoque-celsius.xlsx",
                    timeout=15000,
                )
                result["steps"]["xlsx_attached_to_chat"] = "passed"

                owner_token = page.evaluate("state.authToken || ''")
                url = server.url + "/api/v1/chat/attachments/" + file["id"]
                response = page.request.get(url, headers={"Authorization": "Bearer " + owner_token})
                assert response.status == 200, f"Owner download HTTP {response.status}"
                book = load_workbook(io.BytesIO(response.body()), data_only=True)
                sheet = book.active
                stocks = [
                    (sheet.cell(row, 1).value, sheet.cell(row, 3).value)
                    for row in range(2, sheet.max_row + 1)
                ]
                assert ("Valvula Ficticia P2", 17) in stocks, stocks[:10]
                result["steps"]["xlsx_download_and_quantities_verified"] = "passed"
                result["exported_items"] = len(stocks)

                # Additional account registration requires an authenticated admin:
                # never bypass the app's registration policy.
                other_email = f"isolamento-p3-{datetime.now().strftime('%H%M%S%f')}@example.test"
                created = page.request.post(
                    server.url + "/api/v1/auth/register",
                    headers={"Authorization": "Bearer " + owner_token},
                    data={
                        "email": other_email,
                        "display_name": "Outro operador ficticio",
                        "password": "SenhaFicticia-2026!",
                    },
                )
                assert created.status == 201, f"Admin-created account HTTP {created.status}"
                intruder = browser.new_context(locale="pt-BR")
                try:
                    other_page = intruder.new_page()
                    other_page.goto(server.url + "/app", wait_until="domcontentloaded")
                    other_page.locator("#login-email").fill(other_email)
                    other_page.locator("#login-password").fill("SenhaFicticia-2026!")
                    other_page.locator("#login-form button[type=submit]").click()
                    other_page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                    other_token = other_page.evaluate("state.authToken || ''")
                    assert other_token and other_token != owner_token
                    forbidden = other_page.request.get(
                        url, headers={"Authorization": "Bearer " + other_token}
                    )
                    assert forbidden.status == 404, (
                        f"Other account downloaded someone else's XLSX: {forbidden.status}"
                    )
                    result["steps"]["other_account_download_denied"] = "passed"
                finally:
                    intruder.close()
            finally:
                browser.close()
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:220])
    finally:
        server.stop(timeout=10)
    result["status"] = "pass" if len(result["steps"]) == 6 and not result["errors"] else "failed"
    result["timestamp"] = datetime.now().isoformat()
    (root / "p3_stock_xlsx_e2e_report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    outcome = run(args.profile)
    print(json.dumps(outcome, ensure_ascii=False), flush=True)
    raise SystemExit(0 if outcome["status"] == "pass" else 1)
