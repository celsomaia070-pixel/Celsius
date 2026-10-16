"""Teste WEB real para gestao: cliente, agenda e orcamento em dados descartaveis."""

from __future__ import annotations

import json
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

from core.web_api.server import LocalWebApiServer
from scripts.piloto_comercial_chrome_e2e import ROOT, available_port, isolated_settings


def run(scratch: Path) -> dict:
    cfg = isolated_settings(scratch)
    # Clientes e orcamentos podem estar desativados no perfil inicial.
    cfg.modules.set_enabled([*cfg.modules.enabled, "customers", "quotes"])
    cfg.initialize()
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    result = {"isolated_data": True, "server_network": "127.0.0.1", "steps": {}, "issues": {}}
    if not server.start(timeout=30):
        result["steps"]["server"] = "failed"
        return result
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--no-sandbox", "--disable-background-networking"],
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="pt-BR")
                js_errors = []
                page.on("pageerror", lambda err: js_errors.append(str(err).splitlines()[0][:140]))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador Piloto Gestao")
                page.locator("#register-email").fill("gestao@example.test")
                page.locator("#register-password").fill("SenhaFicticia-2026!")
                page.locator("#register-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                result["steps"]["login"] = "passed"

                def check(name, callback):
                    try:
                        callback()
                        result["steps"][name] = "passed"
                    except Exception as exc:
                        result["steps"][name] = "failed"
                        result["issues"][name] = (
                            type(exc).__name__ + ": " + str(exc).splitlines()[0][:140]
                        )

                def customer():
                    page.locator("#home-tools").click()
                    page.locator("#customers-button").click(timeout=10000)
                    page.locator("#relationships-view").wait_for(state="visible", timeout=10000)
                    page.locator("#relationships-add").click()
                    page.locator("#relationship-name").fill("Cliente Ficticio Alfa")
                    page.locator("#relationship-email").fill("alfa@example.test")
                    page.locator("#relationship-save").click()
                    page.locator("#relationship-dialog").wait_for(state="hidden", timeout=12000)
                    page.locator("#relationships-list tr").filter(
                        has_text="Cliente Ficticio Alfa"
                    ).wait_for(timeout=12000)

                def agenda():
                    page.locator("#home-tasks").click()
                    page.locator("#agenda-view").wait_for(state="visible", timeout=10000)
                    page.locator("#agenda-add").click()
                    page.locator("#agenda-title").fill("Reuniao Piloto Celsius")
                    target = (datetime.now() + timedelta(days=5)).replace(hour=14, minute=0)
                    page.locator("#agenda-starts-at").fill(target.strftime("%Y-%m-%dT%H:%M"))
                    page.locator("#agenda-customer").fill("Cliente Ficticio Alfa")
                    page.locator("#agenda-save").click()
                    page.locator("#agenda-dialog").wait_for(state="hidden", timeout=12000)
                    page.locator("#agenda-list tr").filter(
                        has_text="Reuniao Piloto Celsius"
                    ).wait_for(timeout=12000)

                def quote():
                    if not page.locator("#quotes-button").is_visible():
                        page.locator("#home-tools").click()
                    page.locator("#quotes-button").click(timeout=10000)
                    page.locator("#quotes-view").wait_for(state="visible", timeout=10000)
                    page.locator("#quotes-add").click()
                    page.locator("#quote-title").fill("Proposta Comercial Piloto")
                    page.locator("#quote-customer").fill("Cliente Ficticio Alfa")
                    page.locator("#quote-value").fill("250,00")
                    page.locator("#quote-save").click()
                    page.locator("#quote-dialog").wait_for(state="hidden", timeout=12000)
                    page.locator("#quotes-list tr").filter(
                        has_text="Proposta Comercial Piloto"
                    ).wait_for(timeout=12000)

                check("customer_create_browser", customer)
                check("agenda_create_browser", agenda)
                check("quote_create_browser", quote)

                def persists():
                    page.reload(wait_until="domcontentloaded")
                    page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                    page.locator("#home-tools").click()
                    page.locator("#customers-button").click()
                    page.locator("#relationships-list tr").filter(
                        has_text="Cliente Ficticio Alfa"
                    ).wait_for(timeout=12000)
                    page.locator("#home-tasks").click()
                    page.locator("#agenda-list tr").filter(
                        has_text="Reuniao Piloto Celsius"
                    ).wait_for(timeout=12000)
                    if not page.locator("#quotes-button").is_visible():
                        page.locator("#home-tools").click()
                    page.locator("#quotes-button").click()
                    page.locator("#quotes-list tr").filter(
                        has_text="Proposta Comercial Piloto"
                    ).wait_for(timeout=12000)

                if all(
                    result["steps"].get(x) == "passed"
                    for x in (
                        "customer_create_browser",
                        "agenda_create_browser",
                        "quote_create_browser",
                    )
                ):
                    check("all_persist_after_reload", persists)
                result["javascript_errors"] = js_errors[:8]
                result["steps"]["javascript_runtime"] = "passed" if not js_errors else "failed"
            finally:
                browser.close()
    except Exception as exc:
        result["steps"]["browser"] = "failed"
        result["issues"]["browser"] = type(exc).__name__ + ": " + str(exc).splitlines()[0][:160]
    finally:
        server.stop(timeout=8)
    result["status"] = (
        "pass" if all(x == "passed" for x in result["steps"].values()) else "needs_fix"
    )
    return result


if __name__ == "__main__":
    lab = ROOT / ".tmp" / "piloto_comercial"
    lab.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="gestao-real-", dir=lab, ignore_cleanup_errors=True
    ) as folder:
        outcome = run(Path(folder))
        report = lab / f"gestao_chrome_{int(time.time())}.json"
        report.write_text(json.dumps(outcome, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            json.dumps(
                {
                    "status": outcome.get("status"),
                    "steps": outcome["steps"],
                    "issues": outcome["issues"],
                    "report": str(report),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        raise SystemExit(0 if outcome.get("status") == "pass" else 2)
