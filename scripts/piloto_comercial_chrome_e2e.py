"""Smoke real Chrome + servidor Celsius WEB em base local isolada.

Nao usa dados reais. Roda somente com --run. Nao testa microfone fisico.
"""

from __future__ import annotations

import argparse
import json
import socket
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright  # noqa: E402

from core.settings import Settings  # noqa: E402
from core.web_api.server import LocalWebApiServer  # noqa: E402


def isolated_settings(scratch: Path):
    cfg = Settings(
        base_dir=scratch,
        data_dir=scratch / "data",
        resources_dir=ROOT / "resources",
        logs_dir=scratch / "logs",
        memorias_file=scratch / "memorias.json",
        chats_file=scratch / "chats.json",
        inventory_file=scratch / "inventory.json",
        audio_temp_file=scratch / "audio_temp.mp3",
        audio_mic_file=scratch / "audio_mic.wav",
    )
    cfg.customer.company_name = "Empresa Ficticia Piloto Web"
    cfg.customer.user_name = "Operador de Teste"
    cfg.mobile.allow_lan = False
    cfg.mobile.enabled = False
    cfg.rag.experimental_exact_cache = False
    cfg.model.warm_up_on_load = False
    return cfg


def available_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def run(scratch: Path) -> dict:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    scratch.mkdir(parents=True, exist_ok=True)
    result = {
        "workflow": "web_browser_real_chrome",
        "isolated_data": True,
        "server_network": "127.0.0.1",
        "browser": "Chrome headless via Playwright",
        "steps": {},
        "javascript_page_errors": [],
        "unhandled_api_errors": [],
        "real_model_inference_verified": False,
        "physical_microphone_verified": False,
        "commercial_pilot_approved": False,
    }
    cfg = isolated_settings(scratch)
    cfg.initialize()
    port = available_port()
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=port)
    started = server.start(timeout=25)
    if not started:
        result["steps"]["server"] = "failed"
        return result
    result["steps"]["server"] = "passed"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                headless=True,
                args=["--no-sandbox", "--disable-extensions", "--disable-background-networking"],
            )
            try:
                page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="pt-BR")
                errors = []
                page.on("pageerror", lambda ex: errors.append(str(ex).splitlines()[0][:160]))
                response = page.goto(
                    server.url + "/app", wait_until="domcontentloaded", timeout=30000
                )
                result["steps"]["app_html"] = (
                    "passed" if response and response.status == 200 else "failed"
                )
                page.wait_for_selector("#login-screen", timeout=15000)
                page.locator("#show-register").click()
                page.locator("#register-name").fill("Operador de Demonstração")
                page.locator("#register-email").fill("piloto@example.test")
                page.locator("#register-password").fill("SenhaFicticia-2026!")
                page.locator("#register-form button[type=submit]").click()
                try:
                    page.locator("#app-shell").wait_for(state="visible", timeout=25000)
                    result["steps"]["register_and_login_via_browser"] = "passed"
                except PlaywrightTimeout:
                    result["steps"]["register_and_login_via_browser"] = "failed"
                    result["ui_error_hint"] = page.locator("#register-error").inner_text()[:140]
                    result["javascript_page_errors"] = errors[:8]
                    return result

                page.screenshot(path=str(scratch / "web_home_after_login.png"), full_page=False)
                health = page.evaluate("""async () => {
                    let r=await fetch('/api/v1/health');
                    return {status:r.status,ok:(await r.json()).ok}
                }""")
                result["steps"]["http_health"] = (
                    "passed" if health == {"status": 200, "ok": True} else "failed"
                )

                probes = page.evaluate("""async () => {
                  const paths=['/api/v1/session','/api/v1/navigation','/api/v1/chat/conversations',
                  '/api/v1/documents','/api/v1/inventory','/api/v1/models',
                  '/api/v1/agenda/events','/api/v1/voice'];
                  return await Promise.all(paths.map(async path=>{
                    try {let res=await fetch(path);return {path,status:res.status}}
                    catch(e){return {path,status:'network_error'}}}));
                }""")
                result["authenticated_web_routes"] = probes
                result["steps"]["api_session_and_inventory"] = (
                    "passed"
                    if all(
                        t["status"] == 200
                        for t in probes
                        if t["path"]
                        in (
                            "/api/v1/session",
                            "/api/v1/navigation",
                            "/api/v1/chat/conversations",
                            "/api/v1/inventory",
                        )
                    )
                    else "failed"
                )

                page.locator("#home-files").click()
                result["steps"]["navigate_documents_via_web"] = "passed"
                page.locator("#home-tasks").click()
                result["steps"]["navigate_tasks_via_web"] = "passed"
                page.locator("#home-start").click()
                result["steps"]["navigate_home_via_web"] = "passed"

                # Fluxo pela UI WEB real, com banco de teste descartável.
                try:
                    page.locator("#home-tools").click(timeout=7000)
                    page.locator("#inventory-button").click(timeout=7000)
                    page.locator("#inventory-view").wait_for(state="visible", timeout=7000)
                    page.locator("#inventory-add").click()
                    page.locator("#inventory-name").fill("Parafuso de teste WEB")
                    page.locator("#inventory-category").fill("Itens fictícios")
                    page.locator("#inventory-quantity").fill("12")
                    page.locator("#inventory-minimum").fill("2")
                    page.locator("#inventory-maximum").fill("40")
                    page.locator("#inventory-save").click()
                    page.locator("#inventory-dialog").wait_for(state="hidden", timeout=12000)
                    row = page.locator("#inventory-list tr").filter(
                        has_text="Parafuso de teste WEB"
                    )
                    row.wait_for(state="visible", timeout=12000)
                    result["steps"]["inventory_create_via_browser"] = (
                        "passed" if "12 un." in row.inner_text() else "failed"
                    )
                    row.get_by_role(
                        "button", name="Registrar saida de Parafuso de teste WEB"
                    ).click()
                    page.locator("#movement-quantity").fill("3")
                    page.locator("#movement-save").click()
                    page.locator("#movement-dialog").wait_for(state="hidden", timeout=12000)
                    row = page.locator("#inventory-list tr").filter(
                        has_text="Parafuso de teste WEB"
                    )
                    result["steps"]["inventory_movement_via_browser"] = (
                        "passed" if "9 un." in row.inner_text() else "failed"
                    )
                    page.locator("#inventory-movements-tab").click()
                    result["steps"]["inventory_movement_history_via_browser"] = (
                        "passed"
                        if ("Saida de 3" in page.locator("#inventory-movements-list").inner_text())
                        else "failed"
                    )
                    page.reload(wait_until="domcontentloaded")
                    page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                    page.locator("#home-tools").click(timeout=7000)
                    page.locator("#inventory-button").click(timeout=7000)
                    row = page.locator("#inventory-list tr").filter(
                        has_text="Parafuso de teste WEB"
                    )
                    result["steps"]["inventory_persists_after_reload"] = (
                        "passed" if "9 un." in row.inner_text() else "failed"
                    )
                except Exception as e:
                    result["steps"]["inventory_browser_workflow"] = "failed"
                    result["inventory_error_type"] = (
                        type(e).__name__ + ": " + str(e).splitlines()[0][:120]
                    )

                pdf = scratch / "manual_empresa_ficticia.pdf"
                writer = PdfWriter()
                page_pdf = writer.add_blank_page(width=612, height=792)
                font = DictionaryObject(
                    {
                        NameObject("/Type"): NameObject("/Font"),
                        NameObject("/Subtype"): NameObject("/Type1"),
                        NameObject("/BaseFont"): NameObject("/Helvetica"),
                    }
                )
                page_pdf[NameObject("/Resources")] = DictionaryObject(
                    {
                        NameObject("/Font"): DictionaryObject(
                            {NameObject("/F1"): writer._add_object(font)}
                        )
                    }
                )
                stream = DecodedStreamObject()
                stream.set_data(
                    b"BT /F1 12 Tf 40 750 Td (MANUAL FICTICIO CELSIUS) Tj 0 -22 Td (Prazo 3 dias uteis) Tj 0 -22 Td (Estoque inicial 12 unidades) Tj ET"
                )
                page_pdf[NameObject("/Contents")] = writer._add_object(stream)
                with pdf.open("wb") as handle:
                    writer.write(handle)
                attachment = page.evaluate(
                    """async (b64) => {
                  const bytes=Uint8Array.from(atob(b64), c=>c.charCodeAt(0));
                  const res=await fetch('/api/v1/chat/attachments',{
                    method:'POST',
                    headers:{'X-Celsius-Filename':'manual_empresa_ficticia.pdf','Content-Type':'application/pdf'},
                    body:bytes
                  });
                  let data=await res.json();
                  return {status:res.status,accepted:Boolean(data.attachment?.id),detail:data.detail||null};
                }""",
                    __import__("base64").b64encode(pdf.read_bytes()).decode("ascii"),
                )
                result["steps"]["pdf_upload_real_http"] = (
                    "passed" if attachment["status"] == 201 and attachment["accepted"] else "failed"
                )
                result["pdf_upload_status"] = attachment["status"]
                if attachment.get("detail"):
                    result["pdf_upload_error_type"] = str(attachment["detail"])[:120]

                page.reload(wait_until="domcontentloaded")
                page.locator("#app-shell").wait_for(state="visible", timeout=20000)
                result["steps"]["authenticated_session_survives_reload"] = "passed"
                # Screenshot for operator review; no actual passwords captured.
                page.screenshot(path=str(scratch / "web_after_reload.png"), full_page=False)
                page.locator("#user-avatar-btn").click()
                page.locator("#user-logout-btn").click()
                page.locator("#login-screen").wait_for(state="visible", timeout=12000)
                result["steps"]["logout_via_web"] = "passed"
                result["javascript_page_errors"] = errors[:12]
                result["steps"]["javascript_runtime"] = "passed" if not errors else "failed"
            finally:
                browser.close()
    except Exception as exc:
        result["browser_exception"] = f"{type(exc).__name__}: {str(exc)[:180]}"
        result["steps"]["browser_run"] = "failed"
    finally:
        server.stop(timeout=8)
    result["passed"] = sum(x == "passed" for x in result["steps"].values())
    result["failed"] = sum(x == "failed" for x in result["steps"].values())
    result["status"] = "browser_smoke_pass" if result["failed"] == 0 else "browser_smoke_fail"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()
    if not args.run:
        parser.print_help()
        return 0
    lab = ROOT / ".tmp" / "piloto_comercial"
    lab.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="chrome-real-", dir=lab, ignore_cleanup_errors=True
    ) as t:
        report = run(Path(t))
        output = lab / "chrome_web_e2e_20261014.json"
        if output.exists():
            output = lab / f"chrome_web_e2e_{int(time.time())}.json"
        output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print(
            json.dumps(
                {
                    "report": str(output),
                    "status": report.get("status"),
                    "steps": report["steps"],
                    "issues": report.get("browser_exception"),
                    "javascript_errors": report.get("javascript_page_errors"),
                    "api": report.get("authenticated_web_routes"),
                },
                ensure_ascii=False,
            ),
            flush=True,
        )
        return 0 if report.get("failed") == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
