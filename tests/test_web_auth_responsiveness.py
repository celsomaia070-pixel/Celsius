"""Authentication storage waits must leave independent HTTP requests available."""

import asyncio
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import AsyncExitStack

import httpx
import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.resource_access import current_principal
from core.settings import Settings
from core.web_api import create_app
from core.web_api.events import EventHub


@pytest.fixture
def auth_app(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    cfg.voice.enabled = False
    cfg.mobile.enabled = False
    hub = EventHub()
    chat = ChatCoordinator(
        settings=cfg,
        event_hub=hub,
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=lambda *_a, **_k: "RESPOSTA_FICTICIA",
        ensure_model_ready=lambda _: None,
    )
    app = create_app(settings=cfg, chat_coordinator=chat, event_hub=hub)
    try:
        yield app
    finally:
        chat.shutdown()
        app.state.document_service.shutdown()


async def accounts(app, stack):
    clients = []
    for label in ("alpha", "beta"):
        credentials = {"email": f"{label}@example.test", "password": "synthetic-password-2026"}
        user = await asyncio.to_thread(app.state.user_service.register, **credentials)
        client = await stack.enter_async_context(
            httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1")
        )
        login = await client.post("/api/v1/auth/login", json=credentials)
        assert login.status_code == 200, login.text
        clients.append((client, credentials, user.id))
    return clients


@pytest.mark.parametrize("operation", ["login", "refresh", "logout"])
async def test_session_persistence_wait_does_not_block_http(auth_app, monkeypatch, operation):
    service = auth_app.state.user_service
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(1, release.set)
    pending = []
    try:
        async with AsyncExitStack() as stack:
            (alpha, credentials, alpha_id), (beta, _, beta_id) = await accounts(auth_app, stack)
            old_access = alpha.cookies.get("access_token")
            old_refresh = alpha.cookies.get("refresh_token")
            original = service._save_tokens

            def gated():
                with service._lock:
                    entered.set()
                    assert release.wait(3)
                    return original()

            monkeypatch.setattr(service, "_save_tokens", gated)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=auth_app), base_url="http://127.0.0.1"
            ) as observer:
                timer.start()
                started = time.perf_counter()
                mutation = asyncio.create_task(
                    alpha.post(
                        f"/api/v1/auth/{operation}",
                        json=credentials if operation == "login" else {},
                    )
                )
                pending.append(mutation)
                assert await asyncio.to_thread(entered.wait, 2)
                beta_request = asyncio.create_task(beta.get("/api/v1/chat/conversations"))
                pending.append(beta_request)
                await asyncio.sleep(0.02)
                health = await observer.get("/api/v1/health")
                elapsed = (time.perf_counter() - started) * 1000
                progressed = not release.is_set()
                release.set()
                response, beta_response = await asyncio.gather(mutation, beta_request)
                print(
                    json.dumps(
                        {
                            "operation": operation,
                            "health_observed_ms": round(elapsed, 3),
                            "health_during_auth_wait": progressed,
                        }
                    )
                )
                assert health.status_code == 200
                assert response.status_code == beta_response.status_code == 200
                assert (await beta.get("/api/v1/auth/me")).json()["id"] == beta_id
                if operation == "logout":
                    assert service.validate_token(old_access) is None
                    with pytest.raises(ValueError):
                        service.refresh(old_refresh)
                    assert not alpha.cookies.get("access_token")
                else:
                    assert (await alpha.get("/api/v1/auth/me")).json()["id"] == alpha_id
                    assert "refresh_token" not in response.json()
                    for cookie in response.headers.get_list("set-cookie"):
                        assert "HttpOnly" in cookie and "SameSite=strict" in cookie
                    if operation == "refresh":
                        assert service.validate_token(old_access) is None
                        with pytest.raises(ValueError):
                            service.refresh(old_refresh)
                assert progressed, f"HTTP loop waited for session {operation}"
    finally:
        release.set()
        timer.cancel()
        if timer.ident is not None:
            timer.join(2)
        await asyncio.gather(*pending, return_exceptions=True)


