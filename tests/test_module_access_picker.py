"""Module choices use trusted configuration and apply only to the submitted turn."""

import time
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.chat_attachments import AttachmentStore
from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.module_access_context import current_access, module_access_choices
from core.settings import Settings
from core.web_api.chat import router
from core.web_api.events import EventHub


@pytest.fixture
def picker(tmp_path, monkeypatch):
    import core.settings as config

    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "inventory.json",
        memorias_file=tmp_path / "memories.json",
    )
    settings.agent.explicit_module_access = True
    settings.memory.auto_extract_facts = False
    settings.modules.set_enabled(["chat", "settings", "inventory", "knowledge", "reports"])
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    user = SimpleNamespace(id="picker-user", sidebar_preferences={})
    observed = []

    def respond(prompt, **kwargs):
        observed.append(current_access())
        return "Resposta de teste"

    chat = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(settings.data_dir / "conversations"),
        attachment_store=AttachmentStore(
            settings.data_dir / "uploads", allowed_extensions=settings.all_extensions, max_size_mb=1
        ),
        responder=respond,
        ensure_model_ready=MagicMock(),
    )
    app = FastAPI()
    app.state.settings = settings
    app.state.chat_coordinator = chat

    @app.middleware("http")
    async def trusted_test_identity(request, call_next):
        request.state.current_user = user
        return await call_next(request)

    app.include_router(router)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, settings=settings, user=user, chat=chat, seen=observed)
    chat.shutdown()


def finish(picker, job):
    until = time.monotonic() + 3
    while time.monotonic() < until:
        current = picker.chat.get_job(job["id"])
        if current["status"] in {"completed", "failed", "cancelled"}:
            return current
        time.sleep(0.01)
    pytest.fail("isolated chat did not finish")


def ids(picker):
    response = picker.client.get("/chat/access-modules")
    assert response.status_code == 200
    return {item["id"] for item in response.json()["items"]}


def test_catalog_is_independent_of_global_and_personal_sidebar(picker):
    before = ids(picker)
    assert {"inventory", "customers", "suppliers", "agenda", "memory"} <= before
    picker.settings.modules.set_enabled(["chat", "settings"])
    picker.user.sidebar_preferences = {
        "enabled": ["chat", "settings"],
        "sidebar_visible": {"inventory": False},
    }
    assert ids(picker) == before


@pytest.mark.parametrize(
    "feature,source", [("inventory", "inventory"), ("rag", "knowledge"), ("memory", "memory")]
)
def test_feature_disabled_removes_source(picker, feature, source):
    setattr(picker.settings.features, feature, False)
    assert source not in ids(picker)


def test_unready_module_is_not_available(picker, monkeypatch):
    import core.modules as modules

    catalog = tuple(
        replace(i, status="preparing") if i.id == "inventory" else i
        for i in modules.module_catalog()
    )
    monkeypatch.setattr(modules, "module_catalog", lambda: catalog)
    assert "inventory" not in ids(picker)


@pytest.mark.parametrize(
    "source,command",
    [
        ("ESTOQUE", "consulte meu estoque"),
        ("AGENDA", "liste meus compromissos"),
        ("CLIENTES", "liste meus clientes"),
        ("FORNECEDORES", "liste meus fornecedores"),
    ],
)
def test_text_prefix_authorizes_with_neutral_sidebar_only_for_current_request(
    picker, source, command
):
    picker.settings.modules.set_enabled(["chat", "settings"])
    picker.user.sidebar_preferences = {"enabled": ["chat", "settings"]}
    response = picker.client.post(
        "/chat/messages", json={"message": f"acesse {source} e {command}"}
    )
    assert response.status_code == 202
    job = finish(picker, response.json()["job"])
    assert job["status"] == "completed"
    decision = picker.seen[-1]
    assert len(decision.grant.modules) == 1
    assert decision.grant.scope == f"picker-user:{job['conversation_id']}"
    denied = picker.client.post(
        "/chat/messages", json={"message": command, "conversation_id": job["conversation_id"]}
    ).json()["job"]
    assert "Sem permissão" in finish(picker, denied)["response"]
    assert len(picker.seen) == 1
    assert current_access() is None


def test_access_field_cannot_replace_the_spoken_or_written_prefix(picker):
    response = picker.client.post(
        "/chat/messages", json={"message": "Consulte meu estoque", "access_modules": ["inventory"]}
    )
    assert response.status_code == 400
    assert "acesse" in response.json()["detail"]
    assert not picker.seen and not picker.chat.list_conversations()


@pytest.mark.parametrize(
    "values", [["STOCK"], ["inventory", "unknown"], ["inventory"] * 13, "inventory"]
)
def test_invalid_contract_rejected_without_starting_chat(picker, values):
    response = picker.client.post(
        "/chat/messages", json={"message": "Olá", "access_modules": values}
    )
    assert response.status_code == 422
    assert not picker.seen


def test_feature_revocation_cannot_be_bypassed_by_a_prefix(picker, monkeypatch):
    picker.settings.features.inventory = False
    monkeypatch.setattr(picker.chat._executor, "submit", lambda *a: pytest.fail("executor"))
    job = picker.client.post(
        "/chat/messages", json={"message": "acesse ESTOQUE e consulte meu estoque"}
    ).json()["job"]
    assert "Sem permissão" in job["response"] and not picker.seen


def test_work_catalog_remains_available_when_legacy_rollout_is_off(picker):
    expected = picker.client.get("/chat/access-modules").json()
    picker.settings.agent.explicit_module_access = False
    assert picker.client.get("/chat/access-modules").json() == {
        "ok": True,
        "enabled": True,
        "items": expected["items"],
    }
    response = picker.client.post("/chat/messages", json={"message": "quem é voce?"})
    assert response.status_code == 202
    assert finish(picker, response.json()["job"])["response"]


def test_explicit_work_selection_grants_only_selected_module_in_current_request(picker):
    response = picker.client.post(
        "/chat/messages",
        json={
            "message": "Leia meus documentos disponíveis",
            "work_mode": True,
            "work_approval_mode": "approve_for_me",
            "access_modules": ["knowledge"],
        },
    )
    assert response.status_code == 202, response.text
    job = finish(picker, response.json()["job"])
    assert job["work_approval_mode"] == "approve_for_me"
    assert job["access_modules"] == ["knowledge"]
    assert picker.seen and picker.seen[-1].grant.modules == {"knowledge"}
    follow_up = picker.client.post(
        "/chat/messages",
        json={
            "conversation_id": job["conversation_id"],
            "message": "Leia meus documentos disponíveis",
        },
    )
    assert follow_up.status_code == 202
    next_job = finish(picker, follow_up.json()["job"])
    assert "Sem permissão" in next_job["response"]


def test_autonomy_cannot_be_enabled_for_ordinary_chat(picker):
    response = picker.client.post(
        "/chat/messages", json={"message": "Oi", "work_approval_mode": "full_access"}
    )
    assert response.status_code == 400
    assert not picker.seen
