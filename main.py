import contextlib
import faulthandler
import json
import logging
import os
import signal
import sys
import threading  # noqa: F401 (usado em enumerate/main_thread)
import traceback
from pathlib import Path

VERSION = "1.0.0"
logger = logging.getLogger(__name__)
_FAULT_LOG_STREAM = None

BANNER = r"""
   _____ _                            _
  / ____| |                          | |
 | |    | |__   ___  _ __   ___  _ __| |_ ___ _ __
 | |    | '_ \ / _ \| '_ \ / _ \| '__| __/ _ \ '__|
 | |____| | | | (_) | | | | (_) | |  | ||  __/ |
  \_____|_| |_|\___/|_| |_|\___/|_|   \__\___|_|
                                        v{version}
"""


def _safe_print(message: str) -> None:
    """Escreve só quando o executável atual tem console utilizável."""

    stream = getattr(sys, "stdout", None)
    if stream is None:
        return
    with contextlib.suppress(AttributeError, OSError):
        print(message, file=stream)


def _enable_faulthandler(log_path: str | Path | None = None) -> None:
    """Ativa o diagnóstico nativo de travamentos em executáveis de console e janela."""

    global _FAULT_LOG_STREAM
    if faulthandler.is_enabled():
        return
    stream = getattr(sys, "stderr", None)
    try:
        if stream is None and log_path is not None:
            path = Path(log_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            _FAULT_LOG_STREAM = path.open("a", encoding="utf-8")
            stream = _FAULT_LOG_STREAM
        if stream is not None:
            faulthandler.enable(file=stream, all_threads=True)
    except (AttributeError, OSError, RuntimeError):
        _FAULT_LOG_STREAM = None


def _print_banner() -> None:
    _safe_print(BANNER.format(version=VERSION))


def _self_test_report_path() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    base_dir = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    return base_dir / "Celsius" / "logs" / "self-test.json"


def _write_self_test_report(
    result: dict,
    *,
    report_path: str | Path | None = None,
) -> Path:
    path = Path(report_path) if report_path is not None else _self_test_report_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def _start_health_check(app, model_id: str, settings):
    """Inicia a verificação periódica da saúde do modelo LLM."""
    from PySide6.QtCore import QTimer

    from core.llama_cpp import get_llama_manager
    from core.model_health import ModelHealthMonitor

    manager = get_llama_manager()

    monitor = ModelHealthMonitor(manager, settings)
    timer = QTimer(app)
    timer.timeout.connect(monitor.tick)
    timer.start(300000)
    timer.monitor = monitor
    app.aboutToQuit.connect(monitor.close)
    return timer


def run_self_test() -> int:
    """Valida o modo congelado sem iniciar o modelo nem abrir a interface."""
    required_modules = (
        "ai.engine",
        "ai.react",
        "ai.tools",
        "core.agenda",
        "core.charts",
        "core.chat_attachments",
        "core.chat_service",
        "core.container",
        "core.conversations",
        "core.inventory",
        "core.logging_config",
        "core.mobile_access",
        "core.notifications",
        "core.telemetry",
        "core.web_api.app",
        "core.web_api.server",
        "processors.pdf",
        "ui.window",
        "workers.ai_worker",
        "workers.mic_worker",
        "workers.tts_worker",
    )
    imported = []
    current_step = "loading settings"
    try:
        from core.settings import get_settings

        settings = get_settings()
        current_step = "enabling crash diagnostics"
        _enable_faulthandler(settings.logs_dir / "fault.log")
        for module_name in required_modules:
            current_step = f"importing {module_name}"
            __import__(module_name)
            imported.append(module_name)

        current_step = "checking writable directories"
        for directory in (settings.base_dir, settings.data_dir, settings.logs_dir):
            directory.mkdir(parents=True, exist_ok=True)
        marker = settings.data_dir / ".celsius-write-test"
        marker.write_text("ok", encoding="utf-8")
        marker.unlink()

        current_step = "checking configured model"
        model_path = settings.get_model_path(settings.model.llm_model)
        model_loaded = False
        if getattr(sys, "frozen", False) and model_path.is_file():
            current_step = "loading configured model"
            from core.llama_cpp import get_llama_manager

            manager = get_llama_manager()
            try:
                model_loaded = manager.start(
                    model_id=settings.model.llm_model,
                    n_gpu_layers=settings.model.n_gpu_layers,
                    n_ctx=settings.model.num_ctx,
                    n_batch=settings.model.n_batch,
                    n_threads=settings.model.n_threads,
                )
                if not model_loaded:
                    raise RuntimeError("O gerenciador local recusou o carregamento do modelo.")
            finally:
                manager.stop()

        result = {
            "ok": True,
            "version": VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
            "base_dir": str(settings.base_dir),
            "data_dir": str(settings.data_dir),
            "resources_dir": str(settings.resources_dir),
            "model_id": settings.model.llm_model,
            "model_available": model_path.is_file(),
            "model_loaded": model_loaded,
            "model_path": str(model_path),
            "imports": imported,
        }
        _write_self_test_report(result)
        _safe_print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        result = {
            "ok": False,
            "version": VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
            "step": current_step,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "imports": imported,
            "traceback": traceback.format_exc(),
        }
        with contextlib.suppress(Exception):
            _write_self_test_report(result)
        _safe_print(json.dumps(result, ensure_ascii=False))
        return 1


def main():
    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    from core.settings import get_settings
    from ui.startup_status import StartupStatus
    from ui.window import ModernChatWindow
    from workers.startup_worker import StartupController

    _print_banner()

    settings = get_settings()
    _enable_faulthandler(settings.logs_dir / "fault.log")

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = ModernChatWindow(start_services=False)
    startup_status = StartupStatus(window)
    window.statusBar().addWidget(startup_status, 1)
    startup = StartupController(settings, parent=app)
    startup_status.cancel_requested.connect(startup.cancel)
    startup_status.retry_requested.connect(startup.start)
    startup.status.connect(startup_status.label.setText)
    dialogs = []
    health_timer = None

    def _ask_model_download(model):
        size_text = f" aproximadamente {model.size_gb:.1f} GB" if model else ""
        dialog = QMessageBox(window)
        dialog.setWindowTitle("Baixar modelo local")
        dialog.setText(
            "O modelo de inteligencia artificial ainda nao esta instalado.\n\n"
            f"O Celsius precisa baixar{size_text} pela internet "
            "(o suporte visual pode exigir um arquivo adicional). "
            "O download sera salvo somente neste computador.\n\n"
            "Deseja iniciar agora?"
        )
        dialog.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
        dialog.setDefaultButton(QMessageBox.No)
        dialogs.append(dialog)
        dialog.finished.connect(lambda answer: startup.confirm_download(answer == QMessageBox.Yes))
        dialog.open()

    def state_changed(state, message):
        nonlocal health_timer
        window._startup_state = state
        startup_status.set_state(state, message)
        if state != "preparing":
            for dialog in dialogs:
                dialog.reject()
            dialogs.clear()
        if state == "ready":
            from core.mobile_access import get_mobile_runtime

            runtime = get_mobile_runtime()
            window._mobile_server = runtime.server
            runtime.set_sink(window)
            if health_timer is None:
                health_timer = _start_health_check(app, settings.model.llm_model, settings)

    startup.download_requested.connect(_ask_model_download, Qt.ConnectionType.QueuedConnection)
    startup.state_changed.connect(state_changed, Qt.ConnectionType.QueuedConnection)
    window.closing.connect(startup.close)
    app.aboutToQuit.connect(startup.close)
    window.show()
    # O event loop desenha a janela antes de começar qualquer carga nativa.
    QTimer.singleShot(0, startup.start)

    signal.signal(signal.SIGINT, lambda *_: app.quit())

    result = app.exec()
    startup.close()
    startup.wait(timeout=1)

    for thread in threading.enumerate():
        if thread is threading.main_thread() or not thread.is_alive():
            continue
        # Threads criadas por libs nativas podem aparecer como "dummy threads";
        # join() nelas levanta RuntimeError e derrubava o encerramento.
        try:
            thread.join(timeout=1.0)
        except RuntimeError:
            continue

    return result


if __name__ == "__main__":
    try:
        if "--self-test" in sys.argv:
            sys.exit(run_self_test())
        sys.exit(main())
    except Exception as exc:
        if logging.getLogger().handlers:
            logger.exception("Fatal application error")
        result = {
            "ok": False,
            "version": VERSION,
            "frozen": bool(getattr(sys, "frozen", False)),
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
        }
        with contextlib.suppress(Exception):
            _write_self_test_report(
                result,
                report_path=_self_test_report_path().with_name("startup-error.json"),
            )
        _safe_print(json.dumps(result, ensure_ascii=False))
        sys.exit(1)