@pytest.mark.parametrize(
    ("phase", "path", "call_number"),
    [
        ("middleware", "/api/v1/auth/me", 1),
        ("auth_dependency", "/api/v1/auth/me", 2),
        ("route_access", "/api/v1/chat/conversations", 2),
    ],
)
async def test_token_validation_wait_does_not_block_http(
    auth_app, monkeypatch, phase, path, call_number
):
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(1, release.set)
    pending = None
    try:
        async with AsyncExitStack() as stack:
            (alpha, _, owner), _ = await accounts(auth_app, stack)
            service = auth_app.state.user_service
            original = service.validate_token
            calls = 0

            def gated(token):
                nonlocal calls
                calls += 1
                if calls == call_number:
                    with service._lock:
                        entered.set()
                        assert release.wait(3)
                        return original(token)
                return original(token)

            monkeypatch.setattr(service, "validate_token", gated)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=auth_app), base_url="http://127.0.0.1"
            ) as observer:
                timer.start()
                started = time.perf_counter()
                pending = asyncio.create_task(alpha.get(path))
                assert await asyncio.to_thread(entered.wait, 2)
                health = await observer.get("/api/v1/health")
                elapsed = (time.perf_counter() - started) * 1000
                progressed = not release.is_set()
                release.set()
                response = await pending
                print(
                    json.dumps(
                        {
                            "phase": phase,
                            "health_observed_ms": round(elapsed, 3),
                            "health_during_validation_wait": progressed,
                        }
                    )
                )
                assert response.status_code == health.status_code == 200
                if phase != "route_access":
                    assert response.json()["id"] == owner
                assert progressed, f"HTTP loop waited for {phase}"
    finally:
        release.set()
        timer.cancel()
        if timer.ident is not None:
            timer.join(2)
        if pending is not None:
            await asyncio.gather(pending, return_exceptions=True)


async def test_permission_wait_keeps_http_available_and_rechecks_revocation(auth_app, monkeypatch):
    import importlib

    app_module = importlib.import_module("core.web_api.app")
    original = app_module.require_module
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(1, release.set)
    pending = None
    observed_owner = []

    def gated(*args):
        entered.set()
        assert release.wait(3)
        observed_owner.append(current_principal().id)
        return original(*args)

    try:
        async with AsyncExitStack() as stack:
            _, (beta, _, owner) = await accounts(auth_app, stack)
            await asyncio.to_thread(
                auth_app.state.user_service.update_user,
                owner,
                module_permissions={"knowledge": ["read"]},
            )
            baseline = await beta.get("/api/v1/documents")
            assert baseline.status_code == 200, baseline.text
            monkeypatch.setattr(app_module, "require_module", gated)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=auth_app), base_url="http://127.0.0.1"
            ) as observer:
                timer.start()
                pending = asyncio.create_task(beta.get("/api/v1/documents"))
                assert await asyncio.to_thread(entered.wait, 2)
                health = await observer.get("/api/v1/health")
                progressed = not release.is_set()
                await asyncio.to_thread(
                    auth_app.state.user_service.update_user,
                    owner,
                    module_permissions={"knowledge": []},
                )
                release.set()
                response = await pending
                assert health.status_code == 200
                assert response.status_code == 403, response.text
                assert observed_owner == [owner]
                assert progressed, "HTTP loop waited for permission check"
    finally:
        release.set()
        timer.cancel()
        if timer.ident is not None:
            timer.join(2)
        if pending is not None:
            await asyncio.gather(pending, return_exceptions=True)


@pytest.mark.parametrize("call_number", [1, 2, 3, 4])
def test_websocket_validation_wait_keeps_http_available_and_observes_logout(
    auth_app, monkeypatch, call_number
):
    service = auth_app.state.user_service
    user = service.register("socket@example.test", "synthetic-password-2026")
    token = service.authenticate(user.email, "synthetic-password-2026").access_token
    original = service.validate_token
    entered, release = threading.Event(), threading.Event()
    timer = threading.Timer(3, release.set)
    calls = 0

    def gated(candidate):
        nonlocal calls
        if candidate == token:
            calls += 1
            if calls == call_number:
                with service._lock:
                    timer.start()
                    entered.set()
                    assert release.wait(8)
                    return original(candidate)
        return original(candidate)

    with TestClient(auth_app) as client, ThreadPoolExecutor(max_workers=1) as executor:
        hub = auth_app.state.event_hub
        baseline = hub.subscriber_count
        monkeypatch.setattr(service, "validate_token", gated)

        def connected_session():
            with client.websocket_connect(
                "/api/v1/events", headers={"Authorization": f"Bearer {token}"}
            ) as socket:
                assert socket.receive_json()["type"] == "system.connected"
                socket.send_json({"type": "ping", "payload": {"sequence": 1}})
                assert socket.receive_json() == {"type": "pong", "payload": {"sequence": 1}}
                service.logout(token)
                socket.send_json({"type": "ping", "payload": {"sequence": 2}})
                with pytest.raises(WebSocketDisconnect) as closed:
                    socket.receive_json()
                assert closed.value.code == 1008

        try:
            started = time.perf_counter()
            future = executor.submit(connected_session)
            assert entered.wait(5)
            health = client.get("/api/v1/health")
            elapsed = (time.perf_counter() - started) * 1000
            progressed = not release.is_set()
            release.set()
            future.result(timeout=10)
            print(
                json.dumps(
                    {
                        "websocket_validation_call": call_number,
                        "health_observed_ms": round(elapsed, 3),
                        "health_during_validation_wait": progressed,
                    }
                )
            )
            assert health.status_code == 200
            assert progressed, "WebSocket token validation blocked HTTP"
            assert hub.subscriber_count == baseline
        finally:
            release.set()
            timer.cancel()
            if timer.ident is not None:
                timer.join(2)
