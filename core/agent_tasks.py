"""Pontos de retomada fixos para tarefas locais do agente, fora da memória de conversa."""

from __future__ import annotations

import json
import secrets
import time
from pathlib import Path
from typing import Any

from core.agent_modes import DEFAULT_MODE_ID, get_mode, is_valid_mode
from core.sqlite_store import connect

# ── Ciclo de vida da tarefa ──────────────────────────────────────────
#
# Um vocabulário só, usado pelo banco, pelo executor, pela API e pela tela,
# para que a tarefa não fique "running" num lugar e "paused" em outro.
#
#   created             -> aceita, nada executado ainda
#   planning            -> montando a lista de passos
#   waiting_confirmation-> um passo precisa de decisão explícita do humano
#   running             -> ao menos uma chamada de ferramenta em andamento
#   paused              -> parada de propósito (usuário, verba ou dúvida)
#   cancelled           -> execução parada; fechamento explícito impede retomada
#   failed              -> um erro que o usuário precisa resolver
#   completed           -> terminou com resultado

TASK_STATES: tuple[str, ...] = (
    "created",
    "planning",
    "waiting_confirmation",
    "running",
    "paused",
    "cancelled",
    "failed",
    "completed",
)

#: Estados em que nenhum trabalho mais acontece.
TERMINAL_STATES: frozenset[str] = frozenset({"cancelled", "failed", "completed"})

#: Estados de onde o usuário pode retomar. ``failed`` fica de fora de
#: propósito: tarefa que estourou verba ou erro sem volta fica final até o
#: usuário criar outra, para que verba gasta nunca volte por um RETOMAR solto.
RESUMABLE_STATES: frozenset[str] = frozenset({"paused", "waiting_confirmation", "cancelled"})

#: Estados antigos ainda presentes em pontos salvos por versões antigas.
_LEGACY_STATES: dict[str, str] = {
    "awaiting_approval": "waiting_confirmation",
    "needs_review": "paused",
    "blocked": "paused",
    "planning": "planning",
    "running": "running",
    "paused": "paused",
    "completed": "completed",
    "failed": "failed",
    "cancelled": "cancelled",
    "created": "created",
}


def normalize_state(state: str) -> str:
    """Leva qualquer estado antigo para o vocabulário atual."""
    key = str(state or "").strip().lower()
    if key in TASK_STATES:
        return key
    return _LEGACY_STATES.get(key, "paused")


def is_terminal(state: str) -> bool:
    return normalize_state(state) in TERMINAL_STATES


def is_resumable(state: str) -> bool:
    return normalize_state(state) in RESUMABLE_STATES


class AgentTaskStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        with connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS agent_tasks ("
                "id TEXT PRIMARY KEY, scope TEXT NOT NULL, updated REAL NOT NULL, "
                "checkpoint TEXT NOT NULL)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS agent_tasks_scope ON agent_tasks(scope, updated)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS agent_preferences ("
                "scope TEXT PRIMARY KEY, mode TEXT NOT NULL, updated REAL NOT NULL)"
            )

    def set_mode(self, scope: str, mode: str) -> str:
        from core.resource_access import require_scope

        require_scope(scope)
        if not scope:
            raise ValueError("Uma conversa e obrigatoria.")
        resolved = get_mode(mode if is_valid_mode(mode) else DEFAULT_MODE_ID).id
        with connect(self.path) as db:
            db.execute(
                "INSERT INTO agent_preferences(scope, mode, updated) VALUES (?, ?, ?) "
                "ON CONFLICT(scope) DO UPDATE SET mode=excluded.mode, updated=excluded.updated",
                (scope, resolved, time.time()),
            )
        return resolved

    def get_stored_mode(self, scope: str) -> str | None:
        from core.resource_access import require_scope

        require_scope(scope)
        with connect(self.path) as db:
            row = db.execute(
                "SELECT mode FROM agent_preferences WHERE scope=?", (scope,)
            ).fetchone()
        return get_mode(row["mode"]).id if row else None

    def get_mode(self, scope: str) -> str:
        return self.get_stored_mode(scope) or DEFAULT_MODE_ID

    def create(self, scope: str, prompt: dict[str, Any], *, mode: str = "") -> dict[str, Any]:
        from core.resource_access import require_scope

        require_scope(scope)
        if not scope:
            raise ValueError("Uma tarefa precisa estar vinculada a uma conversa.")
        resolved_mode = mode if is_valid_mode(mode) else get_mode(mode or DEFAULT_MODE_ID).id
        task = {
            "id": secrets.token_hex(6),
            "scope": scope,
            "status": "created",
            "mode": resolved_mode,
            "objective": prompt["pergunta"],
            "prompt": prompt,
            "messages": [],
            "steps": [],
            "plan": [],
            "iterations": 0,
            "result": "",
            "error": "",
            "workspace": "",
            "verification": {},
            "created": time.time(),
            "updated": time.time(),
        }
        from core.agent_artifacts import workspace_for

        task["workspace"] = str(workspace_for(self.path.parent, task["id"]))
        with connect(self.path) as db:
            db.execute(
                "INSERT INTO agent_tasks VALUES (?, ?, ?, ?)",
                (task["id"], scope, task["updated"], json.dumps(task, ensure_ascii=False)),
            )
        return task

    def save(self, task: dict[str, Any]) -> None:
        from core.resource_access import require_scope

        require_scope(task["scope"])
        task["status"] = normalize_state(task.get("status", "paused"))
        task["updated"] = time.time()
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT checkpoint FROM agent_tasks WHERE id=? AND scope=?",
                (task["id"], task["scope"]),
            ).fetchone()
            if existing:
                previous = json.loads(existing["checkpoint"])
                if previous.get("authorization_closed") and previous["status"] == "cancelled":
                    task["status"] = "cancelled"
                    task["authorization_closed"] = True
                    task["error"] = previous.get("error", "Tarefa cancelada.")
            db.execute(
                "UPDATE agent_tasks SET updated=?, checkpoint=? WHERE id=? AND scope=?",
                (task["updated"], json.dumps(task, ensure_ascii=False), task["id"], task["scope"]),
            )

    def request_cancel(
        self, task_id: str, scope: str, *, reason: str = "Tarefa cancelada."
    ) -> dict[str, Any] | None:
        from core.resource_access import require_scope

        require_scope(scope)
        with connect(self.path) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT checkpoint FROM agent_tasks WHERE id=? AND scope=?",
                (task_id.lower(), scope),
            ).fetchone()
            if row is None:
                return None
            task = json.loads(row[0])
            task["status"] = normalize_state(task.get("status", "paused"))
            if task["status"] in {"completed", "failed"} or (
                task["status"] == "cancelled" and task.get("authorization_closed")
            ):
                return task
            task["status"] = "cancelled"
            task["authorization_closed"] = True
            task["error"] = reason
            task["updated"] = time.time()
            db.execute(
                "UPDATE agent_tasks SET updated=?, checkpoint=? WHERE id=? AND scope=?",
                (task["updated"], json.dumps(task, ensure_ascii=False), task["id"], scope),
            )
        return task

    def get(self, task_id: str, scope: str) -> dict[str, Any] | None:
        from core.resource_access import require_scope

        require_scope(scope)
        with connect(self.path) as db:
            row = db.execute(
                "SELECT checkpoint FROM agent_tasks WHERE id=? AND scope=?",
                (task_id.lower(), scope),
            ).fetchone()
        if not row:
            return None
        task = json.loads(row[0])
        # Ler também é ponto de migração: estados antigos são ajustados na
        # leitura para nenhum chamador lidar com dois vocabulários.
        task["status"] = normalize_state(task.get("status", "paused"))
        return task

    def list(self, scope: str, limit: int = 50) -> list[dict[str, Any]]:
        from core.resource_access import require_scope

        require_scope(scope)
        with connect(self.path) as db:
            rows = db.execute(
                "SELECT checkpoint FROM agent_tasks WHERE scope=? ORDER BY updated DESC LIMIT ?",
                (scope, min(max(limit, 1), 200)),
            ).fetchall()
        tasks = []
        for row in rows:
            task = json.loads(row[0])
            task["status"] = normalize_state(task.get("status", "paused"))
            tasks.append(task)
        return tasks

    def find_approval(self, code: str, scope: str) -> dict[str, Any] | None:
        from core.resource_access import require_scope

        require_scope(scope)
        # Não limita esta busca à última página de tarefas.
        with connect(self.path) as db:
            rows = db.execute(
                "SELECT checkpoint FROM agent_tasks WHERE scope=?", (scope,)
            ).fetchall()
        for row in rows:
            task = json.loads(row[0])
            if normalize_state(task.get("status", "")) == "waiting_confirmation" and any(
                step.get("approval_code") == code.upper() for step in task["steps"]
            ):
                return task
        return None
