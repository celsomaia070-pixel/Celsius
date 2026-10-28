"""Saídas do worker Qt e leitura restrita à sessão pareada da janela."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.chat_attachments import AttachmentError
from core.chat_outputs import register_output
from core.desktop_mobile_outputs import DesktopMobileOutputs
from core.resource_access import Principal, bind_principal
from core.settings import Settings


@pytest.fixture
def native_settings(tmp_path, monkeypatch):
    import core.settings as config

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.features.memory = False
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    return settings


def test_delivery_is_lazy_and_rejects_foreign_or_unpublished_outputs(native_settings, tmp_path):
    delivery = DesktopMobileOutputs(native_settings)
    assert not delivery.root.exists()
    with pytest.raises(AttachmentError):
        delivery.download("a" * 32)
    assert not delivery.root.exists()
    source = tmp_path / "saida.md"
    source.write_text("# Resultado", encoding="utf-8")
    store = delivery.get_store()
    own = store.register(source)
    with bind_principal(Principal("other", "user")):
        foreign = store.register(source)
    with pytest.raises(AttachmentError):
        delivery.download(own.id)
    assert delivery.remember([own.public_dict(), foreign.public_dict()])
    assert delivery.download(own.id).path.read_bytes() == source.read_bytes()
    with pytest.raises(AttachmentError):
        delivery.download(foreign.id)
    own.path.unlink()
    with pytest.raises(AttachmentError):
        delivery.download(own.id)


def test_worker_captures_principal_and_emits_outputs_before_completion(
    qapp, native_settings, monkeypatch, tmp_path
):
    import workers.ai_worker as native

    alice = Principal("alice", "user", (("knowledge", ("read", "write")),))
    with bind_principal(alice):
        delivery = DesktopMobileOutputs(native_settings)
        worker = native.AIWorker(
            {"pergunta": "acesse documentos e gere um documento"},
            output_store_factory=delivery.get_store,
        )
    path = tmp_path / "resumo.md"
    path.write_text("# Resumo\nFonte local.", encoding="utf-8")

    def respond(*_args, **_kwargs):
        assert register_output(path) is not None
        return "Documento gerado."

    monkeypatch.setattr(native, "gerar_resposta", respond)
    monkeypatch.setattr(worker, "_emit_switch_notice", lambda: None)
    monkeypatch.setattr(worker, "_emit_slow_model_suggestion", lambda *_args: None)
    events = []
    worker.signals.outputs.connect(lambda files: events.append(("outputs", files)))
    worker.signals.finished.connect(lambda text: events.append(("finished", text)))
    worker.run()
    assert [event[0] for event in events] == ["outputs", "finished"]
    files = delivery.remember(events[0][1])
    assert len(files) == 1
    assert delivery.download(files[0]["id"]).owner_id == alice.id


@pytest.mark.parametrize(
    "message", ["quem é voce?", "olá me diga as suas capacidades", "liste meu estoque"]
)
def test_fast_worker_does_not_initialize_delivery_or_model(
    qapp, native_settings, monkeypatch, message
):
    import workers.ai_worker as native

    forbidden = Mock(side_effect=AssertionError("Caminho pesado acionado"))
    worker = native.AIWorker({"pergunta": message}, output_store_factory=forbidden)
    monkeypatch.setattr(native, "gerar_resposta", forbidden)
    replies = []
    worker.signals.finished.connect(replies.append)
    worker.run()
    assert replies
    forbidden.assert_not_called()


@pytest.mark.parametrize("outcome", ["cancelled", "failed"])
def test_partial_files_are_not_delivered_after_cancel_or_failure(
    qapp, native_settings, monkeypatch, tmp_path, outcome
):
    import workers.ai_worker as native

    delivery = DesktopMobileOutputs(native_settings)
    worker = native.AIWorker(
        {"pergunta": "acesse documentos e gere um documento"},
        output_store_factory=delivery.get_store,
    )
    path = tmp_path / "parcial.md"
    path.write_text("# Parcial", encoding="utf-8")

    def respond(*_args, **_kwargs):
        assert register_output(path) is not None
        if outcome == "cancelled":
            worker.cancel_event.set()
            return "parcial"
        raise RuntimeError("Falha controlada")

    monkeypatch.setattr(native, "gerar_resposta", respond)
    emitted = []
    worker.signals.outputs.connect(emitted.append)
    worker.run()
    assert emitted == []
    assert not native._AI_GENERATION_LOCK.locked()


def test_controller_keeps_outputs_before_finished_and_clears_next_turn(qapp):
    from ui.controllers.worker_controller import WorkerController

    controller = WorkerController()
    captured = {}
    controller.worker_manager = SimpleNamespace(submit_ai_task=lambda **kw: captured.update(kw))
    factory = Mock()
    assert controller.send_message(
        "acesse documentos e gere um documento", output_store_factory=factory
    )
    assert captured["output_store_factory"] is factory
    files = [{"id": "a" * 32, "name": "saida.pdf", "size": 10}]
    captured["on_outputs"](files)
    observed = []
    controller.ai_response_finished.connect(lambda _text: observed.append(controller.last_outputs))
    captured["on_finished"]("Pronto")
    assert observed == [files]
    assert controller.send_message("quem é você?")
    assert controller.last_outputs == []
    captured["on_outputs"](files)
    captured["on_cancelled"]("interrompido")
    assert controller.last_outputs == []
    captured["on_outputs"](files)
    captured["on_error"]("falha")
    assert controller.last_outputs == []


def test_http_callbacks_only_emit_commands_without_modifying_widgets(native_settings, monkeypatch):
    from ui.window import ModernChatWindow

    forbidden = Mock(side_effect=AssertionError("Widget acessado no callback HTTP"))
    emit = Mock()
    window = SimpleNamespace(
        settings=native_settings,
        _ai_busy=False,
        _apply_mode_command=forbidden,
        _apply_task_voice_command=forbidden,
        mobile_command_received=SimpleNamespace(emit=emit),
        _audio_suffix_from_mime=lambda _mime: ".wav",
        _mobile_command_lock=threading.Lock(),
        _mobile_command_pending=False,
    )
    window._queue_mobile_command = lambda message, source: ModernChatWindow._queue_mobile_command(
        window, message, source
    )
    assert ModernChatWindow._queue_mobile_command(window, "modo estoque", "phone")[0]
    window._mobile_command_pending = False
    monkeypatch.setattr(
        "core.mobile_voice.transcribe_mobile_wav", lambda *_args, **_kwargs: "modo estoque"
    )
    assert ModernChatWindow._queue_mobile_voice_command(window, b"wav", "audio/wav")[0]
    assert emit.call_count == 2
    forbidden.assert_not_called()


def test_pending_mobile_message_prevents_duplicate_submission_and_releases_on_failure():
    from ui.window import ModernChatWindow

    emit = Mock()
    window = SimpleNamespace(
        _ai_busy=False,
        _mobile_command_lock=threading.Lock(),
        _mobile_command_pending=False,
        mobile_command_received=SimpleNamespace(emit=emit),
    )
    assert ModernChatWindow._queue_mobile_command(window, "pedido", "phone")[0]
    assert not ModernChatWindow._queue_mobile_command(window, "outro", "phone")[0]
    assert emit.call_count == 1
    window._mobile_command_pending = False
    emit.side_effect = RuntimeError("Janela fechada")
    with pytest.raises(RuntimeError):
        ModernChatWindow._queue_mobile_command(window, "pedido", "phone")
    assert not window._mobile_command_pending
    assert window._mobile_command_lock.acquire(blocking=False)
    window._mobile_command_lock.release()


def test_runtime_attachment_is_unavailable_after_detaching_sink(native_settings, tmp_path):
    from core.mobile_access import MobileAccessRuntime

    runtime = MobileAccessRuntime()
    delivery = DesktopMobileOutputs(native_settings)
    path = tmp_path / "file.md"
    path.write_text("# Documento", encoding="utf-8")
    own = delivery.get_store().register(path)
    delivery.remember([own.public_dict()])
    runtime.set_sink(SimpleNamespace(_download_mobile_output=delivery.download))
    assert runtime.attachment(own.id).path.is_file()
    runtime.close()
    with pytest.raises(ValueError):
        runtime.attachment(own.id)


def test_native_chat_keeps_task_prose_and_adds_registered_download(
    qtbot, native_settings, tmp_path, monkeypatch
):
    from PySide6.QtCore import QUrl
    from ui.chat.chat_view import ModernChatView
    from workers.report_open_worker import ReportOpenWorker

    delivery = DesktopMobileOutputs(native_settings)
    path = tmp_path / "proof.md"
    path.write_text("# Resultado", encoding="utf-8")
    own = delivery.get_store().register(path)
    delivery.remember([own.public_dict()])
    link = "/api/v1/chat/attachments/" + own.id
    # Entrega e clique devem ser testados sem manter efeitos visuais pendentes entre testes.
    monkeypatch.setattr("ui.animations.fade_in", lambda *_args, **_kwargs: None)
    view = ModernChatView()
    qtbot.addWidget(view)
    bubble = view.start_streaming()
    view.append_streaming("Texto da tarefa.")
    shown = view.finish_streaming(
        "Tarefa concluída.", keep_stream=True, delivery_links=f"\n\n[Baixar arquivo 1]({link})"
    )
    assert "Texto da tarefa." in shown and link in shown
    assert view.messages[-1] == ("assistant", shown)
    clicked = []
    view.report_open_requested.connect(clicked.append)
    bubble.content_label.anchorClicked.emit(QUrl(link))
    bubble.content_label.anchorClicked.emit(QUrl(link + "?path=secret"))
    assert clicked == [link]
    worker = ReportOpenWorker(link, attachment_resolver=delivery.download)
    resolved = []
    worker.signals.finished.connect(lambda file_path, error: resolved.append((file_path, error)))
    worker.run()
    assert resolved == [(str(own.path), "")]
