"""Verificação do modelo em segundo plano, sem recargas concorrentes ou aquecimento implícito."""

from __future__ import annotations

import logging
import threading

from core.operation_control import OperationCancelled, bind_control, check_control

logger = logging.getLogger(__name__)


class ModelHealthMonitor:
    def __init__(self, manager, settings):
        self.manager = manager
        self.settings = settings
        self._closed = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def tick(self) -> None:
        with self._lock:
            if self._closed.is_set() or (self._thread and self._thread.is_alive()):
                return
            self._thread = threading.Thread(
                target=self._check, name="CelsiusModelHealth", daemon=True
            )
            self._thread.start()

    def close(self) -> None:
        self._closed.set()

    def _check(self) -> None:
        try:
            with bind_control(self._closed.is_set):
                check_control()
                info = self.manager.runtime_info()
                # Não carregar um modelo frio nem interromper uma inferência legítima.
                if not info["loaded"] or info.get("inference_busy"):
                    return
                if self.manager.is_healthy():
                    return
                check_control()
                logger.warning("Modelo indisponível; tentando recuperação em segundo plano.")
                self.manager.stop()
                check_control()
                from core.model_router import model_start_kwargs

                model_id = info.get("model_id") or self.settings.model.llm_model
                kwargs = model_start_kwargs(model_id)
                if not self.manager.start(
                    model_id=model_id,
                    n_gpu_layers=kwargs.get("n_gpu_layers", self.settings.model.n_gpu_layers),
                    n_ctx=kwargs.get("n_ctx", self.settings.model.num_ctx),
                    n_batch=self.settings.model.n_batch,
                    n_threads=self.settings.model.n_threads,
                ):
                    logger.error("Recuperação do modelo não concluída.")
        except OperationCancelled:
            return
        except Exception:
            logger.exception("Falha na verificação do modelo em segundo plano.")
