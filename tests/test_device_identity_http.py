import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from core.settings import Settings
from core.web_api import create_app


@pytest.fixture
def app(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    settings.voice.enabled = False
    application = create_app(settings=settings)
    users = application.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    users.register("member@synthetic.test", "synthetic-password")
    return application


def authenticate(client, email="member@synthetic.test"):
    result = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "synthetic-password"}
    )
    assert result.status_code == 200
    return result.json()


def test_device_management_is_own_account_and_revocation_stops_refresh(app):
    with TestClient(app) as client:
        first = authenticate(client)
        second = authenticate(client)
        headers = {"Authorization": "Bearer " + second["access_token"]}
        listing = client.get("/api/v1/auth/devices", headers=headers)
        assert listing.status_code == 200 and len(listing.json()["items"]) == 2
        assert sum(item["current"] for item in listing.json()["items"]) == 1
        assert (
            client.patch(
                f"/api/v1/auth/devices/{first['device_id']}",
                headers=headers,
                json={"label": "Celular sintético"},
            ).status_code
            == 200
        )
        assert (
            client.delete(f"/api/v1/auth/devices/{first['device_id']}", headers=headers).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/auth/me", headers={"Authorization": "Bearer " + first["access_token"]}
            ).status_code
            == 401
        )
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert (
            client.get("/api/v1/auth/devices?all_accounts=true", headers=headers).status_code == 403
        )


def test_member_cannot_revoke_admin_device(app):
    with TestClient(app) as client:
        admin = authenticate(client, "admin@synthetic.test")
        member = authenticate(client)
        headers = {"Authorization": "Bearer " + member["access_token"]}
        assert (
            client.delete(f"/api/v1/auth/devices/{admin['device_id']}", headers=headers).status_code
            == 404
        )


def test_empty_bearer_cannot_fall_back_to_cookie_with_local_principal(app):
    with TestClient(app) as client:
        authenticate(client)
        assert (
            client.get("/api/v1/inventory", headers={"Authorization": "Bearer "}).status_code == 401
        )
        assert (
            client.get("/api/v1/auth/me", headers={"Authorization": "Bearer "}).status_code == 401
        )
        assert client.get("/api/v1/inventory").status_code == 403


def test_lowercase_bearer_uses_same_identity_and_logout_revokes_it(app):
    with TestClient(app) as client:
        tokens = authenticate(client)
        headers = {"Authorization": "bearer " + tokens["access_token"]}
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 200
        assert client.get("/api/v1/inventory", headers=headers).status_code == 403
        assert client.post("/api/v1/auth/logout", headers=headers).status_code == 200
        assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_pairing_cookie_is_owned_and_cannot_switch_existing_account(app):
    users = app.state.user_service
    admin = users.get_user_by_email("admin@synthetic.test")
    code = app.state.browser_sessions.issue_pairing_code(
        owner_id=admin.id, auth_version=admin.auth_version
    )
    with TestClient(app) as client:
        member = authenticate(client)
        assert client.get("/app?pair=" + code, follow_redirects=False).status_code == 403
        assert client.get("/api/v1/auth/me").json()["email"] == "member@synthetic.test"
        client.post("/api/v1/auth/logout")
        assert client.get("/app?pair=" + code, follow_redirects=False).status_code == 303
        assert client.get("/api/v1/auth/me").json()["id"] == admin.id
        devices = client.get("/api/v1/auth/devices").json()["items"]
        current = next(item for item in devices if item["current"])
        users.device_store.revoke(current["id"], admin.id)
        assert client.get("/api/v1/auth/me").status_code == 401


def test_websocket_rechecks_device_after_revocation(app):
    with TestClient(app) as client:
        tokens = authenticate(client)
        headers = {"Authorization": "Bearer " + tokens["access_token"]}
        user = app.state.user_service.validate_token(tokens["access_token"])
        with client.websocket_connect("/api/v1/events", headers=headers) as websocket:
            assert websocket.receive_json()["type"] == "system.connected"
            app.state.user_service.device_store.revoke(tokens["device_id"], user.id)
            websocket.send_json({"type": "ping"})
            with pytest.raises(WebSocketDisconnect) as error:
                websocket.receive_json()
            assert error.value.code == 1008


