"""Exercita o acesso só por comando no composer web real com fixtures HTTP isoladas.

Nunca usa um Celsius de verdade.
Rode fora do pytest (o conftest dele simula o Playwright):
    python scripts/smoke_module_access_ui.py
Precisa de navegador já instalado; não instala nem abre perfil de usuário.
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path


def run() -> dict:
    from playwright.sync_api import expect, sync_playwright

    assets = Path(__file__).resolve().parents[1] / "core" / "web_api" / "static"
    html = (assets / "index.html").read_text(encoding="utf-8")
    source = (assets / "app.js").read_text(encoding="utf-8")
    source, replacements = re.subn(r"initialize\(\);\s*$", "", source)
    assert replacements == 1
    catalog = [
        {"id": module, "label": label}
        for module, label in (
            ("knowledge", "Documentos"),
            ("memory", "Memórias"),
            ("inventory", "Estoque"),
            ("reports", "Relatórios"),
            ("agenda", "Agenda"),
            ("customers", "Clientes"),
            ("suppliers", "Fornecedores"),
            ("products_services", "Produtos e serviços"),
            ("quotes", "Orçamentos"),
            ("cases_deadlines", "Processos e prazos"),
            ("finance", "Financeiro"),
            ("notifications", "Canais e notificações"),
        )
    ]
    output = Path(tempfile.mkdtemp(prefix="celsius-module-picker-"))
    submitted = []
    fixture = {"fail_send": True, "fail_upload": False, "catalog": catalog, "enabled": True}
    errors = []

    def serve(route):
        path = route.request.url.split("celsius.test", 1)[-1].split("?", 1)[0]
        if path == "/app":
            route.fulfill(content_type="text/html", body=html)
        elif path == "/app/assets/app.js":
            route.fulfill(content_type="text/javascript", body=source)
        elif path.startswith("/app/assets/"):
            target = assets / path.rsplit("/", 1)[-1]
            if target.is_file():
                route.fulfill(path=str(target))
            else:
                route.fulfill(status=404)
        elif path == "/api/v1/chat/access-modules":
            route.fulfill(
                json={"ok": True, "enabled": fixture["enabled"], "items": fixture["catalog"]}
            )
        elif path == "/api/v1/whatsapp/status":
            route.fulfill(
                json={
                    "ok": True,
                    "state": "disconnected",
                    "explicit_module_access": fixture["enabled"],
                }
            )
        elif path == "/api/v1/chat/attachments":
            if fixture["fail_upload"]:
                route.fulfill(status=413, json={"detail": "Anexo recusado no teste"})
            else:
                route.fulfill(status=201, json={"ok": True, "attachment": {"id": "test-upload"}})
        elif path == "/api/v1/chat/messages":
            submitted.append(route.request.post_data_json)
            if fixture["fail_send"]:
                route.fulfill(status=409, json={"detail": "Envio recusado no teste"})
            else:
                route.fulfill(
                    status=202,
                    json={
                        "ok": True,
                        "job": {
                            "id": "test-job",
                            "conversation_id": "test-conversation",
                            "agent_mode": "assistente",
                        },
                    },
                )
        elif path in {"/api/v1/chat/conversations", "/api/v1/agents/tasks", "/api/v1/agents/runs"}:
            route.fulfill(json={"ok": True, "items": []})
        elif path == "/api/v1/chat/conversations/test-conversation":
            route.fulfill(
                json={
                    "ok": True,
                    "conversation": {"id": "test-conversation", "title": "Teste", "messages": []},
                }
            )
        elif path.startswith("/api/v1/chat/jobs/"):
            route.fulfill(
                json={
                    "ok": True,
                    "job": {
                        "status": "completed",
                        "response": "Teste concluído",
                        "attachments": [],
                    },
                }
            )
        else:
            raise AssertionError(f"unexpected request: {route.request.method} {path}")

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.route("**/*", serve)
        page.goto("http://celsius.test/app")
        page.evaluate(
            "bindEvents(); showAppScreen(); state.currentUser = {id: 'test-user'}; updateSendState();"
        )

        expect(page.locator("#module-access-toggle")).to_have_count(0)
        expect(page.locator("#module-access-options")).to_have_count(0)
        page.evaluate(
            "document.querySelector('#whatsapp-dialog').showModal(); refreshWhatsAppConnection()"
        )
        expect(page.locator(".whatsapp-examples")).to_contain_text("acesse ESTOQUE")
        page.locator("#whatsapp-close").click()
        page.locator("#work-mode-toggle").click()
        expect(page.locator("#work-details")).to_be_hidden()
        expect(page.locator("#agent-record")).to_be_hidden()
        command = "acesse ESTOQUE e consulte meu estoque"
        page.locator("#message-input").fill(command)
        page.evaluate(
            "state.files = [new File(['teste'], 'teste.txt', {type: 'text/plain'})]; renderSelectedFiles();"
        )
        page.evaluate("sendMessage()")
        assert submitted[-1]["message"] == command
        assert not submitted[-1].get("access_modules")
        expect(page.locator("#message-input")).to_have_value(command)
        assert page.evaluate("state.files.map(file => file.name)") == ["teste.txt"]
        fixture["fail_upload"] = True
        page.evaluate("sendMessage()")
        assert len(submitted) == 1
        expect(page.locator("#message-input")).to_have_value(command)
        fixture["fail_upload"] = False
        fixture["fail_send"] = False
        page.evaluate("sendMessage()")
        assert submitted[-1]["message"] == command
        page.wait_for_function("state.busy === false")
        page.locator("#message-input").fill("Consulte meu estoque")
        page.evaluate("sendMessage()")
        assert submitted[-1]["message"] == "Consulte meu estoque"
        assert not submitted[-1].get("access_modules")
        page.wait_for_function("state.busy === false")
        page.evaluate("loadConversation('test-conversation')")
        page.evaluate("resetConversation()")
        expect(page.locator("#module-access-toggle")).to_have_count(0)
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            for theme in ("light", "dark"):
                page.evaluate("theme => setTheme(theme)", theme)
                expect(page.locator("#work-details")).to_be_hidden()
                expect(page.locator("#module-access-toggle")).to_have_count(0)
                page.screenshot(path=str(output / f"web-{width}-{theme}.png"))
        page.evaluate("showLoginScreen(); showAppScreen()")
        fixture["enabled"] = False
        page.evaluate(
            "document.querySelector('#whatsapp-dialog').showModal(); refreshWhatsAppConnection()"
        )
        expect(page.locator(".whatsapp-examples")).not_to_contain_text("acesse ESTOQUE")
        page.locator("#whatsapp-close").click()
        assert not errors, errors
        browser.close()
    return {
        "result": "passed",
        "http": "isolated fixtures; no live service or external requests",
        "screenshots": str(output),
        "submissions_checked": len(submitted),
        "access_buttons_absent": True,
        "commands_preserved_on_retry": True,
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
