"""Synthetic HTTP security probes. No network socket, customer data or real model."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from core.chat_attachments import AttachmentError
from core.resource_access import bind_principal, principal_for_user
from core.settings import Settings
from core.web_api import create_app


@pytest.fixture
def security_workspace(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    settings.voice.enabled = False
    settings.mobile.enabled = False
    app = create_app(settings=settings)
    users = app.state.user_service
    admin = users.register("admin-security@example.test", "synthetic-pass-security-2026")
    member = users.register("member-security@example.test", "synthetic-pass-security-2026")
    credentials = {}
    for label, who in (("admin", admin), ("member", member)):
        session = users.authenticate(who.email, "synthetic-pass-security-2026")
        credentials[label] = {"Authorization": f"Bearer {session.access_token}"}
    try:
        yield app, admin, member, credentials
    finally:
        app.state.chat_coordinator.shutdown()
        app.state.document_service.shutdown()


def test_unauthenticated_entrypoints_cannot_read_or_write_security_workspace(security_workspace):
    app, _admin, _member, _headers = security_workspace
    attempts = [
        ("GET", "/api/v1/auth/me", None),
        ("GET", "/api/v1/auth/users", None),
        ("GET", "/api/v1/settings", None),
        ("GET", "/api/v1/chat/conversations", None),
        ("GET", "/api/v1/chat/jobs/00000000000000000000000000000000", None),
        ("GET", "/api/v1/mobile/pairing", None),
        ("POST", "/api/v1/chat/messages", {"message": "synthetic"}),
        ("POST", "/api/v1/auth/refresh", {"refresh_token": "invalid"}),
    ]
    with TestClient(app) as client:
        for method, path, body in attempts:
            resp = client.request(method, path, json=body)
            assert resp.status_code in {401, 403}, (method, path, resp.status_code)


def test_origin_host_and_security_headers_are_enforced(security_workspace):
    app, _admin, _member, credentials = security_workspace
    with TestClient(app) as client:
        host = client.get("/api/v1/health", headers={"Host": "attacker.invalid"})
        origin = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "https://attacker.invalid"},
            json={"email": "admin-security@example.test", "password": "synthetic-pass-security-2026"},
        )
        health = client.get("/api/v1/health")
        assert host.status_code == 400
        assert origin.status_code == 403
        assert not origin.headers.get("set-cookie")
        assert health.status_code == 200
        assert "default-src 'self'" in health.headers["content-security-policy"]
        assert health.headers["x-frame-options"] == "DENY"
        assert health.headers["x-content-type-options"] == "nosniff"
        assert client.get("/api/v1/auth/users", headers=credentials["member"]).status_code == 403
        assert client.get("/api/v1/auth/users", headers=credentials["admin"]).status_code == 200


def test_attachment_name_is_confined_and_owner_boundary_is_checked(security_workspace):
    app, admin, member, credentials = security_workspace
    store = app.state.chat_coordinator.attachments
    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/chat/attachments",
            headers={**credentials["admin"], "X-Celsius-Filename": "../../synthetic-note.txt"},
            content=b"synthetic notes, no real data",
        )
        assert upload.status_code == 201, upload.text
        identity = upload.json()["attachment"]["id"]
        with bind_principal(principal_for_user(admin)):
            stored = store.resolve([identity])[0]
        assert stored.name == "synthetic-note.txt"
        assert stored.path.is_relative_to(store.root)
        assert stored.path.read_bytes() == b"synthetic notes, no real data"
        with bind_principal(principal_for_user(member)), pytest.raises(AttachmentError):
            store.resolve([identity])


def test_unauthenticated_upload_does_not_create_files(security_workspace):
    app, _admin, _member, _headers = security_workspace
    store = app.state.chat_coordinator.attachments
    before = {item.name for item in store.root.iterdir()}
    with TestClient(app) as client:
        upload = client.post(
            "/api/v1/chat/attachments",
            headers={"X-Celsius-Filename": "synthetic.txt"},
            content=b"synthetic",
        )
    assert upload.status_code in {401, 403}
    assert {item.name for item in store.root.iterdir()} == before
