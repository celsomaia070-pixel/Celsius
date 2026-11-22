"""Cancelamento do transporte não deixa inscrição órfã nem falha ao fechar a sessão."""

from contextlib import ExitStack

import pytest
from fastapi.testclient import TestClient

from core.settings import Settings
from core.web_api.app import create_app
from core.web_api.events import EventHub


@pytest.mark.parametrize("clients", [1, 2])
def test_cancel_during_event_wait_closes_session_and_subscription(tmp_path, clients):
    cfg = Settings(_env_file=None, data_dir=tmp_path, base_dir=tmp_path)
    cfg.mobile.pairing_token = "synthetic-pairing-token"
    hub = EventHub()
    app = create_app(settings=cfg, event_hub=hub)

    with TestClient(app) as client:
        # The mobile response forwarder holds one subscription for the server lifespan.
        baseline = client.portal.call(lambda: hub.subscriber_count)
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
                assert hub.subscriber_count == baseline + clients
            # TestClient cancela o transporte ao fechar; a inscrição não pode sobreviver.
            assert hub.subscriber_count == baseline
    assert hub.subscriber_count == 0
