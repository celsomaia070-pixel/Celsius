"""Browser-cookie account scope: private chat, shared business stock."""

from __future__ import annotations

from fastapi.testclient import TestClient

from core.settings import Settings
from core.web_api import EventHub, create_app


def test_authenticated_cookie_only_maintains_inventory_and_chat_owner(tmp_path):
    cfg = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        logs_dir=tmp_path / "logs",
        resources_dir=tmp_path / "resources",
    )
    cfg.mobile.pairing_token = "teste-pareamento-web"
    app = create_app(settings=cfg, event_hub=EventHub())
    with TestClient(app) as alice:
        assert (
            alice.get("/app", headers={"Authorization": "Bearer teste-pareamento-web"}).status_code
            == 200
        )
        alice_body = {
            "email": "alice@example.test",
            "password": "FicticiaSegura123",
            "display_name": "Alice",
        }
        bob_body = {
            "email": "bob@example.test",
            "password": "FicticiaSegura456",
            "display_name": "Bob",
            "module_permissions": {"inventory": ["read", "write"]},
        }
        owner = alice.post("/api/v1/auth/register", json=alice_body)
        assert owner.status_code == 201
        assert alice.post("/api/v1/auth/login", json=alice_body).status_code == 200
        # Cookie-only fetch: no Authorization header at all.
        created = alice.post(
            "/api/v1/inventory",
            json={
                "name": "ITEM-APENAS-ALICE",
                "category": "Ficticio",
                "quantity": 12,
                "minimum": 1,
                "maximum": 20,
            },
        )
        assert created.status_code == 201, created.text
        own = alice.get("/api/v1/inventory")
        assert own.status_code == 200
        assert any(row["name"] == "ITEM-APENAS-ALICE" for row in own.json()["items"])
        job_response = alice.post("/api/v1/chat/messages", json={"message": "oi"})
        assert job_response.status_code == 202, job_response.text
        own_job = job_response.json()["job"]
        assert alice.get(f"/api/v1/chat/jobs/{own_job['id']}").status_code == 200
        assert alice.post("/api/v1/auth/register", json=bob_body).status_code == 201

        with TestClient(app) as bob:
            assert (
                bob.get(
                    "/app", headers={"Authorization": "Bearer teste-pareamento-web"}
                ).status_code
                == 200
            )
            assert bob.post("/api/v1/auth/login", json=bob_body).status_code == 200
            assert bob.get("/api/v1/documents").status_code == 403
            visible = bob.get("/api/v1/inventory")
            assert visible.status_code == 200
            assert any(row["name"] == "ITEM-APENAS-ALICE" for row in visible.json()["items"])
            assert bob.get(f"/api/v1/chat/jobs/{own_job['id']}").status_code == 404
            other_created = bob.post(
                "/api/v1/inventory",
                json={
                    "name": "ITEM-APENAS-BOB",
                    "quantity": 7,
                    "minimum": 0,
                    "maximum": 10,
                },
            )
            assert other_created.status_code == 201, other_created.text
            assert any(
                row["name"] == "ITEM-APENAS-BOB"
                for row in bob.get("/api/v1/inventory").json()["items"]
            )
            visible_alice = alice.get("/api/v1/inventory")
            assert visible_alice.status_code == 200
            assert any(row["name"] == "ITEM-APENAS-BOB" for row in visible_alice.json()["items"])


def test_invalid_bearer_does_not_fall_back_to_valid_account_cookie(tmp_path):
    cfg = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        logs_dir=tmp_path / "logs",
        resources_dir=tmp_path / "resources",
    )
    cfg.mobile.pairing_token = "teste-pareamento-web"
    with TestClient(create_app(settings=cfg, event_hub=EventHub())) as client:
        assert (
            client.get("/app", headers={"Authorization": "Bearer teste-pareamento-web"}).status_code
            == 200
        )
        body = {"email": "alice@example.test", "password": "FicticiaSegura123"}
        assert client.post("/api/v1/auth/register", json=body).status_code == 201
        assert client.post("/api/v1/auth/login", json=body).status_code == 200
        assert client.get("/api/v1/inventory").status_code == 200
        assert (
            client.get("/api/v1/inventory", headers={"Authorization": "Bearer invalid"}).status_code
            == 401
        )
