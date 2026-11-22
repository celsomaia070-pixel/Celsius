"""Admission races at the event-stream limit must close cleanly without leaked slots."""

import asyncio
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect

from core.settings import Settings
from core.web_api import create_app
from core.web_api.events import EventHub


@pytest.fixture
def capacity_app(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    cfg.voice.enabled = False
    cfg.mobile.enabled = False
    hub = EventHub(max_subscribers=2)
    app = create_app(settings=cfg, event_hub=hub)
    user = app.state.user_service.register("capacity@example.test", "synthetic-password-2026")
    token = app.state.user_service.authenticate(user.email, "synthetic-password-2026").access_token
    try:
        yield app, hub, token
    finally:
        app.state.chat_coordinator.shutdown()
        app.state.document_service.shutdown()


@pytest.mark.parametrize("credential", ["cookie", "bearer"])
def test_simultaneous_event_admission_rejects_cleanly_at_atomic_limit(
    capacity_app, monkeypatch, credential
):
    app, hub, token = capacity_app
    headers = (
        {"Cookie": f"access_token={token}"}
        if credential == "cookie"
        else {"Authorization": f"Bearer {token}"}
    )
    original_accept = WebSocket.accept
    arrived = 0
    accepted = asyncio.Event()
    release_winner = threading.Event()

    async def overlapping_accept(socket, *args, **kwargs):
        nonlocal arrived
        await original_accept(socket, *args, **kwargs)
        arrived += 1
        if arrived == 2:
            accepted.set()
        await asyncio.wait_for(accepted.wait(), timeout=5)

    monkeypatch.setattr(WebSocket, "accept", overlapping_accept)
    with TestClient(app) as client, ThreadPoolExecutor(max_workers=2) as executor:
        baseline = hub.subscriber_count
        assert baseline == 1

        def connect():
            try:
                with client.websocket_connect("/api/v1/events", headers=headers) as socket:
                    try:
                        connected = socket.receive_json()
                    except WebSocketDisconnect as closed:
                        release_winner.set()
                        return "rejected", closed.code
                    assert connected["type"] == "system.connected"
                    socket.send_json({"type": "ping", "payload": {"capacity": "preserved"}})
                    assert socket.receive_json() == {
                        "type": "pong",
                        "payload": {"capacity": "preserved"},
                    }
                    assert release_winner.wait(5)
                    return "connected", 0
            finally:
                release_winner.set()

        futures = [executor.submit(connect) for _ in range(2)]
        outcomes = [future.result(timeout=10) for future in futures]
        assert sorted(outcomes) == [("connected", 0), ("rejected", 1013)]
        assert hub.subscriber_count == baseline
    assert hub.subscriber_count == 0


def test_existing_stream_remains_usable_after_limit_refusal(capacity_app):
    app, hub, token = capacity_app
    headers = {"Cookie": f"access_token={token}"}
    with TestClient(app) as client:
        baseline = hub.subscriber_count
        with client.websocket_connect("/api/v1/events", headers=headers) as existing:
            assert existing.receive_json()["type"] == "system.connected"
            with (
                pytest.raises(WebSocketDisconnect) as refused,
                client.websocket_connect("/api/v1/events", headers=headers),
            ):
                pytest.fail("An over-capacity stream was admitted")
            assert refused.value.code == 1013
            assert hub.subscriber_count == hub.max_subscribers
            existing.send_json({"type": "ping", "payload": {"sequence": 1}})
            assert existing.receive_json()["type"] == "pong"
        assert hub.subscriber_count == baseline
