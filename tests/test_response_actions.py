"""Ações de resposta: votos persistidos por mensagem, autorização e API."""

from fastapi.testclient import TestClient

from core.conversations import ConversationManager
from core.settings import Settings
from core.web_api import EventHub, create_app
import pytest


def test_feedback_persists_and_only_applies_to_assistant(tmp_path):
    manager = ConversationManager(base_dir=tmp_path / "history")
    conv = manager.create("Teste controlado")
    question = manager.add_message(conv["id"], "user", "O que é Celsius?")
    answer = manager.add_message(conv["id"], "assistant", "Uma plataforma local.")
    assert manager.rate_assistant_message(conv["id"], question["id"], "up") is None
    assert manager.rate_assistant_message(conv["id"], "missing", "down") is None

    voted = manager.rate_assistant_message(conv["id"], answer["id"], "up")
    assert voted["metadata"]["user_rating"] == "up"
    assert manager.load(conv["id"])["messages"][-1]["metadata"]["user_rating"] == "up"
    changed = manager.rate_assistant_message(conv["id"], answer["id"], "down")
    assert changed["metadata"]["user_rating"] == "down"
    cleared = manager.rate_assistant_message(conv["id"], answer["id"], None)
    assert "user_rating" not in cleared["metadata"]
    with pytest.raises(ValueError):
        manager.rate_assistant_message(conv["id"], answer["id"], "great")


def test_feedback_route_with_authentication_and_history(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        resources_dir=tmp_path / "resources",
        data_dir=tmp_path / "data",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "feedback-test-pair"
    app = create_app(settings=settings, event_hub=EventHub())
    with TestClient(app) as client:
        # A autenticação do navegador protege todas as rotas de chat.
        client.get("/app", headers={"Authorization": "Bearer feedback-test-pair"})
        owner = client.post(
            "/api/v1/auth/register",
            json={"email": "response-feedback@example.test", "password": "Controlado1234!"},
        )
        assert owner.status_code in (201, 409), owner.text
        logged = client.post(
            "/api/v1/auth/login",
            json={"email": "response-feedback@example.test", "password": "Controlado1234!"},
        )
        assert logged.status_code == 200, logged.text
        from core.resource_access import bind_principal, principal_for_user

        user = app.state.user_service.validate_token(logged.json()["access_token"])
        assert user is not None
        # As mensagens sintéticas pertencem à mesma conta autenticada.
        with bind_principal(principal_for_user(user), app.state.user_service.get_user):
            conv = app.state.chat_coordinator.conversations.create("Uma conversa fictícia")
            question = app.state.chat_coordinator.conversations.add_message(
                conv["id"], "user", "Pergunta fictícia"
            )
            answer = app.state.chat_coordinator.conversations.add_message(
                conv["id"], "assistant", "Resposta fictícia"
            )
        base = f"/api/v1/chat/conversations/{conv['id']}/messages/"
        voted = client.post(base + answer["id"] + "/feedback", json={"rating": "up"})
        print("API_VOTE", voted.status_code, voted.text[:250], flush=True)
        assert voted.status_code == 200
        history = client.get(f"/api/v1/chat/conversations/{conv['id']}")
        assert history.status_code == 200
        assert history.json()["conversation"]["messages"][-1]["metadata"]["user_rating"] == "up"
        assert (
            client.post(base + question["id"] + "/feedback", json={"rating": "down"}).status_code
            == 404
        )
        assert (
            client.post(base + answer["id"] + "/feedback", json={"rating": "invalid"}).status_code
            == 422
        )
        assert (
            client.post(base + "missing" + "/feedback", json={"rating": "down"}).status_code == 404
        )
        removed = client.post(base + answer["id"] + "/feedback", json={"rating": None})
        assert removed.status_code == 200 and removed.json()["rating"] is None
