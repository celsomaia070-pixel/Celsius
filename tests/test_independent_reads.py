"""Consultas exatas não esperam inferência nem perdem autorização, ordem ou limites."""

import threading
import time
from types import SimpleNamespace

import pytest

from core.chat_service import ChatBusyError, ChatCoordinator, ChatNotFoundError
from core.operation_control import check_control
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.turn_routing import plan_turn
from core.web_api.events import EventHub


def wait(chat, job):
    # Hosted Windows runners run the full coverage suite under contention.
    # Keep a finite wait without assuming a fast scheduler.
    limit = time.monotonic() + 15
    while time.monotonic() < limit:
        state = chat.get_job(job["id"])
        if state["status"] in {"completed", "cancelled", "failed"}:
            return state
        time.sleep(0.005)
    pytest.fail("Consulta não terminou")


def coordinator(tmp_path, monkeypatch, responder=None, **limits):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.features.memory = False
    settings.modules.set_enabled(["chat", "settings"])
    monkeypatch.setattr("core.settings._settings", settings)
    return ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda _: pytest.fail("Consulta não pode carregar modelo"),
        **limits,
    )


def test_real_read_route_ignores_full_heavy_queue_without_model(tmp_path, monkeypatch):
    import ai.engine as engine
    from ai.tool_result import ToolResult

    entered, release = threading.Event(), threading.Event()
    calls = []

    def responder(prompt, **kwargs):
        if prompt["pergunta"] == "Explique energia solar":
            entered.set()
            assert release.wait(3)
            return "Resposta demorada"
        return engine.gerar_resposta(prompt, **kwargs)

    chat = coordinator(tmp_path, monkeypatch, responder, queue_limit=1, queue_per_identity=1)
    chat._ensure_model_ready_callback = lambda _: None
    monkeypatch.setattr(chat, "_load_memories", lambda *a: pytest.fail("memória"))
    monkeypatch.setattr(engine, "loop_react", lambda *a, **k: pytest.fail("ReAct"))
    monkeypatch.setattr(
        "ai.tools.executar_ferramenta",
        lambda name, args, **kwargs: (
            calls.append((name, args)) or ToolResult.success(name, "Agenda sintética")
        ),
    )
    try:
        heavy = chat.submit(message="Explique energia solar")
        assert entered.wait(2)
        active = chat._active_job_id
        read = wait(chat, chat.submit(message="Acesse, agenda e liste todos os compromissos"))
        assert read["status"] == "completed" and read["lane"] == "read"
        assert calls == [("listar_agenda", {"todos": True})]
        assert chat.get_job(heavy["id"])["status"] == "running"
        assert chat._active_job_id == active == heavy["id"]
        assert read["timings"]["model_state"] == "not_used"
        assert "agenda_read" in read["timings"]["phases_ms"]
        denied = chat.submit(message="Liste todos os compromissos")
        assert denied["status"] == "completed" and "Sem permissão" in denied["response"]
        assert len(calls) == 1
        with pytest.raises(ChatBusyError):
            chat.submit(
                message="Acesse agenda e liste todos os compromissos",
                conversation_id=heavy["conversation_id"],
            )
        chat.cancel(heavy["id"])
        release.set()
        assert wait(chat, heavy)["status"] == "cancelled"
    finally:
        release.set()
        chat.shutdown()


@pytest.mark.parametrize(
    "text",
    [
        "Acesse estoque e gere um relatório em PDF",
        "Pesquise notícias de IA",
        "Abra o YouTube em Tim Maia",
        "Acesse agenda e exclua todos os compromissos",
        "Acesse memórias e procure TecUnimar",
        "Acesse agenda e liste os compromissos e envie por email",
    ],
)
def test_heavy_or_compound_actions_cannot_use_read_lane(text):
    assert not plan_turn(text).independent_read("executor")


