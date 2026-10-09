"""Native worker and UI contracts, kept separate from API test processes."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.module_access_context import current_access
from core.settings import Settings


def test_worker_tags_restored_access_before_delivering_answer(desktop_settings, monkeypatch):
    import workers.ai_worker as native
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_checkpoint import capture_access, restore_access
    from core.module_access_context import bind_module_access, permitted_modules

    scope = "native-conversation"
    granted = decide_module_access(
        parse_module_access("acesse ESTOQUE e consulte"),
        scope=scope,
        permitted_modules=permitted_modules(desktop_settings),
    )
    with bind_module_access(granted):
        record = capture_access(mode="estoque")

    def responder(prompt, **kwargs):
        restored = restore_access(record, settings=desktop_settings)
        with bind_module_access(restored):
            return "RESPOSTA_PRIVADA_TESTE"

    monkeypatch.setattr(native, "gerar_resposta", responder)
    worker = native.AIWorker({"pergunta": "AUTORIZAR ABCD1234", "approval_scope": scope})
    monkeypatch.setattr(worker, "_prepare_attachments", lambda: None)
    monkeypatch.setattr(worker, "_emit_switch_notice", lambda: None)
    metadata = []
    delivered = []
    worker.signals.access.connect(metadata.append)
    worker.signals.finished.connect(lambda reply: delivered.append((reply, list(metadata))))
    worker.run()
    assert delivered[0][0] == "RESPOSTA_PRIVADA_TESTE"
    assert delivered[0][1][-1]["access_modules"] == ["inventory"]
    assert current_access() is None


@pytest.fixture
def desktop_settings(tmp_path, monkeypatch):
    import core.settings as settings_module

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.features.memory = True
    monkeypatch.setattr(settings_module, "get_settings", lambda: settings)
    return settings


def forbidden(*args, **kwargs):
    pytest.fail("UI or worker entered an unnecessary resource")


def test_preparation_is_included_in_native_detailed_deadline(desktop_settings, monkeypatch):
    import core.operation_control as control
    import workers.ai_worker as native

    clock = [100.0]
    monkeypatch.setattr(control, "monotonic", lambda: clock[0])
    worker = native.AIWorker({"pergunta": "Explique byte em detalhes"})
    monkeypatch.setattr(worker, "_prepare_attachments", lambda: clock.__setitem__(0, 341))
    monkeypatch.setattr(worker, "_load_turn_memory", forbidden)
    errors = []
    worker.signals.error.connect(errors.append)
    worker.run()
    assert len(errors) == 1 and "Limite de tempo" in errors[0]
    assert not native._AI_GENERATION_LOCK.locked()


@pytest.mark.parametrize(
    "text",
    [
        "TAREFA: Olá, consulte meu estoque",
        "quem é voce?",
        "olá me diga as suas capacidades",
        "acesse ESTOQUE",
        "o projeto celsius faz parte da incubadora do TecUnimar?",
    ],
)
def test_worker_fast_reply_skips_attachments_memory_and_generation(
    desktop_settings, monkeypatch, text
):
    import workers.ai_worker as native

    worker = native.AIWorker({"pergunta": text, "load_turn_memory": True})
    monkeypatch.setattr(worker, "_prepare_attachments", forbidden)
    monkeypatch.setattr(worker, "_load_turn_memory", forbidden)
    monkeypatch.setattr(worker, "_run_bound", forbidden)
    replies = []
    metadata = []
    worker.signals.finished.connect(replies.append)
    worker.signals.access.connect(metadata.append)
    worker.run()
    assert len(replies) == 1
    assert metadata[0]["access_policy"] == 1
    assert current_access() is None


def test_worker_denial_precedes_processing_uploaded_content(desktop_settings, monkeypatch):
    import workers.ai_worker as native

    worker = native.AIWorker(
        {
            "pergunta": "Preencha o anexo com dados do meu estoque",
            "anexos": [("missing.docx", "form.docx")],
        }
    )
    monkeypatch.setattr(worker, "_prepare_attachments", forbidden)
    replies = []
    worker.signals.finished.connect(replies.append)
    worker.run()
    assert "Sem permissão para acessar ESTOQUE" in replies[0]
    assert not native._AI_GENERATION_LOCK.locked()


def test_cancel_before_worker_preflight_preserves_cancellation(desktop_settings, monkeypatch):
    import workers.ai_worker as native

    worker = native.AIWorker({"pergunta": "Consulte meu estoque"})
    worker.cancel_event.set()
    monkeypatch.setattr(worker, "_prepare_attachments", forbidden)
    cancelled = []
    finished = []
    worker.signals.cancelled.connect(cancelled.append)
    worker.signals.finished.connect(finished.append)
    worker.run()
    assert len(cancelled) == 1
    assert finished == []
    assert current_access() is None


def test_worker_restores_access_and_lock_on_generation_failure(desktop_settings, monkeypatch):
    import workers.ai_worker as native

    worker = native.AIWorker({"pergunta": "acesse ESTOQUE e consulte meu estoque"})
    monkeypatch.setattr(worker, "_prepare_attachments", lambda: None)
    monkeypatch.setattr(worker, "_load_turn_memory", lambda: None)

    def fail(*args, **kwargs):
        assert current_access().grant.modules == {"inventory"}
        raise RuntimeError("isolated generation failure")

    monkeypatch.setattr(native, "gerar_resposta", fail)
    errors = []
    worker.signals.error.connect(errors.append)
    worker.run()
    assert errors
    assert not native._AI_GENERATION_LOCK.locked()
    assert current_access() is None


def test_desktop_main_thread_does_not_search_memory_agenda_or_semantic_agents(
    desktop_settings, monkeypatch
):
    import ui.window as window_module
    import ai.agents as agents

    monkeypatch.setattr(agents, "classificar_tarefa", forbidden)
    monkeypatch.setattr(window_module, "get_agenda_service", forbidden)
    manager = SimpleNamespace(
        get_memories_for_ai=forbidden,
        get_conversation=lambda conv_id: {
            "messages": [{"role": "user", "content": "Explique energia solar", "metadata": {}}]
        },
        get_history_for_ai=forbidden,
    )
    worker = MagicMock()
    worker.send_message.return_value = True
    window = SimpleNamespace(
        settings=desktop_settings,
        conversation_manager=manager,
        _current_conv_id="a",
        _memories_enabled=True,
        _work_mode_enabled=True,
        worker_controller=worker,
        input_area=MagicMock(),
        _selected_agent_mode=lambda: "assistente",
    )
    window._build_system_prompt = lambda: window_module.ModernChatWindow._build_system_prompt(
        window
    )
    window_module.ModernChatWindow._start_ai_response(window, "Explique energia solar")
    arguments = worker.send_message.call_args.kwargs
    assert arguments["memories"] == []
    assert arguments["work_agents"] == []
    assert arguments["load_turn_memory"] is True
    assert "CONFIDENTIAL" not in arguments["system_prompt"]


def test_desktop_does_not_extract_memory_without_current_access(desktop_settings):
    from ui.window import ModernChatWindow

    window = SimpleNamespace(
        settings=desktop_settings,
        worker_controller=SimpleNamespace(
            last_access_metadata={"access_policy": 1, "access_scope": "a", "access_modules": []}
        ),
        conversation_manager=SimpleNamespace(get_conversation=forbidden),
    )
    ModernChatWindow._kick_memory_extraction(window)


def test_worker_only_searches_memory_when_relevant_and_granted(desktop_settings, monkeypatch):
    import core.memory as memory
    import workers.ai_worker as native
    from core.module_access_context import bind_module_access, preflight_access

    monkeypatch.setattr(memory, "get_memory_service", forbidden)
    worker = native.AIWorker({"pergunta": "Explique energia solar", "load_turn_memory": True})
    for text in ("Explique energia solar", "acesse ESTOQUE e consulte meu estoque"):
        decision = preflight_access(text, settings=desktop_settings, scope="a")
        with bind_module_access(decision):
            worker._load_turn_memory()


def test_navigation_cannot_change_active_reply_scope():
    from ui.window import ModernChatWindow

    window = SimpleNamespace(_ai_busy=True, _current_conv_id="original", conversation_manager=None)
    ModernChatWindow._switch_conversation(window, "other")
    ModernChatWindow._new_conversation(window)
    assert window._current_conv_id == "original"


def test_desktop_fact_extraction_keeps_worker_scope_and_excludes_assistant_claims(
    desktop_settings, monkeypatch
):
    import core.memory as memory
    from core.module_access_context import access_metadata, preflight_access
    from ui.window import ModernChatWindow

    desktop_settings.memory.auto_extract_facts = True
    text = "acesse MEMÓRIAS e memorize que eu sou professor"
    decision = preflight_access(text, settings=desktop_settings, scope="a")
    metadata = access_metadata(decision)
    messages = [
        {"role": "user", "content": text, "metadata": metadata},
        {"role": "assistant", "content": "Unverified assistant claim", "metadata": metadata},
    ]
    captured = []
    monkeypatch.setattr(
        memory,
        "extract_and_store_async",
        lambda messages, **kw: captured.append((messages, current_access().grant)),
    )
    window = SimpleNamespace(
        settings=desktop_settings,
        _memories_enabled=True,
        _current_conv_id="a",
        worker_controller=SimpleNamespace(last_access_metadata=metadata),
        conversation_manager=SimpleNamespace(get_conversation=lambda cid: {"messages": messages}),
    )
    ModernChatWindow._kick_memory_extraction(window)
    assert captured == [([{"role": "user", "content": text}], decision.grant)]
    assert current_access() is None
