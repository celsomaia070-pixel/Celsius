"""Verifica conta, conversa e entrega de imagem em armazenamento fictício."""

import shutil
import time

import pytest
from fastapi.testclient import TestClient

from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.inventory import InventoryService
from core.settings import Settings
from core.web_api import EventHub, create_app


def _wait(client, headers, job_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        response = client.get(f"/api/v1/chat/jobs/{job_id}", headers=headers)
        assert response.status_code == 200
        job = response.json()["job"]
        if job["status"] in {"completed", "failed", "cancelled"}:
            return job
        time.sleep(0.02)
    pytest.fail("O chat sintético não terminou no prazo")


def _send(client, headers, message, conversation_id=""):
    response = client.post(
        "/api/v1/chat/messages",
        headers=headers,
        json={"message": message, "conversation_id": conversation_id},
    )
    assert response.status_code == 202, response.text
    return _wait(client, headers, response.json()["job"]["id"])


def test_owner_conversation_image_and_revocation_survive_restart(tmp_path, monkeypatch):
    import ai.engine as engine
    import ai.react as react
    import ai.tools as tools
    import core.inventory as inventory
    import core.settings as registry

    def isolated_settings(base):
        value = Settings(
            base_dir=base,
            data_dir=base / "data",
            resources_dir=base / "resources",
            logs_dir=base / "logs",
            inventory_file=base / "inventory.json",
        )
        value.agent.explicit_module_access = True
        value.features.memory = False
        value.mobile.pairing_token = "synthetic-bootstrap-token"
        value.initialize()
        return value

    original_base = tmp_path / "original"
    settings = isolated_settings(original_base)
    monkeypatch.setattr(registry, "_settings", settings)
    for module in (engine, react, tools):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    stock = InventoryService(settings=settings, data_file=original_base / "inventory.json")
    stock.adicionar_item("Produto Ficticio", "Teste", 12, 2, 20)
    monkeypatch.setattr(inventory, "get_inventory_service", lambda: stock)
    monkeypatch.setattr(engine, "get_inventory_service", lambda: stock)

    def responder(prompt, **kwargs):
        if react._is_chart_request(prompt["pergunta"]):
            return react._try_direct_business_chart(prompt["pergunta"]) or "Sem gráfico"
        return engine.gerar_resposta(prompt, **kwargs)

    def app_instance():
        hub = EventHub()
        coordinator = ChatCoordinator(
            settings=settings,
            event_hub=hub,
            conversation_manager=ConversationManager(settings.data_dir / "conversations"),
            responder=responder,
            ensure_model_ready=lambda _status: None,
        )
        return create_app(settings=settings, event_hub=hub, chat_coordinator=coordinator)

    owner = {"email": "owner@example.test", "password": "Ficticia-123!"}
    member = {"email": "member@example.test", "password": "Ficticia-456!"}
    with TestClient(app_instance()) as client:
        bootstrap = {"Authorization": "Bearer synthetic-bootstrap-token"}
        assert client.get("/app", headers=bootstrap).status_code == 200
        assert client.post("/api/v1/auth/register", json=owner).status_code == 201
        owner_token = client.post("/api/v1/auth/login", json=owner).json()["access_token"]
        owner_headers = {"Authorization": f"Bearer {owner_token}"}
        registered = client.post(
            "/api/v1/auth/register",
            headers=owner_headers,
            json={**member, "module_permissions": {"inventory": ["read"]}},
        )
        assert registered.status_code == 201
        member_id = registered.json()["id"]
        member_token = client.post("/api/v1/auth/login", json=member).json()["access_token"]
        member_headers = {"Authorization": f"Bearer {member_token}"}

        initial = _send(client, owner_headers, "acesse estoque e liste o estoque")
        assert initial["status"] == "completed" and "Produto Ficticio" in initial["response"]
        conversation_id = initial["conversation_id"]
        chart = _send(client, owner_headers, "gere um grafico de pizza do estoque", conversation_id)
        assert chart["status"] == "completed" and len(chart["attachments"]) == 1
        image_id = chart["attachments"][0]["id"]
        assert (
            client.get(f"/api/v1/chat/attachments/{image_id}", headers=owner_headers).status_code
            == 200
        )
        assert (
            client.get(f"/api/v1/chat/attachments/{image_id}", headers=member_headers).status_code
            == 404
        )
        assert (
            client.get(
                f"/api/v1/chat/conversations/{conversation_id}", headers=member_headers
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/v1/chat/messages",
                headers=member_headers,
                json={"message": "liste o estoque", "conversation_id": conversation_id},
            ).status_code
            == 404
        )

        member_chat = _send(client, member_headers, "acesse estoque e liste o estoque")
        assert "Produto Ficticio" in member_chat["response"]
        update = client.put(
            f"/api/v1/auth/users/{member_id}",
            headers=owner_headers,
            json={"module_permissions": {}},
        )
        assert update.status_code == 200
        denied = _send(client, member_headers, "liste o estoque", member_chat["conversation_id"])
        assert "Sem permissão" in denied["response"]

    original_stock = stock
    restored_base = tmp_path / "restored"
    shutil.copytree(original_base, restored_base)
    settings = isolated_settings(restored_base)
    monkeypatch.setattr(registry, "_settings", settings)
    stock = InventoryService(settings=settings, data_file=restored_base / "inventory.json")
    with TestClient(app_instance()) as client:
        token = client.post("/api/v1/auth/login", json=owner).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert (
            client.get(f"/api/v1/chat/conversations/{conversation_id}", headers=headers).status_code
            == 200
        )
        assert (
            client.get(f"/api/v1/chat/attachments/{image_id}", headers=headers).status_code == 200
        )
        followup = _send(client, headers, "liste o estoque", conversation_id)
        assert followup["status"] == "completed"
        assert "Produto Ficticio" in followup["response"]
        assert followup["access_modules"] == ["inventory"]
        member_token = client.post("/api/v1/auth/login", json=member).json()["access_token"]
        member_headers = {"Authorization": f"Bearer {member_token}"}
        assert (
            client.get(
                f"/api/v1/chat/conversations/{conversation_id}", headers=member_headers
            ).status_code
            == 404
        )
        assert (
            client.get(f"/api/v1/chat/attachments/{image_id}", headers=member_headers).status_code
            == 404
        )
        denied = _send(client, member_headers, "liste o estoque", member_chat["conversation_id"])
        assert "Sem permissão" in denied["response"]
        created = client.post(
            "/api/v1/inventory",
            headers=headers,
            json={"name": "Apenas na copia", "quantity": 1, "minimum": 0, "maximum": 5},
        )
        assert created.status_code == 201
    assert len(original_stock.get_all_items()) == 1
    assert len(stock.get_all_items()) == 2
