"""Persisted conversation operations must leave the HTTP loop available."""

import asyncio
import json
import threading
import time

import httpx
import pytest

from core.resource_access import current_principal
from core.settings import Settings
from core.web_api import create_app


@pytest.mark.parametrize("operation", ["list", "get", "delete"])
async def test_history_wait_does_not_block_health_or_lose_owner(tmp_path, monkeypatch, operation):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    app = create_app(settings=cfg)
    chat = app.state.chat_coordinator
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(1, release.set)
    request_task = None
    observed_owner = []
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/app")).status_code == 200
            credentials = {"email": "history@example.test", "password": "synthetic-password-2026"}
            assert (await client.post("/api/v1/auth/register", json=credentials)).status_code == 201
            assert (await client.post("/api/v1/auth/login", json=credentials)).status_code == 200
            owner = (await client.get("/api/v1/auth/me")).json()["id"]
            seeded = await client.post("/api/v1/chat/messages", json={"message": "Quem é você?"})
            assert seeded.status_code == 202
            conversation_id = seeded.json()["job"]["conversation_id"]
            name = {
                "list": "list_conversations",
                "get": "get_conversation",
                "delete": "delete_conversation",
            }[operation]
            original = getattr(chat, name)

            def gated(*args, **kwargs):
                observed_owner.append(current_principal().id)
                entered.set()
                assert release.wait(3)
                return original(*args, **kwargs)

            monkeypatch.setattr(chat, name, gated)
            path = "/api/v1/chat/conversations"
            if operation != "list":
                path += "/" + conversation_id
            timer.start()
            started = time.perf_counter()
            request_task = asyncio.create_task(
                client.request("DELETE" if operation == "delete" else "GET", path)
            )
            assert await asyncio.to_thread(entered.wait, 2)
            health = await client.get("/api/v1/health")
            elapsed_ms = (time.perf_counter() - started) * 1000
            progressed = not release.is_set()
            release.set()
            response = await request_task
            print(
                json.dumps(
                    {
                        "operation": operation,
                        "health_observed_ms": round(elapsed_ms, 3),
                        "health_during_held_history": progressed,
                        "owner_preserved": observed_owner == [owner],
                    }
                )
            )
            assert health.status_code == 200
            assert progressed, f"HTTP loop waited for history {operation}"
            assert observed_owner == [owner]
            assert response.status_code == 200, response.text
            body = response.json()
            if operation == "list":
                assert any(item["id"] == conversation_id for item in body["items"])
            elif operation == "get":
                assert body["conversation"]["id"] == conversation_id
            else:
                assert body["deleted"] == conversation_id
    finally:
        release.set()
        timer.cancel()
        if timer.ident is not None:
            timer.join(2)
        if request_task is not None:
            await request_task
        chat.shutdown()
        app.state.document_service.shutdown()
