import contextlib

"""Executa a resposta fora da interface e repassa eventos para a janela.

O worker prepara anexos, memória e cancelamento em uma thread. A UI recebe
somente sinais; nenhuma etapa pesada deve ser movida para a thread principal.
"""

import gc
import logging
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from ai.engine import gerar_resposta, gerar_resposta_com_imagem
from ai.interruption import marcar_interrompida
from core.chat_attachments import prepare_prompt_attachments
from core.module_access_context import (
    access_metadata,
    access_reply,
    bind_module_access,
    current_access,
    module_context_allowed,
    prepare_ingress,
)
from core.operation_control import OperationCancelled, bind_control, check_control
from core.turn_metrics import current_metrics, track_turn

logger = logging.getLogger(__name__)

_AI_GENERATION_LOCK = threading.Lock()


class WorkerSignals(QObject):
    """Sinais para a comunicação do worker."""

    finished = Signal(str)
    status = Signal(str)
    step = Signal(object)
    chunk = Signal(str)
    error = Signal(str)
    suggestion = Signal(str)
    notice = Signal(str)
    cancelled = Signal(str)
    access = Signal(dict)
    outputs = Signal(list)


class AIWorker(QRunnable):
    """QRunnable para respostas da IA usando pool de threads."""

    def __init__(
        self,
        prompt_dict: dict,
        fn_status: Callable[[str], None] | None = None,
        fn_step: Callable[[object], None] | None = None,
        fn_chunk: Callable[[str], None] | None = None,
        fn_suggestion: Callable[[str], None] | None = None,
        fn_notice: Callable[[str], None] | None = None,
        cancel_event: threading.Event | None = None,
        output_store_factory: Callable | None = None,
    ):
        super().__init__()
        self.setAutoDelete(False)
        self.prompt_dict = prompt_dict
        self.signals = WorkerSignals()
        self.cancel_event = cancel_event or threading.Event()
        self.output_store_factory = output_store_factory
        self._generated_outputs: list[dict] = []
        from core.resource_access import current_principal, current_resolver

        self.principal = current_principal()
        self.principal_resolver = current_resolver()

        self._fn_status = fn_status
        self._fn_step = fn_step
        self._fn_chunk = fn_chunk

        if fn_status:
            self.signals.status.connect(fn_status)
        if fn_step:
            self.signals.step.connect(fn_step)
        if fn_chunk:
            self.signals.chunk.connect(fn_chunk)
        if fn_suggestion:
            self.signals.suggestion.connect(fn_suggestion)
        if fn_notice:
            self.signals.notice.connect(fn_notice)

    @Slot()
    @track_turn
    def run(self):
        from core.quick_response import quick_response
        from core.resource_access import bind_principal
        from core.settings import get_settings

        try:
            with (
                bind_principal(self.principal, self.principal_resolver),
                bind_control(self.cancel_event.is_set),
            ):
                settings = get_settings()
                self.prompt_dict, access = prepare_ingress(self.prompt_dict, settings)
                self.signals.access.emit(access_metadata(access))
                reply = access_reply(access)
                if reply is None:
                    reply = quick_response(
                        self.prompt_dict.get("pergunta", ""),
                        settings=settings,
                        has_attachment=bool(
                            self.prompt_dict.get("anexos")
                            or self.prompt_dict.get("documento")
                            or self.prompt_dict.get("caminho_imagem")
                        ),
                    )
                check_control()
                if reply is not None:
                    metrics = current_metrics()
                    if metrics:
                        metrics.first_visible_token()
                    self.signals.chunk.emit(reply)
                    self.signals.finished.emit(reply)
                    return
                from core.message_intent import classify_intent
                from core.operation_control import deadline_for_intent

                question = self.prompt_dict.get("pergunta", "")
                intent = classify_intent(
                    question,
                    has_attachment=bool(
                        self.prompt_dict.get("anexos")
                        or self.prompt_dict.get("documento")
                        or self.prompt_dict.get("caminho_imagem")
                    ),
                )
                deadline = self.prompt_dict.get("deadline")
                if deadline is None:
                    deadline = deadline_for_intent(
                        intent.kind,
                        self.prompt_dict.get("agent_mode"),
                        question=question,
                        settings=settings,
                    )
                with (
                    bind_control(None, deadline),
                    bind_module_access(access),
                    self._collect_generated_outputs(),
                ):
                    self._run_bound()
        except OperationCancelled:
            with contextlib.suppress(RuntimeError):
                self.signals.cancelled.emit(marcar_interrompida(""))
        except Exception as exc:
            with contextlib.suppress(RuntimeError):
                self.signals.error.emit(str(exc))

    @contextlib.contextmanager
    def _collect_generated_outputs(self):
        if self.output_store_factory is None:
            yield
            return
        from core.chat_outputs import collect_outputs

        check_control()
        with collect_outputs(self.output_store_factory()) as outputs:
            self._generated_outputs = outputs
            yield

    def _run_bound(self):
        started_at = time.perf_counter()
        if not _AI_GENERATION_LOCK.acquire(blocking=False):
            with contextlib.suppress(RuntimeError):
                self.signals.error.emit(
                    "Ja existe uma resposta em andamento. Aguarde ela terminar antes de enviar outra pergunta."
                )
            return

        gc.disable()
        try:
            check_control(self.cancel_event.is_set)
            self.signals.status.emit("Preparando sua mensagem...")
            attachments_started_at = time.perf_counter()
            self._prepare_attachments()
            check_control(self.cancel_event.is_set)
            attachments_seconds = time.perf_counter() - attachments_started_at
            self._load_turn_memory()
            check_control(self.cancel_event.is_set)
            from core.settings import get_settings
            from core.turn_routing import plan_turn, resolve_turn_mode

            question = self.prompt_dict.get("pergunta", "")
            plan = plan_turn(
                question,
                access=current_access(),
                has_attachment=bool(
                    self.prompt_dict.get("documento")
                    or self.prompt_dict.get("anexos")
                    or self.prompt_dict.get("caminho_imagem")
                ),
                allow_unscoped_reads=not get_settings().agent.explicit_module_access,
            )
            self.prompt_dict["agent_mode"] = resolve_turn_mode(
                plan,
                requested=self.prompt_dict.get("agent_mode"),
                work_mode=bool(self.prompt_dict.get("work_mode")),
            )
            generation_started_at = time.perf_counter()
            should_cancel = self.cancel_event.is_set
            from ai.task_runtime import is_task_command

            if self.prompt_dict.get("caminho_imagem") and not is_task_command(
                self.prompt_dict.get("pergunta", "")
            ):
                resposta = gerar_resposta_com_imagem(
                    self.prompt_dict["caminho_imagem"],
                    self.prompt_dict.get("pergunta", ""),
                    fn_status=self.signals.status.emit,
                    fn_chunk=self.signals.chunk.emit,
                    should_cancel=should_cancel,
                )
            else:
                resposta = gerar_resposta(
                    self.prompt_dict,
                    fn_status=self.signals.status.emit,
                    fn_passo=self.signals.step.emit,
                    fn_chunk=self.signals.chunk.emit,
                    should_cancel=should_cancel,
                )
            generation_seconds = time.perf_counter() - generation_started_at
            self.signals.access.emit(access_metadata(current_access()))
            logger.info(
                "Desempenho da resposta: anexos=%.2fs geracao=%.2fs total=%.2fs",
                attachments_seconds,
                generation_seconds,
                time.perf_counter() - started_at,
            )
            if self.cancel_event.is_set():
                resposta = marcar_interrompida(resposta)
                with contextlib.suppress(RuntimeError):
                    self.signals.cancelled.emit(resposta)
            else:
                self.signals.outputs.emit([dict(item) for item in self._generated_outputs])
                self.signals.finished.emit(resposta)
                self._emit_slow_model_suggestion(resposta, generation_seconds)
                self._emit_switch_notice()
        except OperationCancelled:
            self.signals.access.emit(access_metadata(current_access()))
            with contextlib.suppress(RuntimeError):
                self.signals.cancelled.emit(marcar_interrompida(""))
        except Exception as e:
            self.signals.access.emit(access_metadata(current_access()))
            if self.cancel_event.is_set():
                logger.info("Geracao interrompida pelo usuario: %s", e)
                with contextlib.suppress(RuntimeError):
                    self.signals.cancelled.emit(marcar_interrompida(""))
            else:
                logger.exception(
                    "Falha na resposta apos %.2fs",
                    time.perf_counter() - started_at,
                )
                with contextlib.suppress(RuntimeError):
                    self.signals.error.emit(str(e))
                with contextlib.suppress(RuntimeError):
                    self.signals.finished.emit(f"Erro: {e}")
        finally:
            gc.enable()
            _AI_GENERATION_LOCK.release()

    def _prepare_attachments(self) -> None:
        from core.settings import get_settings

        prepare_prompt_attachments(
            self.prompt_dict,
            settings=get_settings(),
            fn_status=self.signals.status.emit,
        )

    def _load_turn_memory(self) -> None:
        from core.module_access_context import (
            classify_access_intent as classify_intent,
        )
        from core.module_access_context import (
            is_access_memory_read as is_local_memory_read,
        )
        from core.settings import get_settings

        question = self.prompt_dict.get("pergunta", "")
        if (
            not self.prompt_dict.get("load_turn_memory")
            or not module_context_allowed("memory")
            or not classify_intent(question).needs_memory
            or not get_settings().features.memory
        ):
            return
        from core.memory import get_memory_service, memory_query_context
        from core.turn_metrics import phase

        queries = [question]
        if not is_local_memory_read(question):
            queries.extend(
                item["content"]
                for item in self.prompt_dict.get("historico", [])
                if item.get("role") == "user"
            )
        with phase("memory"):
            self.prompt_dict["memorias_relevantes"] = get_memory_service().search_multi(
                memory_query_context(queries)
            )
            self.prompt_dict["memorias_consultadas"] = True

    def _emit_slow_model_suggestion(self, resposta: str, generation_seconds: float) -> None:
        """Emite sugestão de modelo mais leve quando a resposta demorou demais."""
        if not resposta:
            return
        try:
            from core.model_router import get_multi_model_manager
            from core.settings import get_settings
            from core.slow_model_suggestion import (
                estimate_output_tokens,
                suggest_lighter_model,
                suggestions_enabled,
            )

            settings = get_settings()
            if not suggestions_enabled(settings):
                return

            decision = get_multi_model_manager().get_last_decision()
            used_model_id = decision.model_id if decision else None
            if not used_model_id:
                used_model_id = self.prompt_dict.get("modelo_solicitado") or ""
            if not used_model_id:
                return

            from core.hardware import estimate_tokens_per_sec, get_detected_profile

            expected_tps = estimate_tokens_per_sec(used_model_id, get_detected_profile())

            suggestion = suggest_lighter_model(
                used_model_id=used_model_id,
                elapsed_seconds=generation_seconds,
                estimated_output_tokens=estimate_output_tokens(resposta),
                expected_tokens_per_sec=expected_tps,
                resources_dir=settings.get_resources_dir(),
            )
            if suggestion:
                self.signals.suggestion.emit(suggestion.message)
        except Exception as exc:
            logger.debug("Nao foi possivel avaliar lentidao do modelo: %s", exc)

    def _emit_switch_notice(self) -> None:
        """Emite o aviso do roteador (ex.: modelo trocado ou mantido) para a interface."""
        try:
            from core.model_router import get_multi_model_manager

            decision = get_multi_model_manager().get_last_decision()
            notice = decision.notice if decision else None
            if not notice:
                return
            with contextlib.suppress(RuntimeError):
                self.signals.notice.emit(notice)
        except Exception as exc:
            logger.debug("Nao foi possivel emitir aviso de troca de modelo: %s", exc)


