"""P3 QA Chrome: suppliers XLSX, scoped source, owner-only download and no write.

Uses only the preexisting fictional qa-gestao-001 profile. Adds one synthetic
supplier if needed, not a production user or record. No LLM or microphone.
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

FAKE_NAME = "Fornecedor Ficticio QA XLSX"


def run(profile: str) -> dict:
    if profile != "qa-gestao-001":
        raise ValueError("O teste utiliza apenas o perfil sintético qa-gestao-001.")
    folder = profile_path(profile)
    if not (folder / "data").is_dir():
        raise ValueError("Prepare primeiro a base QA fictícia.")
    cfg = config(folder)
    cfg.agent.explicit_module_access = True
    registry._settings = cfg
    offline_controls({})
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    result = {"status": "failed", "profile": profile, "steps": {}, "errors": []}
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
                page.on("pageerror", lambda err: result["errors"].append("JS: " + str(err)[:180]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("gestao@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                result["steps"]["logged_in"] = "passed"
                token = page.evaluate("state.authToken || ''")
                headers = {"Authorization": "Bearer " + token}
                endpoint = server.url + "/api/v1/suppliers"
                current = page.request.get(endpoint, headers=headers)
                assert current.status == 200, current.status
                records = current.json()["items"]
                if not any(item["name"] == FAKE_NAME for item in records):
                    created = page.request.post(
                        endpoint,
                        headers=headers,
                        data={
                            "name": FAKE_NAME,
                            "category": "Energia solar",
                            "status": "Ativo",
                            "contact": "Contato QA",
                            "email": "fornecedor-qa@example.test",
                            "products": "Painéis solares fictícios",
                            "payment_terms": "30 dias",
                            "lead_time_days": "7",
                            "document": "DOC-FICTICIO-OCULTAR",
                            "notes": "NOTA-FICTICIA-OCULTAR",
                        },
                    )
                    assert created.status == 201, (
                        f"Creation HTTP {created.status} {created.text()[:130]}"
                    )
                source = page.request.get(endpoint, headers=headers)
                assert source.status == 200
                before = source.json()["items"]
                expected = next(item for item in before if item["name"] == FAKE_NAME)
                assert expected["category"] == "Energia solar"
                result["steps"]["synthetic_supplier_registered"] = "passed"

                page.locator("#home-tools").click()
                page.locator("#suppliers-button").click()
                page.locator("#relationships-list tr").filter(has_text=FAKE_NAME).wait_for(
                    state="visible", timeout=12000
                )
                result["steps"]["supplier_visible_in_ui"] = "passed"

                denied = ask(page, "gere um relatorio de fornecedores em excel")
                assert denied["status"] == "completed", denied
                assert "Sem permissão para acessar FORNECEDORES" in denied["reply"], denied
                assert denied["model_state"] == "not_used" and not denied["attachments"]
                result["steps"]["denied_without_explicit_permission"] = "passed"

                exported = ask(
                    page, "acesse fornecedores e gere um relatorio de fornecedores em excel"
                )
                assert exported["status"] == "completed", exported
                assert exported["model_state"] == "not_used", exported
                attachments = exported["attachments"]
                assert len(attachments) == 1, exported
                assert attachments[0]["name"] == "relatorio-fornecedores-celsius.xlsx"
                page.wait_for_function(
                    "(v)=>(document.querySelector('#messages')?.textContent||'').includes(v)",
                    arg="relatorio-fornecedores-celsius.xlsx",
                    timeout=15000,
                )
                result["steps"]["report_attached_to_chat"] = "passed"

                url = server.url + "/api/v1/chat/attachments/" + attachments[0]["id"]
                download = page.request.get(url, headers=headers)
                assert download.status == 200, f"Owner download {download.status}"
                book = load_workbook(io.BytesIO(download.body()), data_only=True)
                assert book.sheetnames == ["Resumo", "Fornecedores"]
                summary = {
                    book["Resumo"].cell(row, 1).value: book["Resumo"].cell(row, 2).value
                    for row in range(2, book["Resumo"].max_row + 1)
                }
                details = book["Fornecedores"]
                assert summary["Fornecedores cadastrados"] == len(before)
                assert details.max_row == len(before) + 1
                assert any(
                    details.cell(row, 1).value == FAKE_NAME
                    and details.cell(row, 2).value == "Energia solar"
                    and details.cell(row, 9).value == "7"
                    for row in range(2, details.max_row + 1)
                )
                assert "DOC-FICTICIO-OCULTAR" not in str(list(details.values))
                assert "NOTA-FICTICIA-OCULTAR" not in str(list(details.values))
                result["steps"]["real_download_and_exact_summary"] = "passed"
                result["exported_suppliers"] = details.max_row - 1

                other_email = f"fornecedor-qa-{datetime.now().strftime('%H%M%S%f')}@example.test"
                registered = page.request.post(
                    server.url + "/api/v1/auth/register",
                    headers=headers,
                    data={
                        "email": other_email,
                        "display_name": "Operador fornecedor QA",
                        "password": "SenhaFicticia-2026!",
                    },
                )
                assert registered.status == 201
                other = browser.new_context(locale="pt-BR")
                try:
                    secondary = other.new_page()
                    secondary.goto(server.url + "/app", wait_until="domcontentloaded")
                    secondary.locator("#login-email").fill(other_email)
                    secondary.locator("#login-password").fill("SenhaFicticia-2026!")
                    secondary.locator("#login-form button[type=submit]").click()
                    secondary.locator("#app-shell").wait_for(state="visible", timeout=25000)
                    second_token = secondary.evaluate("state.authToken || ''")
                    assert second_token and second_token != token
                    blocked = secondary.request.get(
                        url, headers={"Authorization": "Bearer " + second_token}
                    )
                    assert blocked.status == 404, f"Cross-account exposure: {blocked.status}"
                    result["steps"]["other_account_download_denied"] = "passed"
                finally:
                    other.close()

                after = page.request.get(endpoint, headers=headers)
                assert after.status == 200
                assert after.json()["items"] == before, "Report modified supplier records"
                result["steps"]["source_unchanged_after_report"] = "passed"
            finally:
                browser.close()
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:260])
    finally:
        server.stop(timeout=10)
    result["status"] = "pass" if len(result["steps"]) == 8 and not result["errors"] else "failed"
    result["timestamp"] = datetime.now().isoformat()
    (folder / "p3_suppliers_report_e2e_report.json").write_text(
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
