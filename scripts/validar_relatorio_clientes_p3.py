"""P3 browser: real authorized customer report and cross-account private download.

Reuses preexisting fictional QA profile; never production data or a model.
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
    if profile != "qa-gestao-001":
        raise ValueError("Este teste aceita apenas o perfil fictício qa-gestao-001.")
    folder = profile_path(profile)
    if not (folder / "data").is_dir():
        raise ValueError("Não há base QA. Prepare a conta fictícia antes.")
    cfg = config(folder)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    result = {"profile": profile, "status": "failed", "steps": {}, "errors": []}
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
                page.on("pageerror", lambda exc: result["errors"].append("JS:" + str(exc)[:180]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("gestao@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                result["steps"]["authorized_user_logged_in"] = "passed"
                page.locator("#home-tools").click()
                page.locator("#customers-button").click()
                page.locator("#relationships-list tr").filter(
                    has_text="Cliente Ficticio Alfa"
                ).wait_for(state="visible", timeout=12000)
                result["steps"]["original_customer_visible_in_ui"] = "passed"

                denied = ask(page, "gere um relatorio de clientes em excel")
                assert denied["status"] == "completed", denied
                assert "Sem permissão para acessar CLIENTES" in denied["reply"], denied
                assert denied["model_state"] == "not_used" and not denied["attachments"]
                result["steps"]["no_access_denied_without_attachment"] = "passed"

                exported = ask(page, "acesse clientes e gere um relatorio de clientes em excel")
                assert exported["status"] == "completed", exported
                assert exported["model_state"] == "not_used", exported
                assert "relatorio-clientes-celsius.xlsx" in exported["reply"], exported
                files = exported["attachments"]
                assert len(files) == 1 and files[0]["name"] == "relatorio-clientes-celsius.xlsx", (
                    files
                )
                page.wait_for_function(
                    "(value)=>(document.querySelector('#messages')?.textContent||'').includes(value)",
                    arg="relatorio-clientes-celsius.xlsx",
                    timeout=15000,
                )
                result["steps"]["report_attached_to_real_chat"] = "passed"

                owner_token = page.evaluate("state.authToken || ''")
                url = server.url + "/api/v1/chat/attachments/" + files[0]["id"]
                downloaded = page.request.get(
                    url, headers={"Authorization": "Bearer " + owner_token}
                )
                assert downloaded.status == 200, f"Owner download {downloaded.status}"
                workbook = load_workbook(io.BytesIO(downloaded.body()))
                assert workbook.sheetnames == ["Resumo", "Clientes"], workbook.sheetnames
                records = [
                    workbook["Clientes"].cell(i, 1).value
                    for i in range(2, workbook["Clientes"].max_row + 1)
                ]
                assert "Cliente Ficticio Alfa" in records, records
                assert workbook["Resumo"]["B2"].value == len(records)
                result["steps"]["downloaded_xlsx_has_actual_customer"] = "passed"
                result["exported_customers"] = len(records)

                other_email = f"clientes-p3-{datetime.now().strftime('%H%M%S%f')}@example.test"
                created = page.request.post(
                    server.url + "/api/v1/auth/register",
                    headers={"Authorization": "Bearer " + owner_token},
                    data={
                        "email": other_email,
                        "display_name": "Operador ficticio separado",
                        "password": "SenhaFicticia-2026!",
                    },
                )
                assert created.status == 201, f"Secondary user creation {created.status}"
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
                    assert forbidden.status == 404, (
                        f"Another account accessed XLSX: {forbidden.status}"
                    )
                    result["steps"]["other_account_download_denied"] = "passed"
                finally:
                    other.close()

                original = page.request.get(
                    server.url + "/api/v1/customers",
                    headers={"Authorization": "Bearer " + owner_token},
                )
                assert original.status == 200, f"Customer list HTTP {original.status}"
                assert "Cliente Ficticio Alfa" in original.text()
                result["steps"]["report_did_not_remove_customer"] = "passed"
            finally:
                browser.close()
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:250])
    finally:
        server.stop(timeout=10)
    result["status"] = "pass" if len(result["steps"]) == 7 and not result["errors"] else "failed"
    result["timestamp"] = datetime.now().isoformat()
    (folder / "p3_customer_report_e2e_report.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True)
    args = parser.parse_args()
    result = run(args.profile)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    raise SystemExit(0 if result["status"] == "pass" else 1)
