"""Leitura local em worker, com uma única solicitação pendente e contexto preservado."""

import logging
import threading
from collections.abc import Callable
from contextvars import Context, copy_context
from dataclasses import dataclass
from time import monotonic

from PySide6.QtCore import QObject, Qt, Signal, Slot

from core.module_tool_access import require_sources
from core.operation_control import (
    OperationCancelled,
    OperationTimeoutError,
    bind_control,
    check_control,
)

logger = logging.getLogger(__name__)


@dataclass
class _Request:
    sequence: int
    context: Context
    delivery_context: Context
    query: Callable
    cancel: threading.Event
    deadline: float


class PageQuery(QObject):
    ready = Signal(object)
    error = Signal(str)
    _loaded = Signal(object)
    _failed = Signal(object)

    def __init__(self, source: str, parent=None):
        super().__init__(parent)
        self.source = source
        # Sinais Qt não carregam contextvars; manter a identidade de quem abriu a janela.
        self._base_context = copy_context()
        self._condition = threading.Condition()
        self._closed = threading.Event()
        self._pending: _Request | None = None
        self._active_cancel: threading.Event | None = None
        self._thread: threading.Thread | None = None
        self._sequence = 0
        self._loaded.connect(self._deliver, Qt.ConnectionType.QueuedConnection)
        self._failed.connect(self._deliver_error, Qt.ConnectionType.QueuedConnection)

    def request(self, query: Callable) -> bool:
        with self._condition:
            if self._closed.is_set():
                return False
            self._cancel_locked()
            context = self._base_context.copy()
            # Dois contextos evitam entrar no mesmo Context enquanto o worker ainda sai dele.
            self._pending = _Request(
                self._sequence, context, context.copy(), query, threading.Event(), monotonic() + 30
            )
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(
                    target=self._run, name="CelsiusPageQuery", daemon=True
                )
                self._thread.start()
            self._condition.notify()
        return True

    def _cancel_locked(self):
        self._sequence += 1
        if self._active_cancel is not None:
            self._active_cancel.set()
        if self._pending is not None:
            self._pending.cancel.set()
            self._pending = None

    def cancel(self):
        with self._condition:
            self._cancel_locked()

    def close(self, *_args):
        with self._condition:
            self._closed.set()
            self._cancel_locked()
            self._condition.notify()

    def in_context(self, function, *args, **kwargs):
        def guarded():
            require_sources(self.source)
            return function(*args, **kwargs)

        return self._base_context.copy().run(guarded)

    def _execute(self, request):
        with bind_control(request.cancel.is_set, request.deadline):
            require_sources(self.source)
            result = request.query()
            require_sources(self.source)
            check_control()
            return result

    def _send(self, signal, request, result):
        if not self._closed.is_set() and not request.cancel.is_set():
            try:
                signal.emit((request, result))
            except RuntimeError:
                # A janela pode ter sido destruída depois da verificação acima.
                self.close()

    def _run(self):
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._pending is not None or self._closed.is_set())
                if self._closed.is_set():
                    return
                request, self._pending = self._pending, None
                if request is None:
                    continue
                self._active_cancel = request.cancel
            try:
                result = request.context.run(self._execute, request)
            except OperationCancelled:
                pass
            except Exception as exc:
                logger.warning("Leitura de página falhou: %s", type(exc).__name__)
                message = "Não foi possível carregar esta página. Tente novamente."
                if isinstance(exc, PermissionError):
                    message = "Acesso a este módulo não autorizado."
                elif isinstance(exc, OperationTimeoutError):
                    message = "A leitura excedeu o limite de tempo. Tente novamente."
                self._send(self._failed, request, message)
            else:
                self._send(self._loaded, request, result)
            finally:
                with self._condition:
                    if self._active_cancel is request.cancel:
                        self._active_cancel = None

    def _current(self, request) -> bool:
        return (
            not self._closed.is_set()
            and not request.cancel.is_set()
            and request.sequence == self._sequence
        )

    @Slot(object)
    def _deliver(self, envelope):
        request, result = envelope
        if not self._current(request):
            return
        try:
            request.delivery_context.run(require_sources, self.source)
        except OperationCancelled:
            return
        except Exception:
            self.error.emit("Acesso a este módulo não autorizado.")
            return
        self.ready.emit(result)

    @Slot(object)
    def _deliver_error(self, envelope):
        request, message = envelope
        if self._current(request):
            self.error.emit(message)
