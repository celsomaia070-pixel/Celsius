"""Chrome/Edge real UI smoke for H1: conversations and voice approvals.

Isolated HTTP fixtures; no user login, live model, private data or stock writes.
Run: .venv\\Scripts\\python.exe scripts\\smoke_h1_chat_ui.py
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path


def run() -> dict:
    from playwright.sync_api import sync_playwright

    assets = Path(__file__).resolve().parents[1] / "core" / "web_api" / "static"
    html = (assets / "index.html").read_text(encoding="utf-8")
    js = (assets / "app.js").read_text(encoding="utf-8")
    js, count = re.subn(r"initialize\(\);\s*$", "", js)
    assert count == 1
    output = Path(tempfile.mkdtemp(prefix="celsius-h1-browser-"))
    jobs = {"job-one": "running", "job-two": "queued"}
    submitted: list[dict] = []
    calls: list[tuple[str, str]] = []
    page_errors: list[str] = []
    session = {"next": 0}

    def route_handler(route):
        request = route.request
        path = request.url.split("celsius.test", 1)[-1].split("?", 1)[0]
        calls.append((request.method, path))
        if path == "/app":
            return route.fulfill(content_type="text/html", body=html)
        if path == "/app/assets/app.js":
            return route.fulfill(content_type="text/javascript", body=js)
        if path.startswith("/app/assets/"):
            asset = assets / path.rsplit("/", 1)[-1]
            return route.fulfill(path=str(asset)) if asset.is_file() else route.fulfill(status=404)
        if path == "/api/v1/chat/messages":
            payload = request.post_data_json
            submitted.append(payload)
            session["next"] += 1
            n = session["next"]
            return route.fulfill(
                status=202,
                json={
                    "ok": True,
                    "job": {
                        "id": "job-one" if n == 1 else "job-two",
                        "conversation_id": "conv-one" if n == 1 else "conv-two",
                        "agent_mode": "assistente",
                        "work_agents": [],
                    },
                },
            )
        if path == "/api/v1/chat/conversations":
            return route.fulfill(
                json={
                    "ok": True,
                    "items": [
                        {"id": "conv-one", "title": "Primeira conversa"},
                        {"id": "conv-two", "title": "Segunda conversa"},
                    ],
                }
            )
        if path.startswith("/api/v1/chat/conversations/"):
            cid = path.rsplit("/", 1)[-1]
            return route.fulfill(
                json={
                    "ok": True,
                    "conversation": {
                        "id": cid,
                        "title": "Primeira conversa" if cid == "conv-one" else "Segunda conversa",
                        "messages": [{"role": "user", "content": f"Pergunta da {cid}"}],
                    },
                }
            )
        if path.startswith("/api/v1/chat/jobs/"):
            jid = path.split("/")[-1]
            return route.fulfill(
                json={
                    "ok": True,
                    "job": {
                        "id": jid,
                        "status": jobs[jid],
                        "response": "Resposta validada somente da " + jid,
                        "attachments": [],
                    },
                }
            )
        if path in ("/api/v1/agents/tasks", "/api/v1/agents/runs"):
            return route.fulfill(json={"ok": True, "items": []})
        return route.fulfill(status=404, json={"detail": "Fixture endpoint missing"})

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1366, "height": 900})
        page.set_default_timeout(8000)
        page.on("pageerror", lambda error: page_errors.append(str(error)))
        page.route("**/*", route_handler)
        page.goto("http://celsius.test/app")
        page.evaluate(
            "bindEvents(); showAppScreen(); state.currentUser={id:'h1-operator'}; updateSendState();"
        )
        page.locator("#message-input").fill("TAREFA: Faça um relatório longo sintético")
        page.evaluate("sendMessage()")
        page.wait_for_function(
            "state.activeJobId === 'job-one' && state.busy && !state.sendPending"
        )
        page.locator("#new-chat").click()
        state1 = page.evaluate(
            "({id:state.conversationId,busy:state.busy,parked:[...state.backgroundJobs.keys()]})"
        )
        assert state1 == {"id": "", "busy": False, "parked": ["conv-one"]}, state1
        page.locator("#message-input").fill("O que é uma variável?")
        page.evaluate("sendMessage()")
        page.wait_for_function(
            "state.activeJobId === 'job-two' && state.busy && !state.sendPending"
        )
        assert submitted[0]["message"].startswith("TAREFA:")
        assert submitted[1]["conversation_id"] == ""
        page.evaluate("loadConversation('conv-one')")
        page.wait_for_function("state.conversationId==='conv-one' && state.activeJobId==='job-one'")
        assert page.evaluate("state.backgroundJobs.has('conv-two')") is True
        jobs["job-one"] = "completed"
        page.wait_for_function(
            "state.busy===false && state.conversationId==='conv-one'", timeout=7000
        )
        assert "job-one" in page.locator("#messages").inner_text()
        assert "job-two" not in page.locator("#messages").inner_text()
        page.evaluate("loadConversation('conv-two')")
        page.wait_for_function("state.conversationId==='conv-two' && state.activeJobId==='job-two'")
        jobs["job-two"] = "completed"
        page.wait_for_function(
            "state.busy===false && state.conversationId==='conv-two'", timeout=7000
        )
        assert "job-two" in page.locator("#messages").inner_text()
        assert "job-one" not in page.locator("#messages").inner_text()
        # Demonstrate explicit voice confirmation maps to the pending STOCK
        # operation; no authorization request or stock write is sent in smoke.
        result = page.evaluate("""() => {
            state.workMode=true;
            state.workTask={steps:[{tool:'saida_estoque',status:'awaiting_approval',approval_code:'AB1234'}]};
            const card=document.createElement('section');
            card.className='work-approval';
            card.dataset.code='AB1234';card.dataset.inventory='true';
            card.dataset.direction='saida';
            document.querySelector('#messages').append(card);
            return spokenInventoryDecision('Autorizo a saída do estoque');
        }""")
        assert result == "AUTORIZAR AB1234", result
        for width in (390, 320):
            page.set_viewport_size({"width": width, "height": 844})
            page.screenshot(path=str(output / f"h1-{width}.png"))
            assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
        page.evaluate("showLoginScreen()")
        assert page.evaluate("state.backgroundJobs.size === 0 && state.activeJobId === ''")
        assert not page_errors, page_errors
        assert not any("/cancel" in url for _, url in calls)
        browser.close()
    return {
        "result": "passed",
        "browser": "msedge chromium headless",
        "conversation_switch": True,
        "responses_not_mixed": True,
        "stock_authorization_mock": True,
        "http": "synthetic, isolated",
        "screenshots": str(output),
        "submitted": len(submitted),
        "browser_errors": page_errors,
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