def test_revoked_device_job_cannot_perform_effect_and_other_device_can_continue(tmp_path):
    import threading
    import time
    from core.chat_service import ChatCoordinator
    from core.resource_access import require_module
    from core.web_api.events import EventHub

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    settings.voice.enabled = False
    entered, release = threading.Event(), threading.Event()
    effects = []

    def respond(*args, **kwargs):
        entered.set()
        assert release.wait(8)
        require_module("inventory", "write")
        effects.append("synthetic effect")
        return "Synthetic completed"

    hub = EventHub()
    coordinator = ChatCoordinator(
        settings=settings, event_hub=hub, responder=respond, ensure_model_ready=lambda *_: None
    )
    app = create_app(settings=settings, chat_coordinator=coordinator, event_hub=hub)
    users = app.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    with TestClient(app) as client:
        first = authenticate(client, "admin@synthetic.test")
        second = authenticate(client, "admin@synthetic.test")
        first_headers = {"Authorization": "Bearer " + first["access_token"]}
        second_headers = {"Authorization": "Bearer " + second["access_token"]}
        response = client.post(
            "/api/v1/chat/messages",
            headers=first_headers,
            json={"message": "Synthetic authorized task"},
        )
        assert response.status_code == 202 and entered.wait(5)
        user = users.validate_token(second["access_token"])
        users.device_store.revoke(first["device_id"], user.id)
        release.set()
        job = response.json()["job"]
        deadline = time.monotonic() + 5
        while job["status"] not in {"completed", "failed", "cancelled"}:
            assert time.monotonic() < deadline
            time.sleep(0.02)
            job = client.get(f"/api/v1/chat/jobs/{job['id']}", headers=second_headers).json()["job"]
        assert job["status"] != "completed" and effects == []
        following = client.post(
            "/api/v1/chat/messages",
            headers=second_headers,
            json={"message": "Synthetic second device task"},
        )
        assert following.status_code == 202
        job = following.json()["job"]
        deadline = time.monotonic() + 5
        while job["status"] not in {"completed", "failed", "cancelled"}:
            assert time.monotonic() < deadline
            time.sleep(0.02)
            job = client.get(f"/api/v1/chat/jobs/{job['id']}", headers=second_headers).json()["job"]
        assert job["status"] == "completed" and effects == ["synthetic effect"]


def test_mobile_global_bearer_is_rejected_and_pair_revocation_is_individual(app):
    import requests
    from core.mobile_access import MobileAccessServer

    users = app.state.user_service
    user = users.get_user_by_email("admin@synthetic.test")
    server = MobileAccessServer(
        "127.0.0.1",
        0,
        "synthetic-global",
        lambda *_: True,
        device_store=users.device_store,
        owner_id=user.id,
        owner_auth_version=user.auth_version,
    )
    server.start()
    try:
        base = f"http://127.0.0.1:{server._httpd.server_address[1]}"
        assert (
            requests.get(
                base + "/api/status",
                headers={"Authorization": "Bearer synthetic-global"},
                timeout=5,
            ).status_code
            == 401
        )
        first = server._exchange_pairing_code(server.pairing_code)
        second = server._exchange_pairing_code(server.pairing_code)
        record = users.device_store.validate_credential(first, purpose="companion")
        assert users.device_store.revoke(record["id"], user.id)
        assert (
            requests.get(
                base + "/api/status", headers={"Authorization": "Bearer " + first}, timeout=5
            ).status_code
            == 401
        )
        assert requests.post(
            base + "/api/command",
            headers={"Authorization": "Bearer " + second},
            json={"message": "Synthetic"},
            timeout=5,
        ).json()["ok"]
    finally:
        server.stop()