def test_read_queue_is_bounded_and_cancel_removes_backlog(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    calls = []

    def responder(prompt, **kwargs):
        calls.append(prompt["pergunta"])
        if len(calls) == 1:
            entered.set()
            assert release.wait(15)
        return "Consulta concluída"

    chat = coordinator(tmp_path, monkeypatch, responder, read_queue_limit=2)
    try:
        first = chat.submit(message="Acesse agenda e liste todos os compromissos")
        assert entered.wait(2)
        for _ in range(8):
            queued = chat.submit(message="Acesse clientes e liste todos os clientes")
            with pytest.raises(ChatBusyError, match="Limite"):
                chat.submit(message="Acesse fornecedores e liste todos os fornecedores")
            assert chat.cancel(queued["id"])["status"] == "cancelled"
            assert len(chat._read_pending) == 0
        survivor = chat.submit(message="Acesse fornecedores e liste todos os fornecedores")
        release.set()
        assert wait(chat, first)["status"] == wait(chat, survivor)["status"] == "completed"
        assert len(calls) == 2 and not chat._read_pending
    finally:
        release.set()
        chat.shutdown()


def test_read_failure_and_running_cancel_release_lane(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    count = []

    def responder(prompt, **kwargs):
        count.append(1)
        if len(count) == 1:
            entered.set()
            assert release.wait(3)
            check_control()
        if len(count) == 2:
            raise RuntimeError("Falha local controlada")
        return "Leitura recuperada"

    chat = coordinator(tmp_path, monkeypatch, responder)
    try:
        first = chat.submit(message="Acesse agenda e liste todos os compromissos")
        assert entered.wait(2)
        second = chat.submit(message="Acesse clientes e liste todos os clientes")
        chat.cancel(first["id"])
        release.set()
        assert wait(chat, first)["status"] == "cancelled"
        assert wait(chat, second)["status"] == "failed"
        assert (
            wait(chat, chat.submit(message="Acesse fornecedores e liste todos os fornecedores"))[
                "status"
            ]
            == "completed"
        )
    finally:
        release.set()
        chat.shutdown()


def test_queued_read_rechecks_permissions_and_owner(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    calls = []
    user = SimpleNamespace(
        id="alpha",
        is_active=True,
        role=SimpleNamespace(value="user"),
        module_permissions={"agenda": ["read"]},
        module_permissions_version=1,
    )

    def responder(prompt, **kwargs):
        calls.append(1)
        entered.set()
        assert release.wait(3)
        return "Resultado não deve ser publicado após revogação"

    chat = coordinator(tmp_path, monkeypatch, responder)
    try:
        with bind_principal(Principal("alpha", "user"), lambda _: user):
            first = chat.submit(message="Acesse agenda e liste todos os compromissos")
            assert entered.wait(2)
            second = chat.submit(message="Acesse agenda e liste todos os compromissos")
        with bind_principal(Principal("beta", "user")), pytest.raises(ChatNotFoundError):
            chat.cancel(second["id"])
        user.module_permissions = {"agenda": []}
        release.set()
        with bind_principal(Principal("alpha", "user")):
            assert wait(chat, first)["status"] == wait(chat, second)["status"] == "failed"
        assert len(calls) == 1
    finally:
        release.set()
        chat.shutdown()


def test_shutdown_cancels_both_lanes(tmp_path, monkeypatch):
    model_entered, read_entered, release = threading.Event(), threading.Event(), threading.Event()

    def responder(prompt, **kwargs):
        (read_entered if prompt["_local_read_only"] else model_entered).set()
        assert release.wait(3)
        check_control()

    chat = coordinator(tmp_path, monkeypatch, responder)
    chat._ensure_model_ready_callback = lambda _: None
    try:
        model = chat.submit(message="Explique energia solar")
        assert model_entered.wait(2)
        read = chat.submit(message="Acesse agenda e liste todos os compromissos")
        assert read_entered.wait(2)
        queued = chat.submit(message="Acesse clientes e liste todos os clientes")
        chat.shutdown()
        assert chat.get_job(queued["id"])["status"] == "cancelled"
        release.set()
        assert wait(chat, model)["status"] == wait(chat, read)["status"] == "cancelled"
    finally:
        release.set()
        chat.shutdown()
