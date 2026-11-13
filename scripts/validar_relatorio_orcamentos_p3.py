"""P3 Chrome QA: quote report, real XLSX totals, module + owner isolation."""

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
        raise ValueError("Somente o perfil fictício qa-gestao-001.")
    root = profile_path(profile)
    if not (root / "data").is_dir():
        raise ValueError("Primeiro prepare o perfil QA com dados de gestão.")
    cfg = config(root)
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
                result["steps"]["owner_logged_in"] = "passed"

                page.locator("#home-tools").click()
                page.locator("#quotes-button").click()
                page.locator("#quotes-list tr").filter(
                    has_text="Proposta Comercial Piloto"
                ).wait_for(state="visible", timeout=12000)
                result["steps"]["real_fictional_quote_visible"] = "passed"

                token = page.evaluate("state.authToken || ''")
                endpoint = server.url + "/api/v1/quotes"
                before = page.request.get(endpoint, headers={"Authorization": "Bearer " + token})
                assert before.status == 200
                before_quotes = before.json()["items"]
                assert any(item["title"] == "Proposta Comercial Piloto" for item in before_quotes)
                result["steps"]["quote_source_read"] = "passed"

                denied = ask(page, "gere um relatorio de orcamentos em excel")
                assert denied["status"] == "completed", denied
                assert "Sem permissão para acessar ORÇAMENTOS" in denied["reply"], denied
                assert denied["model_state"] == "not_used" and not denied["attachments"]
                result["steps"]["without_quotes_permission_refused"] = "passed"

                generated = ask(
                    page, "acesse orcamentos e gere um relatorio de orcamentos em excel"
                )
                assert generated["status"] == "completed", generated
                assert generated["model_state"] == "not_used", generated
                attachments = generated["attachments"]
                assert len(attachments) == 1, generated
                assert attachments[0]["name"] == "relatorio-orcamentos-celsius.xlsx", generated
                page.wait_for_function(
                    "(n)=>(document.querySelector('#messages')?.textContent||'').includes(n)",
                    arg="relatorio-orcamentos-celsius.xlsx",
                    timeout=15000,
                )
                result["steps"]["private_xlsx_attached_to_chat"] = "passed"

                url = server.url + "/api/v1/chat/attachments/" + attachments[0]["id"]
                downloaded = page.request.get(url, headers={"Authorization": "Bearer " + token})
                assert downloaded.status == 200, f"owner XLSX HTTP {downloaded.status}"
                workbook = load_workbook(io.BytesIO(downloaded.body()), data_only=True)
                assert workbook.sheetnames == ["Resumo", "Orçamentos"]
                summary = {
                    workbook["Resumo"].cell(row, 1).value: workbook["Resumo"].cell(row, 2).value
                    for row in range(2, workbook["Resumo"].max_row + 1)
                }
                assert summary["Orçamentos cadastrados"] == len(before_quotes), summary
                detail = workbook["Orçamentos"]
                assert any(
                    detail.cell(row, 2).value == "Proposta Comercial Piloto"
                    and detail.cell(row, 5).value == 250
                    for row in range(2, detail.max_row + 1)
                ), "Registered R$ 250 fictional quote missing from Excel"
                assert (
                    sum(bool(item.get("value")) or item.get("reconciled") for item in before_quotes)
                    == summary["Orçamentos com valor informado"]
                )
                assert summary["Orçamentos sem valor informado"] == (
                    summary["Orçamentos cadastrados"] - summary["Orçamentos com valor informado"]
                )
                result["steps"]["actual_quote_value_and_summary_verified"] = "passed"
                result["exported_quotes"] = detail.max_row - 1

                other_email = (
                    f"isolamento-orcamentos-p3-{datetime.now().strftime('%H%M%S%f')}@example.test"
                )
                created = page.request.post(
                    server.url + "/api/v1/auth/register",
                    headers={"Authorization": "Bearer " + token},
                    data={
                        "email": other_email,
                        "display_name": "Operador orcamentos ficticio",
                        "password": "SenhaFicticia-2026!",
                    },
                )
                assert created.status == 201, f"Create other account {created.status}"
                other = browser.new_context(locale="pt-BR")
                try:
                    separate = other.new_page()
                    separate.goto(server.url + "/app", wait_until="domcontentloaded")
                    separate.locator("#login-email").fill(other_email)
                    separate.locator("#login-password").fill("SenhaFicticia-2026!")
                    separate.locator("#login-form button[type=submit]").click()
                    separate.locator("#app-shell").wait_for(state="visible", timeout=25000)
                    other_token = separate.evaluate("state.authToken || ''")
                    assert other_token and other_token != token
                    response = separate.request.get(
                        url, headers={"Authorization": "Bearer " + other_token}
                    )
                    assert response.status == 404, f"Cross-account XLSX exposed: {response.status}"
                    result["steps"]["download_denied_to_other_account"] = "passed"
                finally:
                    other.close()

                after = page.request.get(endpoint, headers={"Authorization": "Bearer " + token})
                assert after.status == 200
                assert after.json()["items"] == before_quotes, (
                    "Report modified original quote records"
                )
                result["steps"]["quotes_unchanged_by_report"] = "passed"
            finally:
                browser.close()
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:250])
    finally:
        server.stop(timeout=10)
    result["status"] = "pass" if len(result["steps"]) == 8 and not result["errors"] else "failed"
    result["timestamp"] = datetime.now().isoformat()
    (root / "p3_quotes_report_e2e_report.json").write_text(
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