class WorkerManager:
    """Gerencia o pool de threads e os workers."""

    def __init__(self, max_threads: int = 1):
        self.pool = QThreadPool()
        self.pool.setMaxThreadCount(max_threads)
        self._active_workers: list[AIWorker] = []
        self._current_worker: AIWorker | None = None

    def is_busy(self) -> bool:
        return bool(self._active_workers)

    def submit_ai_task(
        self,
        prompt_dict: dict,
        on_finished: Callable[[str], None],
        on_status: Callable[[str], None] | None = None,
        on_step: Callable[[object], None] | None = None,
        on_chunk: Callable[[str], None] | None = None,
        on_suggestion: Callable[[str], None] | None = None,
        on_notice: Callable[[str], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_cancelled: Callable[[str], None] | None = None,
        on_access: Callable[[dict], None] | None = None,
        on_outputs: Callable[[list], None] | None = None,
        output_store_factory: Callable | None = None,
    ) -> AIWorker:
        """Envia uma tarefa de IA para o pool de threads."""
        if self.is_busy():
            raise RuntimeError("Ja existe uma resposta de IA em andamento.")

        worker = AIWorker(
            prompt_dict,
            fn_status=on_status,
            fn_step=on_step,
            fn_chunk=on_chunk,
            fn_suggestion=on_suggestion,
            fn_notice=on_notice,
            output_store_factory=output_store_factory,
        )
        worker.signals.finished.connect(on_finished)
        if on_error:
            worker.signals.error.connect(on_error)
        if on_cancelled:
            worker.signals.cancelled.connect(on_cancelled)
        if on_access:
            worker.signals.access.connect(on_access)
        if on_outputs:
            worker.signals.outputs.connect(on_outputs)
        worker.signals.finished.connect(lambda _: self._cleanup_worker(worker))
        worker.signals.error.connect(lambda _: self._cleanup_worker(worker))
        worker.signals.cancelled.connect(lambda _: self._cleanup_worker(worker))

        self._active_workers.append(worker)
        self._current_worker = worker
        self.pool.start(worker)
        return worker

    def cancel_current(self) -> bool:
        """Pede ao worker em execução para parar após o token atual."""
        worker = self._current_worker
        if worker is None:
            return False
        worker.cancel_event.set()
        return True

    def _cleanup_worker(self, worker: AIWorker) -> None:
        if worker in self._active_workers:
            self._active_workers.remove(worker)
        if worker is self._current_worker:
            self._current_worker = None

    def cancel_all(self) -> None:
        for worker in self._active_workers:
            worker.setAutoDelete(True)
        self.pool.clear()
        self._active_workers.clear()

    def wait_for_done(self, msecs: int = -1) -> bool:
        return self.pool.waitForDone(msecs)
