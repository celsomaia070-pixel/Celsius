"""Coordena conversas assíncronas compartilhadas pelos clientes locais.

O coordenador valida a entrada, prepara o escopo de acesso, escolhe a rota
rápida ou o worker e publica eventos de estado. Ele mantém a interface livre e
não substitui as verificações de segurança das ferramentas.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
from collections import deque
from collections.abc import Callable, Iterable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.agent_modes import get_mode, resolve_mode
from core.chat_attachments import AttachmentStore, StoredAttachment, prepare_prompt_attachments
from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.chat_request_ledger import ChatRequestLedger
from core.chat_scheduling import QueueScheduler, queue_priority
from core.conversations import ConversationManager, get_conversation_manager
from core.device_access import current_device_guard
from core.message_intent import strip_task_prefix
from core.module_access import ModuleAccessDecision
from core.module_access_context import (
    access_metadata,
    access_reply,
    bind_module_access,
    conversation_modules,
    current_access,
    filter_access_history,
    memory_learning_candidate,
    module_context_allowed,
    preflight_access,
    prepare_access_prompt,
)
from core.module_access_context import (
    classify_access_intent as classify_intent,
)
from core.module_access_context import (
    is_access_memory_read as is_local_memory_read,
)
from core.operation_control import (
    OperationCancelled,
    OperationTimeoutError,
    bind_control,
    check_control,
    deadline_for_intent,
)
from core.quick_response import quick_response
from core.resource_access import personal_scope
from core.turn_metrics import TurnMetrics, bind_metrics, phase
from core.turn_routing import plan_turn, resolve_turn_mode


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ChatBusyError(RuntimeError):
    pass


class ChatNotFoundError(LookupError):
    pass


class ChatCancelled(BaseException):
    """Sinal interno de cancelamento que passa pelos tratadores de Exception."""


@dataclass
class ChatJob:
    id: str
    conversation_id: str
    user_message_id: str
    attachment_ids: list[str]
    agent_mode: str = ""
    work_agents: list[str] = field(default_factory=list)
    work_approval_mode: str = "ask"
    status: str = "queued"
    created_at: str = field(default_factory=_now_iso)
    started_at: str = ""
    completed_at: str = ""
    response: str = ""
    error: str = ""
    chunk_count: int = 0
    attachments: list[dict[str, Any]] = field(default_factory=list)
    cancel_event: threading.Event = field(default_factory=threading.Event, repr=False)
    future: Future | None = field(default=None, repr=False)
    quick_reply: str | None = field(default=None, repr=False)
    intent: str = "general"
    source: str = "web"
    status_message: str = ""
    metrics: TurnMetrics = field(default_factory=TurnMetrics, repr=False)
    enqueued_at: float = field(default_factory=time.perf_counter, repr=False)
    access: ModuleAccessDecision | None = field(default=None, repr=False)
    access_sources: list[str] | None = field(default=None, repr=False)
    principal: Any = field(default=None, repr=False)
    principal_resolver: Any = field(default=None, repr=False)
    device_guard: Any = field(default=None, repr=False)
    lane: str = "model"

    def public_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "conversation_id": self.conversation_id,
            "user_message_id": self.user_message_id,
            "status": self.status,
            "lane": self.lane,
            "priority": queue_priority(self) if self.lane == "model" else self.lane,
            "agent_mode": self.agent_mode,
            "work_agents": self.work_agents,
            "work_approval_mode": self.work_approval_mode,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "response": self.response,
            "error": self.error,
            "chunk_count": self.chunk_count,
            # Deixa o retorno por consulta entregar os arquivos também, não só SSE.
            "attachments": self.attachments,
            "intent": self.intent,
            "status_message": self.status_message,
            "timings": self.metrics.public_dict(),
            "access_modules": self.access_sources
            if self.access_sources is not None
            else access_metadata(self.access).get("access_modules", []),
        }


Responder = Callable[..., str]


class ChatCoordinator:
    """Roda uma inferência nativa por vez e publica o ciclo de vida em eventos."""

    _VALID_CONVERSATION_ID = re.compile(r"^[a-f0-9]{12}$")
    _TERMINAL_STATUSES = {"completed", "failed", "cancelled"}

    def __init__(
        self,
        *,
        settings,
        event_hub,
        conversation_manager: ConversationManager | None = None,
        attachment_store: AttachmentStore | None = None,
        responder: Responder | None = None,
        image_responder: Responder | None = None,
        ensure_model_ready: Callable | None = None,
        memory_service=None,
        queue_limit: int = 8,
        queue_per_identity: int = 2,
        read_queue_limit: int = 8,
        read_queue_per_identity: int = 2,
    ):
        self.settings = settings
        self.event_hub = event_hub
        self.conversations = conversation_manager or get_conversation_manager(
            Path(settings.data_dir) / "conversations"
        )
        self.attachments = attachment_store or AttachmentStore(
            Path(settings.data_dir) / "web_uploads",
            allowed_extensions=settings.all_extensions,
            max_size_mb=settings.max_file_size_mb,
            max_pdf_size_mb=settings.file.max_pdf_size_mb,
        )
        # Arquivos gerados ficam após o turno para o usuário ainda baixar
        # da conversa, ao contrário dos envios temporários acima.
        self.outputs = OutputAttachmentStore(
            root=Path(settings.data_dir) / "chat_outputs",
            # Generated XLSX files are validated independently. Do not widen
            # the allowed extensions for uploads from the browser.
            allowed_extensions=set(settings.all_extensions) | {".xlsx"},
            max_bytes=max(1, int(settings.max_file_size_mb)) * 1024 * 1024,
        )
        self._responder = responder or self._default_responder
        self._image_responder = image_responder or self._default_image_responder
        self._ensure_model_ready_callback = ensure_model_ready or self._ensure_model_ready
        self.memory_service = memory_service
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="CelsiusWebChat")
        self._read_executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="CelsiusLocalRead"
        )
        self._jobs: dict[str, ChatJob] = {}
        # In-process duplicates return the original job. The durable ledger
        # rejects replays after a restart without executing a second effect.
        self._request_keys: dict[tuple[str, str], tuple[str, str]] = {}
        self._request_ledger = ChatRequestLedger(settings.data_dir)
        self._active_job_id = ""
        self._lock = threading.RLock()
        self._lifecycle_lock = threading.Lock()
        self._closed = False
        if any(
            not 1 <= limit <= 64
            for limit in (
                queue_limit,
                queue_per_identity,
                read_queue_limit,
                read_queue_per_identity,
            )
        ):
            raise ValueError("Os limites da fila devem estar entre 1 e 64.")
        self._queue_limit = queue_limit
        self._identity_limit = queue_per_identity
        self._pending: deque[tuple[ChatJob, str, Any, Any, str]] = deque()
        self._scheduler = QueueScheduler()
        self._draining = False
        self._read_limit = read_queue_limit
        self._read_identity_limit = read_queue_per_identity
        self._read_pending: deque[tuple[ChatJob, str, Any, Any, str]] = deque()
        self._read_draining = False

    def submit(
        self,
        *,
        message: str,
        conversation_id: str = "",
        attachment_ids: list[str] | None = None,
        model_id: str = "",
        agent_mode: str = "",
        work_agents: list[str] | None = None,
        source: str = "web",
        work_mode: bool = False,
        work_approval_mode: str = "ask",
        access_modules: list[str] | None = None,
        access_identity: str = "",
        enabled_module_ids: list[str] | None = None,
        on_job_created: Callable[[str, str], None] | None = None,
        request_id: str = "",
    ) -> dict[str, Any]:
        metrics = TurnMetrics()
        from core.resource_access import current_principal, current_resolver

        principal = current_principal()
        from core.work_approvals import MODES as APPROVAL_MODES

        if work_approval_mode not in APPROVAL_MODES or (
            work_approval_mode != "ask" and (not work_mode or source != "web")
        ):
            raise ValueError("Modo de aprovacoes Work invalido.")
        if request_id and not re.fullmatch(r"[A-Za-z0-9_-]{12,80}", request_id):
            raise ValueError("Identificador de requisição inválido.")
        if principal.id != "local":
            access_identity = principal.id
        clean_message = (message or "").strip()
        if not clean_message:
            raise ValueError("A mensagem nao pode estar vazia.")
        attachment_ids = list(dict.fromkeys(attachment_ids or []))
        if len(attachment_ids) > 10:
            raise ValueError("Envie no maximo 10 anexos por mensagem.")
        stored_attachments = self.attachments.resolve(attachment_ids)
        original_message = clean_message
        request_fingerprint = (
            hashlib.sha256(
                json.dumps(
                    {
                        "message": original_message,
                        "conversation_id": conversation_id,
                        "attachments": attachment_ids,
                        "model_id": model_id,
                        "agent_mode": agent_mode,
                        "work_mode": work_mode,
                        "work_approval_mode": work_approval_mode,
                        "access_modules": sorted(access_modules or []),
                        "work_agents": work_agents or [],
                        "source": source,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                ).encode("utf-8")
            ).hexdigest()
            if request_id
            else ""
        )
        with bind_metrics(metrics), phase("routing", metrics=metrics):
            requested_modules: Iterable[str] = access_modules or ()
            if conversation_id:
                from core.module_access_context import permitted_modules

                conversation = self.get_conversation(conversation_id)
                scope = (
                    f"{access_identity}:{conversation_id}" if access_identity else conversation_id
                )
                remembered = conversation_modules(conversation.get("messages", []), scope)
                requested_modules = set(requested_modules) | (
                    remembered & permitted_modules(self.settings, enabled_module_ids)
                )
            if work_mode and source == "web" and work_approval_mode == "full_access":
                from core.module_access_context import permitted_modules

                # Full Access grants all ready modules this principal can actually use.
                requested_modules = permitted_modules(self.settings, enabled_module_ids)
            access = preflight_access(
                clean_message,
                settings=self.settings,
                scope=conversation_id or "new-turn",
                selected_modules=requested_modules,
                attached_paths=tuple(str(item.path) for item in stored_attachments),
                enabled_ids=enabled_module_ids,
                enforce_policy=work_mode and source == "web",
            )
            if access is not None:
                clean_message = access.request.command
            plan = plan_turn(
                clean_message,
                has_attachment=bool(stored_attachments),
                access=access,
                allow_unscoped_reads=not self.settings.agent.explicit_module_access,
            )
            intent = plan.intent
            quick = access_reply(access) or quick_response(
                clean_message,
                settings=self.settings,
                has_attachment=bool(stored_attachments),
                intent=intent,
            )
            if quick is None and work_mode and intent.kind == "task" and not intent.explicit_task:
                clean_message = "TAREFA: " + clean_message
            if intent.kind in {"conversation", "general"} and not stored_attachments:
                work_agents = []
                if work_mode and not intent.explicit_task:
                    agent_mode = "assistente"
        # Clientes Work antigos prefixam todo turno, até oi, com TAREFA.
        # Ajusta na borda comum para tela, celular e WhatsApp combinarem.
        if not stored_attachments and intent.quick_key:
            clean_message = strip_task_prefix(clean_message)
            agent_mode = "assistente"
            work_agents = []
        # Um modo desconhecido cai no padrão em vez de falhar o turno.
        mode = get_mode(
            resolve_turn_mode(
                plan, requested=agent_mode or self.settings.agent.default_mode, work_mode=work_mode
            )
        )
        if not self.settings.agent.enabled:
            mode = get_mode(None)

        lane = (
            "quick"
            if quick is not None
            else "read"
            if plan.independent_read(mode.id, work_agents)
            else "model"
        )

        with self._lock:
            if self._closed:
                raise ChatBusyError(
                    "O serviço está encerrando; tente novamente após iniciar o Celsius."
                )
            if request_id:
                existing = self._request_keys.get((principal.id, request_id))
                if existing is not None:
                    recorded_fingerprint, job_id = existing
                    if recorded_fingerprint != request_fingerprint:
                        raise ValueError(
                            "Identificador reutilizado com conteúdo diferente. Crie um novo pedido."
                        )
                    existing_job = self._jobs.get(job_id)
                    if existing_job is None:
                        raise ChatBusyError(
                            "Este pedido já foi recebido, mas não está mais na memória. "
                            "Confira o histórico antes de reenviar."
                        )
                    return existing_job.public_dict()
            if conversation_id:
                self.get_conversation(conversation_id)
            pending = [
                job for job in self._jobs.values() if job.status not in self._TERMINAL_STATUSES
            ]
            active = self._jobs.get(self._active_job_id)
            active_running = bool(active and active.status not in self._TERMINAL_STATUSES)
            # Uma resposta pronta em outra conversa não disputa inferência. Na mesma
            # conversa, manter a ordem dos turnos e o contexto do pedido em execução.
            if conversation_id and any(job.conversation_id == conversation_id for job in pending):
                raise ChatBusyError(
                    "Esta conversa já tem um pedido pendente. Aguarde ou cancele antes de enviar outro."
                )
            if quick is None:
                queued = [job for job in pending if job.lane == lane]
                identity_count = sum(job.principal.id == principal.id for job in queued)
                limit = self._read_limit if lane == "read" else self._queue_limit
                identity_limit = (
                    self._read_identity_limit if lane == "read" else self._identity_limit
                )
                if len(queued) >= limit or identity_count >= identity_limit:
                    raise ChatBusyError(
                        "Limite da fila atingido. Aguarde ou cancele um pedido pendente."
                    )

            if request_id:
                try:
                    reserved = self._request_ledger.reserve(
                        principal.id, request_id, request_fingerprint
                    )
                except (sqlite3.Error, OSError) as exc:
                    raise ChatBusyError(
                        "Não foi possível verificar se o pedido já foi recebido. "
                        "Nenhuma nova tarefa foi iniciada; tente novamente depois."
                    ) from exc
                if not reserved:
                    raise ChatBusyError(
                        "Este pedido já foi recebido antes desta sessão. "
                        "Confira o histórico antes de reenviar; use novo identificador "
                        "somente para um pedido intencionalmente novo."
                    )

            conversation = self._resolve_conversation(conversation_id)
            if access is not None:
                scope = conversation["id"]
                if access_identity:
                    scope = f"{access_identity}:{scope}"
                access = replace(access, grant=replace(access.grant, scope=scope))
                history = filter_access_history(
                    conversation.get("messages", []), access.grant, keep_provenance=True
                )
            else:
                history = self._history(conversation)
            attachment_metadata = [item.public_dict() for item in stored_attachments]
            user_message = self.conversations.add_message(
                conversation["id"],
                "user",
                original_message if access is not None else clean_message,
                metadata={
                    "attachments": attachment_metadata,
                    "source": (source or "web").strip().lower(),
                    "agent_mode": mode.id,
                    **access_metadata(access),
                },
            )
            job = ChatJob(
                id=uuid.uuid4().hex,
                conversation_id=conversation["id"],
                user_message_id=user_message["id"],
                attachment_ids=attachment_ids,
                agent_mode=mode.id,
                work_agents=work_agents or [],
                work_approval_mode=work_approval_mode if work_mode else "ask",
                quick_reply=quick,
                lane=lane,
                intent=intent.kind,
                source=(source or "web").strip().lower(),
                metrics=metrics,
                access=access,
                principal=principal,
                principal_resolver=current_resolver(),
                device_guard=current_device_guard(),
            )
            self._jobs[job.id] = job
            if request_id:
                self._request_keys[(principal.id, request_id)] = (request_fingerprint, job.id)
            if lane == "model" and not active_running:
                self._active_job_id = job.id
            self._prune_jobs()
            # Respostas rápidas terminam aqui mesmo; o canal precisa conhecer
            # o dono do turno antes de receber qualquer evento de conclusão.
            if on_job_created is not None:
                on_job_created(job.id, job.conversation_id)
            self.event_hub.publish(
                "chat.accepted",
                {
                    "job_id": job.id,
                    "conversation_id": job.conversation_id,
                    "message": user_message,
                },
            )
            if job.quick_reply is not None:
                self._run(job, clean_message, history, stored_attachments, model_id)
            else:
                job.status = "queued"
                job.status_message = (
                    "Aguardando na fila de consultas locais…"
                    if lane == "read"
                    else "Aguardando na fila de execução…"
                )
                self.event_hub.publish(
                    "chat.status", {"job_id": job.id, "text": job.status_message}
                )
                job.future = Future()
                entry = (job, clean_message, history, stored_attachments, model_id)
                if lane == "read":
                    self._read_pending.append(entry)
                    if not self._read_draining:
                        self._read_draining = True
                        self._read_executor.submit(self._drain_queue, "read")
                else:
                    self._pending.append(entry)
                    if not self._draining:
                        self._draining = True
                        self._executor.submit(self._drain_queue)

        return job.public_dict()

    def _drain_queue(self, lane: str = "model"):
        while True:
            with self._lock:
                queue = self._read_pending if lane == "read" else self._pending
                if not queue:
                    if lane == "read":
                        self._read_draining = False
                    else:
                        self._draining = False
                    return
                scheduled_at = time.perf_counter()
                index = (
                    self._scheduler.next_index([entry[0] for entry in queue])
                    if lane == "model"
                    else 0
                )
                job, *arguments = queue[index]
                del queue[index]
                # Only queued jobs have a Future; enforce this invariant.
                future = job.future
                assert future is not None
                if not future.set_running_or_notify_cancel():
                    continue
                if lane == "model":
                    self._scheduler.dispatched(job)
                    job.metrics.phases["queue_schedule"] = (
                        time.perf_counter() - scheduled_at
                    ) * 1000
            try:
                self._run(job, *arguments)
            except (ChatCancelled, OperationCancelled):
                from core.resource_access import bind_principal

                with bind_principal(job.principal):
                    self._finish_cancelled(job)
                future.set_result(None)
            except Exception as exc:
                # Uma falha antes do turno não pode deixar a fila inteira presa.
                with self._lock:
                    job.status = "failed"
                    job.error = "Não foi possível iniciar este pedido."
                    job.completed_at = _now_iso()
                    job.metrics.finish()
                    if self._active_job_id == job.id:
                        self._active_job_id = ""
                from core.resource_access import bind_principal

                # O contexto do turno já foi liberado; o aviso ainda pertence ao dono do job.
                with bind_principal(job.principal):
                    self.attachments.discard(job.attachment_ids)
                    with contextlib.suppress(Exception):
                        self.event_hub.publish(
                            "chat.failed", {"job_id": job.id, "error": job.error}
                        )
                future.set_exception(exc)
            else:
                future.set_result(None)

    def get_job(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            from core.resource_access import owns

            if job is None or not owns(job.principal.id if job.principal else None):
                raise ChatNotFoundError("Tarefa de chat nao encontrada.")
            return job.public_dict()

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self._lock:
            job = self._jobs.get(job_id)
            from core.resource_access import owns

            if job is None or not owns(job.principal.id if job.principal else None):
                raise ChatNotFoundError("Tarefa de chat nao encontrada.")
            if job.status in self._TERMINAL_STATUSES:
                return job.public_dict()
            job.cancel_event.set()
            if job.future and job.future.cancel():
                self._pending = deque(item for item in self._pending if item[0].id != job.id)
                self._read_pending = deque(
                    item for item in self._read_pending if item[0].id != job.id
                )
                self._finish_cancelled(job)
            else:
                job.status = "cancelling"
                self.event_hub.publish("chat.cancelling", {"job_id": job.id})
            return job.public_dict()

    def list_conversations(self) -> list[dict[str, Any]]:
        return sorted(
            self.conversations.list(),
            key=lambda item: item.get("updated_at", ""),
            reverse=True,
        )

    def get_conversation(self, conversation_id: str) -> dict[str, Any]:
        if not self._VALID_CONVERSATION_ID.fullmatch(conversation_id or ""):
            raise ChatNotFoundError("Conversa nao encontrada.")
        conversation = self.conversations.load(conversation_id)
        if conversation is None:
            raise ChatNotFoundError("Conversa nao encontrada.")
        return conversation

    def delete_conversation(self, conversation_id: str) -> bool:
        if not self._VALID_CONVERSATION_ID.fullmatch(conversation_id or ""):
            raise ChatNotFoundError("Conversa nao encontrada.")
        with self._lock:
            if any(
                job.status not in self._TERMINAL_STATUSES and job.conversation_id == conversation_id
                for job in self._jobs.values()
            ):
                raise ChatBusyError("Interrompa a resposta atual antes de excluir esta conversa.")
            if self.conversations.load(conversation_id) is None:
                raise ChatNotFoundError("Conversa nao encontrada.")
            deleted = self.conversations.delete(conversation_id)
        if deleted:
            with contextlib.suppress(Exception):
                if self.memory_service is None:
                    from core.memory import get_memory_service

                    memory_service = get_memory_service()
                else:
                    memory_service = self.memory_service
                delete_for_conversation = getattr(memory_service, "delete_for_conversation", None)
                if delete_for_conversation is not None:
                    delete_for_conversation(conversation_id)
            self.event_hub.publish(
                "conversation.deleted",
                {"conversation_id": conversation_id},
            )
        return deleted

    def shutdown(self) -> None:
        from core.resource_access import bind_principal

        with self._lifecycle_lock:
            with self._lock:
                self._closed = True
                self._pending.clear()
                self._read_pending.clear()
                for job in self._jobs.values():
                    if job.status not in self._TERMINAL_STATUSES:
                        job.cancel_event.set()
                        if job.future and job.future.cancel():
                            # O encerramento administrativo apenas finaliza o job do seu dono.
                            with bind_principal(job.principal):
                                self._finish_cancelled(job)
            self._executor.shutdown(wait=False, cancel_futures=True)
            self._read_executor.shutdown(wait=False, cancel_futures=True)

    def _resume(self) -> None:
        with self._lifecycle_lock:
            with self._lock:
                if not self._closed:
                    return
                if any(job.status not in self._TERMINAL_STATUSES for job in self._jobs.values()):
                    raise ChatBusyError("Aguarde o encerramento dos pedidos antes de reiniciar.")
            # Terminal status precedes worker cleanup. Join outside the job lock
            # so the previous drainers can finish before new executors exist.
            self._executor.shutdown(wait=True, cancel_futures=True)
            self._read_executor.shutdown(wait=True, cancel_futures=True)
            with self._lock:
                self._executor = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="CelsiusWebChat"
                )
                self._read_executor = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="CelsiusLocalRead"
                )
                self._draining = False
                self._read_draining = False
                self._active_job_id = ""
                self._closed = False

    def _resolve_conversation(self, conversation_id: str) -> dict[str, Any]:
        if not conversation_id:
            return self.conversations.create()
        return self.get_conversation(conversation_id)

    @staticmethod
    def _history(
        conversation: dict[str, Any], max_messages: int | None = None
    ) -> list[dict[str, str]]:
        history = []
        messages = conversation.get("messages", [])
        for message in messages[-max_messages:] if max_messages else messages:
            role = message.get("role")
            content = str(message.get("content", "")).strip()
            if role in {"user", "assistant"} and content:
                history.append({"role": role, "content": content})
        return history

    def _run(
        self,
        job: ChatJob,
        message: str,
        history: list[dict[str, str]],
        attachments: list[StoredAttachment],
        model_id: str,
    ) -> None:
        deadline = deadline_for_intent(
            job.intent, job.agent_mode, question=message, settings=self.settings
        )
        from core.device_access import bind_device_guard
        from core.resource_access import LOCAL, bind_principal

        with (
            bind_device_guard(job.device_guard),
            bind_principal(job.principal or LOCAL, job.principal_resolver),
            bind_metrics(job.metrics),
            bind_control(job.cancel_event.is_set, deadline),
            bind_module_access(job.access),
        ):
            try:
                self._run_turn(job, message, history, attachments, model_id)
            finally:
                job.metrics.shadow_candidates.clear()
                job.access_sources = access_metadata(job.access).get("access_modules", [])

    def _run_turn(self, job, message, history, attachments, model_id):
        with self._lock:
            if job.quick_reply is None:
                if job.lane == "model":
                    self._active_job_id = job.id
                job.metrics.phases["queue_wait"] = (time.perf_counter() - job.enqueued_at) * 1000
            job.status = "running"
            job.started_at = _now_iso()
        self.event_hub.publish(
            "chat.started",
            {"job_id": job.id, "conversation_id": job.conversation_id},
        )

        def check_cancelled() -> None:
            from core.resource_access import current_principal

            principal = current_principal()
            access = current_access() or job.access
            if principal.role == "viewer" or (
                access and any(not principal.allows(source) for source in access.grant.modules)
            ):
                raise PermissionError("As permissões da conta mudaram durante a resposta.")
            if job.cancel_event.is_set():
                raise ChatCancelled()
            check_control(deadline=deadline)

        def on_status(text: str) -> None:
            check_cancelled()
            with self._lock:
                job.status_message = text
            self.event_hub.publish("chat.status", {"job_id": job.id, "text": text})

        def on_chunk(chunk: str) -> None:
            check_cancelled()
            if chunk:
                job.metrics.first_visible_token()
                with self._lock:
                    job.response += chunk
                    job.chunk_count += 1
                    sequence = job.chunk_count
                self.event_hub.publish(
                    "chat.chunk",
                    {"job_id": job.id, "sequence": sequence, "text": chunk},
                )
            check_cancelled()

        # O prazo ligado também cobre classificação e espera de travas.
        deadline = None
        produced = []
        try:
            check_cancelled()
            if job.quick_reply is None:
                plan = plan_turn(
                    message,
                    has_attachment=bool(attachments),
                    access=job.access,
                    allow_unscoped_reads=not self.settings.agent.explicit_module_access,
                )
                intent = plan.intent
                with phase("classification"):
                    job.agent_mode = resolve_turn_mode(plan, requested=job.agent_mode)
                    if plan.path == "model" and intent.operational and job.access is None:
                        # The submit path already chose a mode without embeddings.
                        # Re-check lexical hints only: a second semantic cold load
                        # here delays the chat before its injected responder runs.
                        job.agent_mode = resolve_mode(
                            message, requested=job.agent_mode, semantic=False
                        )
                check_cancelled()
                direct = plan.skips_model(job.agent_mode, job.work_agents)
                if job.lane == "read" and not plan.independent_read(
                    job.agent_mode, job.work_agents
                ):
                    raise PermissionError("A consulta deixou de ser uma leitura local permitida.")
                if plan.path == "memory":
                    direct = (
                        direct
                        and self.settings.features.memory
                        and module_context_allowed("memory")
                    )
                if not direct:
                    with phase("model_prepare"), phase("model_readiness"):
                        self._ensure_model_ready_callback(on_status)
                check_cancelled()
                with phase("memory"):
                    memories = (
                        self._load_memories(message, on_status, job.conversation_id)
                        if intent.needs_memory and module_context_allowed("memory")
                        else []
                    )
                check_cancelled()
            else:
                memories = []
            prompt = {
                "pergunta": message,
                "documento": "",
                "nome_documento": "",
                "memorias_relevantes": memories,
                "memorias_consultadas": bool(
                    job.quick_reply is None
                    and intent.needs_memory
                    and self.settings.features.memory
                    and module_context_allowed("memory")
                ),
                "anexos": [(str(item.path), item.name) for item in attachments],
                "modelo_solicitado": model_id or self.settings.llm_model,
                "system_prompt": self._system_prompt(),
                "historico": history,
                "approval_scope": personal_scope(job.conversation_id),
                "agent_mode": job.agent_mode or self.settings.agent.default_mode,
                "work_agents": job.work_agents,
                "work_approval_mode": job.work_approval_mode,
                "source": job.source,
                "deadline": deadline,
                "_local_read_only": job.lane == "read",
            }
            if job.access is not None:
                # O histórico já foi filtrado das mensagens salvas marcadas.
                prompt["_access_prepared"] = True
                prompt = prepare_access_prompt(
                    prompt,
                    replace(job.access, request=replace(job.access.request, command=message)),
                )
            if attachments and job.quick_reply is None:
                prepare_prompt_attachments(prompt, settings=self.settings, fn_status=on_status)
            check_cancelled()
            from ai.task_runtime import is_task_command

            # Arquivos que o agente gera neste bloco são oferecidos ao usuário
            # como anexos baixáveis na resposta. A tarefa aponta para a mesma
            # lista para que um turno parado guarde o que já foi feito.
            with collect_outputs(self.outputs) as produced:
                with self._lock:
                    job.attachments = produced
                if job.quick_reply is not None:
                    response = job.quick_reply
                    on_chunk(response)
                elif (
                    job.work_agents
                    and len(job.work_agents) >= 2
                    and not direct
                    and not plan.general_answer
                    and not (is_local_memory_read(message) and not attachments)
                ):
                    from ai.multi_agent import run_multi_agent_work

                    response = run_multi_agent_work(
                        prompt,
                        self._responder,
                        data_dir=self.settings.data_dir,
                        fn_status=on_status,
                        fn_chunk=on_chunk,
                        should_cancel=job.cancel_event.is_set,
                    )
                elif prompt.get("caminho_imagem") and not is_task_command(message):
                    response = self._image_responder(
                        prompt["caminho_imagem"],
                        message,
                        fn_status=on_status,
                        fn_chunk=on_chunk,
                        should_cancel=job.cancel_event.is_set,
                    )
                else:
                    response = self._responder(
                        prompt,
                        fn_status=on_status,
                        fn_passo=None,
                        fn_chunk=on_chunk,
                        should_cancel=job.cancel_event.is_set,
                    )
            check_cancelled()
            response = str(response or "").strip()
            if getattr(getattr(self.settings, "rag", None), "experimental_answer_shadow", False):
                from core.rag_answer_shadow import observe_answer
                from core.rag_catalog import managed_structured_source
                from core.rag_isolation import rag_owner_id

                started = time.perf_counter()
                try:
                    diagnostic = observe_answer(
                        message,
                        response,
                        job.metrics.shadow_candidates,
                        lambda chunk_id: managed_structured_source(self.settings, chunk_id),
                        rag_owner_id(),
                    )
                except Exception:
                    diagnostic = "unavailable"
                finally:
                    job.metrics.shadow_candidates.clear()
                job.metrics.document_shadow = {
                    "status": diagnostic,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 3),
                    "semantic_entailment_verified": False,
                }
                check_cancelled()
            # Uma tarefa concluída garante que seus envios temporários sumiram.
            self.attachments.discard(job.attachment_ids)
            metadata: dict[str, Any] = {
                "source": job.source,
                "job_id": job.id,
                **access_metadata(job.access),
            }
            if produced:
                metadata["attachments"] = produced
            incomplete = job.metrics.response_state in {"incomplete", "error", "no_visible_answer"}
            if incomplete:
                metadata["incomplete"] = True
            job.metrics.finish()
            metadata["timings"] = job.metrics.public_dict()
            assistant_message = self.conversations.add_message(
                job.conversation_id,
                "assistant",
                response,
                metadata=metadata,
            )
            if (
                job.quick_reply is None
                and not incomplete
                and (
                    memory_learning_candidate(message)
                    if job.access is not None
                    else classify_intent(message).needs_memory
                )
                and module_context_allowed("memory")
            ):
                self._kick_memory_extraction(job.conversation_id)
            job.metrics.finish()
            with self._lock:
                job.access_sources = access_metadata(job.access).get("access_modules", [])
                job.status = "failed" if incomplete else "completed"
                if job.status == "failed":
                    job.error = "O modelo não concluiu uma resposta válida."
                job.completed_at = _now_iso()
                job.response = response
            self.event_hub.publish(
                "chat.failed" if job.status == "failed" else "chat.completed",
                {
                    "job_id": job.id,
                    "conversation_id": job.conversation_id,
                    "message": assistant_message,
                    "text": response,
                    "attachments": produced,
                    "incomplete": incomplete,
                    "error": job.error,
                },
            )
        except (ChatCancelled, OperationCancelled):
            self._finish_cancelled(job)
        except OperationTimeoutError as exc:
            job.metrics.response_state = "incomplete"
            job.metrics.finish()
            text = str(exc)
            if job.response.strip():
                text = job.response + "\n\n" + text
            self.conversations.add_message(
                job.conversation_id,
                "assistant",
                text,
                metadata={
                    "source": job.source,
                    "job_id": job.id,
                    "incomplete": True,
                    "timings": job.metrics.public_dict(),
                    **access_metadata(job.access),
                },
            )
            with self._lock:
                job.access_sources = access_metadata(job.access).get("access_modules", [])
                job.status = "failed"
                job.completed_at = _now_iso()
                job.error = str(exc)
                job.response = text
            self.event_hub.publish("chat.failed", {"job_id": job.id, "error": str(exc)})
        except BaseException as exc:
            job.metrics.response_state = "error"
            job.metrics.finish()
            failure_text = "Não foi possível concluir a resposta: " + str(exc)
            if job.response.strip():
                failure_text = job.response + "\n\n" + failure_text
            with self._lock:
                job.access_sources = access_metadata(job.access).get("access_modules", [])
                job.status = "failed"
                job.completed_at = _now_iso()
                job.error = str(exc)
                job.response = failure_text
            self.conversations.add_message(
                job.conversation_id,
                "assistant",
                failure_text,
                metadata={
                    "source": job.source,
                    "job_id": job.id,
                    "incomplete": True,
                    "timings": job.metrics.public_dict(),
                    **access_metadata(job.access),
                },
            )
            self.event_hub.publish(
                "chat.failed",
                {"job_id": job.id, "error": str(exc)},
            )
        finally:
            job.metrics.finish()
            logging.getLogger("celsius.turns").info("turn_metrics %s", job.metrics.public_dict())
            self.attachments.discard(job.attachment_ids)
            with self._lock:
                if self._active_job_id == job.id:
                    self._active_job_id = ""

    def _finish_cancelled(self, job: ChatJob) -> None:
        from ai.interruption import marcar_interrompida

        # A partial/cancelled answer must not retain a positive shadow diagnostic.
        job.metrics.document_shadow = None
        job.metrics.shadow_candidates.clear()
        with self._lock:
            partial = str(job.response or "")
            job.metrics.response_state = "cancelled"
            job.metrics.finish()
        self.attachments.discard(job.attachment_ids)
        payload: dict[str, Any] = {"job_id": job.id, "attachments": job.attachments}
        if not partial.strip():
            partial = "Operação cancelada antes de concluir a resposta."
        if partial.strip():
            text = marcar_interrompida(partial)
            metadata: dict[str, Any] = {
                "source": job.source,
                "job_id": job.id,
                "interrupted": True,
                "incomplete": True,
                "timings": job.metrics.public_dict(),
                **access_metadata(job.access),
            }
            # Um arquivo feito antes da parada ainda vale guardar.
            if job.attachments:
                metadata["attachments"] = job.attachments
            assistant_message = self.conversations.add_message(
                job.conversation_id,
                "assistant",
                text,
                metadata=metadata,
            )
            payload.update(
                {
                    "conversation_id": job.conversation_id,
                    "message": assistant_message,
                    "text": text,
                }
            )
        with self._lock:
            job.response = text
            job.access_sources = access_metadata(job.access).get("access_modules", [])
            job.status = "cancelled"
            job.completed_at = _now_iso()
            job.metrics.finish()
            if self._active_job_id == job.id:
                self._active_job_id = ""
        self.event_hub.publish("chat.cancelled", payload)

    def _load_memories(
        self,
        message: str,
        on_status: Callable[[str], None],
        conversation_id: str = "",
    ) -> list[str]:
        if not self.settings.features.memory or not module_context_allowed("memory"):
            return []
        if self.memory_service is None:
            from core.memory import get_memory_service

            self.memory_service = get_memory_service()
        from core.memory import memory_query_context

        bound_access = current_access()
        user_messages = [message]
        if conversation_id and not is_local_memory_read(message):
            conversation = self.conversations.load(conversation_id)
            if conversation:
                user_messages.extend(
                    str(item["content"])
                    for item in (
                        filter_access_history(conversation.get("messages", []), bound_access.grant)
                        if bound_access is not None
                        else conversation.get("messages", [])
                    )
                    if item.get("role") == "user" and item.get("content")
                )
        queries = memory_query_context(user_messages)
        search_multi = getattr(self.memory_service, "search_multi", None)
        if search_multi is not None:
            memories = search_multi(queries)
        else:
            memories = []
            seen: set[str] = set()
            for query in queries:
                for match in self.memory_service.search(query) or []:
                    if match not in seen:
                        seen.add(match)
                        memories.append(match)
        if memories:
            on_status("Aplicando contexto pessoal relevante...")
        return memories

    def _kick_memory_extraction(self, conversation_id: str) -> None:
        """Aprende fatos fixos do usuário a partir do turno pronto, em fundo."""
        settings = self.settings
        if (
            not settings.features.memory
            or not settings.memory.auto_extract_facts
            or not module_context_allowed("memory")
        ):
            return
        conversation = self.conversations.load(conversation_id)
        if not conversation:
            return
        bound_access = current_access()
        if bound_access is not None:
            last_user = next(
                (
                    item
                    for item in reversed(conversation.get("messages", []))
                    if item.get("role") == "user"
                ),
                None,
            )
            if not last_user or not memory_learning_candidate(last_user.get("content", "")):
                return
            messages = filter_access_history([last_user], bound_access.grant)
            if messages:
                from core.memory import extract_and_store_async

                extract_and_store_async(messages, conversation_id=conversation_id)
            return
        messages = [
            {"role": item.get("role"), "content": item.get("content")}
            for item in (
                filter_access_history(conversation.get("messages", []), bound_access.grant)
                if bound_access is not None
                else conversation.get("messages", [])
            )
            if item.get("role") in {"user", "assistant"} and item.get("content")
        ][-(settings.memory.extraction_recent_messages or 10) :]
        if not messages:
            return
        from core.memory import extract_and_store_async

        extract_and_store_async(messages, conversation_id=conversation_id)

    def _system_prompt(self) -> str:
        return (
            f"Voce e {self.settings.assistant.name}, {self.settings.assistant.profile}. "
            "Sua identidade fixa e Celsius. Responda em portugues do Brasil. "
            "O perfil da empresa orienta o contexto, mas nao limita os assuntos."
        )

    def _ensure_model_ready(self, on_status: Callable[[str], None]) -> None:
        from core.llama_cpp import get_llama_manager
        from core.model_router import model_start_kwargs

        manager = get_llama_manager()
        from core.turn_metrics import current_metrics

        metrics = current_metrics()
        if metrics:
            metrics.model_state = "warm" if getattr(manager, "current_model_id", None) else "cold"
        start_kwargs = model_start_kwargs(self.settings.llm_model, settings=self.settings)
        if manager.is_healthy() and getattr(manager, "configuration_matches", lambda **kw: True)(
            model_id=self.settings.llm_model, **start_kwargs
        ):
            return
        model_path = self.settings.get_model_path(self.settings.llm_model)
        if not model_path.is_file():
            raise FileNotFoundError(f"Modelo local nao encontrado: {model_path}")
        on_status("Carregando modelo local...")
        started = manager.start(
            model_id=self.settings.llm_model,
            **start_kwargs,
        )
        if not started:
            raise RuntimeError("Nao foi possivel iniciar o modelo local.")

    @staticmethod
    def _default_responder(*args, **kwargs) -> str:
        from ai.engine import gerar_resposta

        return gerar_resposta(*args, **kwargs)

    @staticmethod
    def _default_image_responder(*args, **kwargs) -> str:
        from ai.engine import gerar_resposta_com_imagem

        return gerar_resposta_com_imagem(*args, **kwargs)

    def _prune_jobs(self) -> None:
        if len(self._jobs) <= 200:
            return
        terminal_ids = [
            job_id for job_id, job in self._jobs.items() if job.status in self._TERMINAL_STATUSES
        ]
        for job_id in terminal_ids[: len(self._jobs) - 200]:
            self._jobs.pop(job_id, None)
