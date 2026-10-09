"""Coordena início/cancelamento em worker e solicita decisões somente pela thread Qt."""

from __future__ import annotations

import logging
import threading
from time import monotonic

from PySide6.QtCore import QObject, Signal

from core.operation_control import OperationCancelled, bind_control, check_control

logger = logging.getLogger(__name__)


class StartupController(QObject):
    status = Signal(str)
    state_changed = Signal(str, str)
    download_requested = Signal(object)

    def __init__(self, settings, parent=None, context_factory=None):
        super().__init__(parent)
        if context_factory is None:
            from core.app_context import CelsiusAppContext

            context_factory = CelsiusAppContext
        self.context = context_factory(
            settings=settings, status=self._status, confirm_download=self._request_download
        )
        self.state = "idle"
        self._cancel = threading.Event()
        self._closed = threading.Event()
        self._decision = threading.Event()
        self._download_allowed = False
        self._thread = None
        self._shutdown_thread = None
        self._cleanup_done = False
        self._lock = threading.Lock()

    def _status(self, message):
        check_control()
        self.status.emit(message)

    def start(self):
        with self._lock:
            if (
                self._closed.is_set()
                or self.state == "ready"
                or (self._thread and self._thread.is_alive())
            ):
                return False
            self._cancel.clear()
            self._cleanup_done = False
            self.state = "preparing"
            self.state_changed.emit(self.state, "Preparando o Celsius…")
            self._thread = threading.Thread(target=self._run, name="CelsiusStartup", daemon=True)
            self._thread.start()
        return True

    def cancel(self):
        self._cancel.set()
        self._decision.set()

    def confirm_download(self, allowed):
        self._download_allowed = bool(allowed)
        self._decision.set()

    def _request_download(self, _settings, model):
        check_control()
        self._decision.clear()
        self._download_allowed = False
        self.download_requested.emit(model)
        while not self._decision.wait(0.1):
            check_control()
        check_control()
        return self._download_allowed

    def _run(self):
        success = False
        try:
            with bind_control(self._cancel.is_set):
                success = self.context.start()
                check_control()
            state = "ready" if success else "failed"
            message = (
                "Celsius pronto"
                if success
                else (self.context.failure_message or "Não foi possível preparar o Celsius.")
            )
        except OperationCancelled:
            state, message = "cancelled", "Preparação cancelada. Você pode tentar novamente."
        except Exception:
            logger.exception("Falha no worker de inicialização.")
            state, message = "failed", "Falha na preparação. Você pode tentar novamente."
        if state != "ready" or self._closed.is_set():
            self._cleanup()
        self.state = state
        if not self._closed.is_set():
            self.state_changed.emit(state, message)

    def close(self):
        with self._lock:
            if self._closed.is_set():
                return
            self._closed.set()
            self.cancel()
            self._shutdown_thread = threading.Thread(
                target=self._close_after_start, name="CelsiusShutdown", daemon=True
            )
            self._shutdown_thread.start()

    def _close_after_start(self):
        if self._thread:
            self._thread.join()
        self._cleanup()

    def _cleanup(self):
        with self._lock:
            if self._cleanup_done:
                return
            self._cleanup_done = True
        self.context.shutdown()

    def wait(self, timeout=None):
        deadline = None if timeout is None else monotonic() + timeout
        for thread in (self._thread, self._shutdown_thread):
            if thread:
                thread.join(None if deadline is None else max(0, deadline - monotonic()))
        return all(
            not thread or not thread.is_alive() for thread in (self._thread, self._shutdown_thread)
        )
