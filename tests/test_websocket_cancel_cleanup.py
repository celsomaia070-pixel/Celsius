"""Cancelamento do transporte não deixa inscrição órfã nem falha ao fechar a sessão."""

from contextlib import ExitStack
from time import monotonic, sleep

import pytest
from fastapi.testclient import TestClient

from core.settings import Settings
from core.web_api.app import create_app
from core.web_api.events import EventHub


def assert_subscription_count(hub: EventHub, expected: int) -> None:
    # Starlette's in-memory transport may close asynchronously. Wait briefly,
    # but still fail if the number of subscribers never returns to expected.
    deadline = monotonic() + 2.0
    while hub.subscriber_count != expected and monotonic() < deadline:
        sleep(0.01)
    assert hub.subscriber_count == expected


@pytest.mark.parametrize("clients", [1, 2])
def test_cancel_during_event_wait_closes_session_and_subscription(tmp_path, clients):
    cfg = Settings(_env_file=None, data_dir=tmp_path, base_dir=tmp_path)
    cfg.mobile.pairing_token = "synthetic-pairing-token"
    hub = EventHub()
    app = create_app(settings=cfg, event_hub=hub)

    with TestClient(app) as client:
        # The application itself has one permanent subscription during
        # lifespan to forward chat output to a paired mobile device.
        assert_subscription_count(hub, 1)
        baseline = hub.subscriber_count
        for _ in range(3):
            with ExitStack() as sessions:
                for _ in range(clients):
                    socket = sessions.enter_context(
                        client.websocket_connect(
                            "/api/v1/events",
                            headers={"Authorization": "Bearer synthetic-pairing-token"},
                        )
                    )
                    assert socket.receive_json()["type"] == "system.connected"
            # WebSocket clients must not add subscribers beyond the
            # pre-existing internal mobile-response forwarder.
            assert_subscription_count(hub, baseline)
    # Lifespan shutdown must also remove the internal forwarder.
    assert_subscription_count(hub, 0)
