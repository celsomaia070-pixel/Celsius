"""Explicit task cancellation is durable, observable and safe across legacy checkpoints."""

import copy
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from ai.task_runtime import (
    TaskPausedError,
    TaskSession,
    _executar_com_continuacao,
    handle_task_command,
)
from core.agent_tasks import AgentTaskStore
from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.settings import Settings
from core.sqlite_store import connect
from core.web_api import EventHub, create_app


@pytest.fixture
def web(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.agent.explicit_module_access = False
    cfg.mobile.pairing_token = "synthetic-task-cancel-token"
    cfg.voice.enabled = cfg.features.memory = cfg.decision.enabled = False
    hub = EventHub()
    chat = ChatCoordinator(
        settings=cfg,
        event_hub=hub,
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=lambda *_a, **_k: "RESPOSTA_FICTICIA",
        ensure_model_ready=lambda _: None,
    )
    app = create_app(settings=cfg, event_hub=hub, chat_coordinator=chat)
    with TestClient(app) as client:
        yield SimpleNamespace(
            settings=cfg,
            client=client,
            store=AgentTaskStore(cfg.data_dir / "agent_tasks.db"),
            headers={"Authorization": "Bearer synthetic-task-cancel-token"},
        )


def task(web, *, status="running"):
    value = web.store.create(
        "conversation-a", {"pergunta": "TAREFA: leitura ficticia"}, mode="executor"
    )
    value["status"] = status
    web.store.save(value)
    return value


def cancel(web, value, *, scope="conversation-a"):
    return web.client.post(
        f"/api/v1/agents/tasks/{value['id']}/cancel",
        params={"scope": scope},
        headers=web.headers,
    )


def test_api_cancel_closes_a_legacy_checkpoint_and_the_executor_sees_it(web):
    value = task(web)
    session = TaskSession(web.store, copy.deepcopy(value), settings=web.settings)
    assert cancel(web, value).status_code == 200
    saved = web.store.get(value["id"], value["scope"])
    assert saved["status"] == "cancelled"
    assert saved.get("authorization_closed") is True
    assert session.cancelled() is True


def test_cancelled_legacy_checkpoint_stops_before_the_next_boundary(web):
    value = task(web)
    session = TaskSession(web.store, copy.deepcopy(value), settings=web.settings)
    closed = copy.deepcopy(value)
    closed.update(status="cancelled", authorization_closed=True)
    web.store.save(closed)
    with pytest.raises(TaskPausedError):
        session.check()
    assert session.task["status"] == "cancelled"


def test_stale_worker_save_cannot_reopen_an_explicitly_cancelled_task(web):
    value = task(web)
    stale = copy.deepcopy(value)
    assert cancel(web, value).status_code == 200
    stale.update(status="running", result="RESULTADO_DA_ETAPA_JA_INICIADA")
    web.store.save(stale)
    saved = web.store.get(value["id"], value["scope"])
    assert saved["status"] == "cancelled"
    assert saved["result"] == "RESULTADO_DA_ETAPA_JA_INICIADA"
    assert saved.get("authorization_closed") is True


@pytest.mark.parametrize("status", ["completed", "failed"])
def test_api_cancel_preserves_finished_tasks_and_their_results(web, status):
    value = task(web, status=status)
    value["result"] = "RESULTADO_FICTICIO_JA_ENCERRADO"
    web.store.save(value)
    saved = web.store.get(value["id"], value["scope"])
    response = cancel(web, value)
    assert response.status_code == 200
    assert web.store.get(value["id"], value["scope"]) == saved


def test_api_cancel_cannot_read_or_change_another_conversation(web):
    value = task(web)
    before = web.store.get(value["id"], value["scope"])
    assert cancel(web, value, scope="conversation-b").status_code == 404
    assert web.store.get(value["id"], value["scope"]) == before


def test_cancel_is_idempotent_after_the_control_has_closed(web):
    value = task(web)
    assert cancel(web, value).status_code == 200
    before = web.store.get(value["id"], value["scope"])
    assert cancel(web, value).status_code == 200
    assert web.store.get(value["id"], value["scope"]) == before


def test_a_pending_cancel_does_not_start_a_second_synthetic_tool(web, monkeypatch):
    import ai.tools as tools
    import core.decisions as decisions
    import core.tool_policy as policy

    entered, release = threading.Event(), threading.Event()
    effects = []
    name = "ler_ficticio_cancelamento"
    definition = tools.Ferramenta(
        name,
        "Leitura ficticia",
        {
            "type": "object",
            "properties": {"position": {"type": "integer"}},
            "required": ["position"],
        },
        lambda **_: None,
    )
    monkeypatch.setattr(tools, "obter_ferramenta", lambda _: definition)
    monkeypatch.setitem(
        policy._POLICIES, name, policy.ToolPolicy(policy.Risk.READ, "Leitura ficticia")
    )
    monkeypatch.setattr(decisions, "get_decision_client", lambda: SimpleNamespace(enabled=False))

    def execute(_name, arguments, **_kwargs):
        effects.append(arguments["position"])
        if arguments["position"] == 1:
            entered.set()
            assert release.wait(5)
        return "LEITURA_FICTICIA_OK"

    monkeypatch.setattr(tools, "executar_ferramenta", execute)
    value = task(web)
    session = TaskSession(web.store, value, settings=web.settings)
    session.queue(
        [],
        [
            {"id": str(index), "function": {"name": name, "arguments": {"position": index}}}
            for index in (1, 2)
        ],
        {name},
    )
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(session.drain)
        try:
            assert entered.wait(3)
            assert cancel(web, value).status_code == 200
        finally:
            release.set()
        stopped = False
        try:
            pending.result(timeout=5)
        except TaskPausedError:
            stopped = True
    assert effects == [1]
    assert stopped
    saved = web.store.get(value["id"], value["scope"])
    assert saved["status"] == "cancelled"
    assert saved["steps"][0]["status"] == "succeeded"
    assert saved["steps"][1]["status"] == "planned"


def test_legacy_model_loop_receives_checkpoint_cancellation(web):
    value = task(web)
    session = TaskSession(web.store, value, settings=web.settings)
    observed = []

    def loop(_prompt, *, should_cancel, **_kwargs):
        assert cancel(web, value).status_code == 200
        observed.append(bool(should_cancel and should_cancel()))
        return "LEITURA_FICTICIA", []

    with pytest.raises(TaskPausedError):
        _executar_com_continuacao(value, session, loop=loop)
    assert observed == [True]


def test_terminal_completion_wins_when_it_commits_before_the_cancel(web, monkeypatch):
    import core.web_api.agents as routes

    value = task(web)
    original_get = web.store.get
    read = threading.Event()

    def observe_get(*args, **kwargs):
        result = original_get(*args, **kwargs)
        read.set()
        return result

    monkeypatch.setattr(web.store, "get", observe_get)
    monkeypatch.setattr(routes, "_store", lambda _request: web.store)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with connect(web.store.path) as db:
            db.execute("BEGIN IMMEDIATE")
            pending = executor.submit(cancel, web, value)
            read.wait(0.5)
            finished = copy.deepcopy(value)
            finished.update(status="completed", result="FIM_FICTICIO_CONFIRMADO")
            db.execute(
                "UPDATE agent_tasks SET checkpoint=? WHERE id=?",
                (json.dumps(finished), value["id"]),
            )
        assert pending.result(timeout=5).status_code == 200
    saved = original_get(value["id"], value["scope"])
    assert saved["status"] == "completed"
    assert saved["result"] == "FIM_FICTICIO_CONFIRMADO"


def test_request_cancel_rolls_back_when_persistence_fails(web, monkeypatch):
    import core.agent_tasks as tasks

    value = task(web)
    before = web.store.get(value["id"], value["scope"])
    original = tasks.connect

    @contextmanager
    def failed_commit(*args, **kwargs):
        with original(*args, **kwargs) as db:
            yield db
            raise OSError("FALHA_FICTICIA_ANTES_DO_COMMIT")

    with monkeypatch.context() as patch:
        patch.setattr(tasks, "connect", failed_commit)
        with pytest.raises(OSError, match="FALHA_FICTICIA"):
            web.store.request_cancel(value["id"], value["scope"])
    assert web.store.get(value["id"], value["scope"]) == before


def test_explicit_chat_cancel_closes_legacy_task_without_model_or_resume(web):
    value = task(web)
    loop = Mock(side_effect=AssertionError("MODEL_MUST_NOT_RUN"))
    for command in (f"CANCELAR TAREFA {value['id']}", f"RETOMAR {value['id']}"):
        handle_task_command(
            {"pergunta": command, "approval_scope": value["scope"]},
            settings=web.settings,
            loop=loop,
        )
    saved = web.store.get(value["id"], value["scope"])
    assert saved["status"] == "cancelled"
    assert saved.get("authorization_closed") is True
    loop.assert_not_called()


def test_explicit_chat_cancel_preserves_an_already_completed_task(web):
    value = task(web, status="completed")
    value["result"] = "RESULTADO_FICTICIO_PRESERVADO"
    web.store.save(value)
    before = web.store.get(value["id"], value["scope"])
    loop = Mock(side_effect=AssertionError("MODEL_MUST_NOT_RUN"))
    handle_task_command(
        {"pergunta": f"CANCELAR TAREFA {value['id']}", "approval_scope": value["scope"]},
        settings=web.settings,
        loop=loop,
    )
    assert web.store.get(value["id"], value["scope"]) == before
    loop.assert_not_called()


def test_api_cancel_cannot_be_reopened_by_a_legacy_resume_command(web):
    value = task(web)
    assert cancel(web, value).status_code == 200
    loop = Mock(side_effect=AssertionError("MODEL_MUST_NOT_RUN"))
    handle_task_command(
        {"pergunta": f"RETOMAR {value['id']}", "approval_scope": value["scope"]},
        settings=web.settings,
        loop=loop,
    )
    assert web.store.get(value["id"], value["scope"])["status"] == "cancelled"
    loop.assert_not_called()
