"""Reabre perfil QA com o launcher real e verifica registros apos reinicio.

Use apenas um perfil qa-* previamente preenchido pelo ensaio ficticio de
scripts/piloto_comercial_gestao_chrome_e2e.py. Nao usa dados de clientes.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from playwright.sync_api import sync_playwright

import core.settings as registry
from core.web_api.server import LocalWebApiServer
from scripts.benchmark_enterprise_firetest import offline_controls
from scripts.iniciar_piloto_incremental import available_port, config, profile_path


def run(profile: str) -> dict:
    if not profile.startswith("qa-"):
        raise ValueError("Este verificador so aceita perfil qa-*.")
    folder: Path = profile_path(profile)
    if not (folder / "data").is_dir():
        raise ValueError("Execute primeiro a criacao do perfil QA ficticio.")

    offline_controls({})
    cfg = config(folder)
    registry._settings = cfg
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=available_port())
    results = {"profile": profile, "passed": [], "errors": []}
    if not server.start(timeout=30):
        return {**results, "status": "failed", "errors": ["server_start"]}

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--disable-background-networking", "--disable-extensions"],
            )
            try:
                page = browser.new_page(locale="pt-BR")
                page.on("pageerror", lambda error: results["errors"].append(str(error)))
                page.goto(server.url + "/app", wait_until="domcontentloaded", timeout=30000)
                page.locator("#login-email").fill("gestao@example.test")
                page.locator("#login-password").fill("SenhaFicticia-2026!")
                page.locator("#login-form button[type=submit]").click()
                page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                results["passed"].append("login_after_restart")

                page.locator("#home-tools").click()
                page.locator("#customers-button").click()
                page.locator("#relationships-list tr").filter(
                    has_text="Cliente Ficticio Alfa"
                ).wait_for(timeout=12000)
                results["passed"].append("customer_after_restart")

                page.locator("#home-tasks").click()
                page.locator("#agenda-list tr").filter(has_text="Reuniao Piloto Celsius").wait_for(
                    timeout=12000
                )
                results["passed"].append("agenda_after_restart")

                if not page.locator("#quotes-button").is_visible():
                    page.locator("#home-tools").click()
                page.locator("#quotes-button").click()
                page.locator("#quotes-list tr").filter(
                    has_text="Proposta Comercial Piloto"
                ).wait_for(timeout=12000)
                results["passed"].append("quote_after_restart")
            finally:
                browser.close()
    except Exception as exc:
        results["errors"].append(type(exc).__name__ + ": " + str(exc).splitlines()[0][:200])
    finally:
        server.stop(timeout=10)
    results["status"] = (
        "pass" if len(results["passed"]) == 4 and not results["errors"] else "failed"
    )
    results["checked_at"] = datetime.now().isoformat()
    report = folder / "validacao_retomada.json"
    report.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", default="qa-gestao-001")
    args = parser.parse_args()
    results = run(args.profile)
    print(json.dumps(results, ensure_ascii=False))
    return 0 if results["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
