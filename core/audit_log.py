"""Trilha local só de acréscimo para ações de tarefas e eventos de segurança."""

from __future__ import annotations

import hashlib
import json
import os
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from core.file_security import restrict_private_file
from core.json_persistence import locked_path


class AuditLogger:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        if not self.path.exists():
            self.path.touch()
        restrict_private_file(self.path)

    @staticmethod
    def actor_fingerprint(credential: str) -> str:
        if not credential:
            return "anonymous"
        return hashlib.sha256(credential.encode("utf-8")).hexdigest()[:16]

    def record(
        self,
        *,
        method: str,
        path: str,
        status: int,
        actor: str,
        client: str,
    ) -> None:
        event = {
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "method": method,
            "path": path,
            "status": status,
            "actor": actor,
            "client": client,
        }
        payload = json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n"
        self._append(payload)

    def record_task_action(
        self,
        *,
        task_id: str,
        mode: str,
        user: str,
        step: int,
        tool: str,
        args_summary: str,
        jev_decision: str | None,
        policy_decision: str | None,
        confirmation: str | None,
        result: str,
        error: str | None = None,
        cancelled: bool = False,
    ) -> None:
        """Registra uma ação de tarefa para auditoria.

        Não registra segredos, senhas de acesso, nem conteúdo sensível extra.
        """
        event = {
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "type": "task_action",
            "task_id": task_id,
            "mode": mode,
            "user": self.actor_fingerprint(user),
            "step": step,
            "tool": tool,
            # O resumo de argumentos também pode conter nomes, dados de PDF ou credenciais.
            "args_summary": "[conteúdo omitido]" if args_summary else "",
            "jev_decision": jev_decision,
            "policy_decision": policy_decision,
            "confirmation": confirmation,
            "result": "success"
            if not error and not cancelled
            else ("cancelled" if cancelled else "error"),
            "error": "tool_error" if error else None,
            "cancelled": cancelled,
        }
        from core.resource_access import bound_principal

        event["actor"] = self.actor_fingerprint(bound_principal().id)
        # Tira valores None
        event = {k: v for k, v in event.items() if v is not None}
        payload = json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n"
        self._append(payload)

    def record_store_write(
        self,
        *,
        actor: str,
        source: str,
        operation: str,
        outcome: str,
        resource: str = "",
        version: str = "",
    ) -> None:
        """Registra metadados da operação, nunca argumentos, títulos ou conteúdo."""
        event = {
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "type": "store_write",
            "schema_version": 1,
            "event_id": uuid.uuid4().hex,
            "actor": self.actor_fingerprint(actor),
            "source": source,
            "operation": operation,
            "outcome": outcome,
            "resource": self.actor_fingerprint(resource) if resource else None,
            "version": version or None,
        }
        self._append(json.dumps(event, ensure_ascii=True, separators=(",", ":")) + "\n")

    def _append(self, payload: str) -> None:
        # Desktop e web podem gravar simultaneamente; o lock de threads não basta.
        with (
            self._lock,
            locked_path(self.path),
            self.path.open("a", encoding="utf-8", newline="\n") as handle,
        ):
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
