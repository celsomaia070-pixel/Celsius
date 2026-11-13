"""P3 real Chrome: inventory Excel report, owner download and permission denials.

Requires existing qa-chat-p2-* profile with fictional records prepared by P2.
The browser, chat, database, XLSX and access checks are real; no LLM is loaded.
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
        raise ValueError("P3 relatório utiliza apenas base QA fictícia.")
    root = profile_path(profile)
    if not (root / "data").is_dir():
        raise ValueError("Execute a preparação fictícia P2 antes do relatório.")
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
                page = browser.new_page(locale="pt-BR", viewport={"width": 1440, "height": 900})
                page.on("pageerror", lambda err: result["errors"].append("JS: " + str(err)[:150]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("chat-p2@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                result["steps"]["login"] = "passed"

                page.locator("#home-tools").click()
                page.locator("#inventory-button").click()
                item = page.locator("#inventory-list tr").filter(has_text="Valvula Ficticia P2")
                item.wait_for(state="visible", timeout=12000)
                assert "17 un." in item.inner_text()
                result["steps"]["inventory_source_has_17_units"] = "passed"

                denied = ask(page, "gere um relatorio do meu estoque em excel")
                assert denied["status"] == "completed", denied
                assert "Sem permissão para acessar ESTOQUE" in denied["reply"], denied
                assert denied["model_state"] == "not_used" and not denied["attachments"]
                result["steps"]["ungranted_report_denied"] = "passed"

                report = ask(page, "acesse estoque e gere um relatorio do meu estoque em excel")
                assert report["status"] == "completed", report
                assert report["model_state"] == "not_used", report
                attachments = report["attachments"]
                assert (
                    len(attachments) == 1
                    and attachments[0]["name"] == "relatorio-estoque-celsius.xlsx"
                )
                page.wait_for_function(
                    "(name)=>(document.querySelector('#messages')?.textContent||'').includes(name)",
                    arg="relatorio-estoque-celsius.xlsx",
                    timeout=12000,
                )
                result["steps"]["real_xlsx_attachment_visible"] = "passed"

                owner_token = page.evaluate("state.authToken || ''")
                url = server.url + "/api/v1/chat/attachments/" + attachments[0]["id"]
                response = page.request.get(url, headers={"Authorization": "Bearer " + owner_token})
                assert response.status == 200, f"Owner download HTTP {response.status}"
                book = load_workbook(io.BytesIO(response.body()), data_only=True)
                assert book.sheetnames == ["Resumo", "Estoque"], book.sheetnames
                indicators = {
                    book["Resumo"].cell(r, 1).value: book["Resumo"].cell(r, 2).value
                    for r in range(2, book["Resumo"].max_row + 1)
                }
                assert indicators["Itens cadastrados"] == 1, indicators
                assert indicators["Unidades em estoque"] == 17, indicators
                assert indicators["Estoque normal"] == 1, indicators
                assert indicators["Itens para reposição"] == 0, indicators
                detail = book["Estoque"]
                assert any(
                    detail.cell(r, 1).value == "Valvula Ficticia P2"
                    and detail.cell(r, 3).value == 17
                    for r in range(2, detail.max_row + 1)
                )
                result["steps"]["dashboard_and_full_listing_correct"] = "passed"

                other_email = f"relatorio-p3-{datetime.now().strftime('%H%M%S%f')}@example.test"
                created = page.request.post(
                    server.url + "/api/v1/auth/register",
                    headers={"Authorization": "Bearer " + owner_token},
                    data={
                        "email": other_email,
                        "display_name": "Operador ficticio sem acesso",
                        "password": "SenhaFicticia-2026!",
                    },
                )
                assert created.status == 201
                other = browser.new_context(locale="pt-BR")
                try:
                    other_page = other.new_page()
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
                    assert forbidden.status == 404, f"Cross-account leak HTTP {forbidden.status}"
                    result["steps"]["other_account_cannot_download"] = "passed"
                finally:
                    other.close()

                # After the chat flow, use the same authenticated inventory
                # endpoint as the UI, rather than relying on home navigation.
                stock = page.request.get(
                    server.url + "/api/v1/inventory",
                    headers={"Authorization": "Bearer " + owner_token},
                )
                assert stock.status == 200, f"Inventory after report HTTP {stock.status}"
                assert any(
                    record["name"] == "Valvula Ficticia P2" and record["quantity"] == 17
                    for record in stock.json()["items"]
                ), "Inventory changed after read-only report"
                result["steps"]["report_did_not_modify_inventory"] = "passed"
            finally:
                browser.close()
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:240])
    finally:
        server.stop(timeout=10)
    result["status"] = "pass" if len(result["steps"]) == 7 and not result["errors"] else "failed"
    result["timestamp"] = datetime.now().isoformat()
    (root / "p3_inventory_report_e2e_report.json").write_text(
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
