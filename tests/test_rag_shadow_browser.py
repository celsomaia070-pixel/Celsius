"""Exercise opt-in observation through the real browser and local HTTP service."""

import socket
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import uvicorn

from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.settings import Settings
from core.turn_metrics import current_metrics
from core.web_api import EventHub, create_app


@pytest.mark.integration
def test_browser_chat_observes_without_changing_response(tmp_path, monkeypatch):
    if isinstance(sys.modules.get("playwright"), Mock):
        monkeypatch.delitem(sys.modules, "playwright")
    playwright = pytest.importorskip("playwright.sync_api")
    chrome = Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")
    if not chrome.is_file():
        pytest.skip("Chrome indisponível")

    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "synthetic-shadow-token"
    settings.features.memory = False
    settings.rag.experimental_answer_shadow = True
    quote = "A temperatura da sala Azul é 18 graus."
    answer = f'Com base nas fontes: "{quote}" [record-1]'
    source = SimpleNamespace(
        source_id="chunk-1", document_id="record-1", owner_id="local", active=True, text=quote
    )
    monkeypatch.setattr("core.rag_catalog.managed_structured_source", lambda *_: source)

    def responder(_prompt, *, fn_chunk, **_kwargs):
        current_metrics().shadow_candidates.append(("record-1", "chunk-1"))
        fn_chunk(answer)
        return answer

    hub = EventHub()
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=hub,
        conversation_manager=ConversationManager(tmp_path / "conversations"),
        responder=responder,
        ensure_model_ready=lambda _status: None,
    )
    app = create_app(settings=settings, event_hub=hub, chat_coordinator=coordinator)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(128)
    port = listener.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="error", lifespan="on"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 15
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.05)
        assert server.started
        with playwright.sync_playwright() as driver:
            browser = driver.chromium.launch(
                executable_path=str(chrome),
                headless=True,
                args=["--disable-extensions", "--disable-background-networking"],
            )
            context = browser.new_context()
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            base_url = f"http://127.0.0.1:{port}"
            paired = page.request.get(
                f"{base_url}/app",
                headers={"Authorization": "Bearer synthetic-shadow-token"},
            )
            assert paired.ok
            registered = page.request.post(
                f"{base_url}/api/v1/auth/register",
                data={"email": "shadow@example.test", "password": "test-password-123"},
            )
            assert registered.status == 201
            source.owner_id = app.state.user_service.list_users()[0].id
            page.goto(f"{base_url}/app", wait_until="domcontentloaded")
            page.locator("#login-form").wait_for(state="visible")
            page.locator("#login-email").fill("shadow@example.test")
            page.locator("#login-password").fill("test-password-123")
            page.locator("#login-form button[type=submit]").click()
            page.locator("#message-input").wait_for(state="visible", timeout=20000)
            page.locator("#message-input").fill("Qual a temperatura da sala Azul?")
            with page.expect_response(
                lambda res: (
                    res.url.endswith("/api/v1/chat/messages") and res.request.method == "POST"
                )
            ) as accepted:
                page.locator("#send-button").click()
            payload = accepted.value.json()
            job_id = payload["job"]["id"]
            page.wait_for_function("() => !state.busy", timeout=15000)
            assert quote in page.locator(".message.assistant").last.inner_text()
            job = page.request.get(f"http://127.0.0.1:{port}/api/v1/chat/jobs/{job_id}").json()[
                "job"
            ]
            assert job["response"] == answer
            assert job["timings"]["document_shadow"]["status"] == "literal_checks_passed"
            assert job["timings"]["document_shadow"]["semantic_entailment_verified"] is False
            assert not errors
            context.close()
            browser.close()
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        listener.close()
        coordinator.shutdown()
    assert not thread.is_alive()
