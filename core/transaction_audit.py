"""Diário de metadados confirmado junto com os dados, sem conteúdo de negócio."""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from contextlib import closing, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from core.operation_control import check_control
from core.resource_access import current_principal, require_module


@dataclass(frozen=True)
class AuditOperation:
    source: str
    operation: str
    actor: str


_OPERATION: ContextVar[AuditOperation | None] = ContextVar("store_audit_operation", default=None)


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def current_operation() -> AuditOperation | None:
    return _OPERATION.get()


@contextmanager
def audit_operation(source: str, operation: str):
    principal = current_principal()
    token = _OPERATION.set(AuditOperation(source, operation, fingerprint(principal.id)))
    try:
        yield
    finally:
        _OPERATION.reset(token)


def event_metadata(intent: AuditOperation) -> dict:
    return {
        "event_id": uuid.uuid4().hex,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "actor": intent.actor,
        "source": intent.source,
        "operation": intent.operation,
    }


def append_transaction(
    connection: sqlite3.Connection, intent: AuditOperation, changes: int
) -> None:
    """Não faz commit; falha aqui deve reverter também as alterações do domínio."""
    check_control()
    principal = current_principal()
    if fingerprint(principal.id) != intent.actor:
        raise PermissionError("A identidade da operação mudou antes da gravação.")
    require_module(intent.source, "write")
    connection.execute(
        "CREATE TABLE IF NOT EXISTS audit_events ("
        "revision INTEGER PRIMARY KEY AUTOINCREMENT, event_id TEXT NOT NULL UNIQUE, "
        "occurred_at TEXT NOT NULL, actor TEXT NOT NULL, source TEXT NOT NULL, "
        "operation TEXT NOT NULL, sqlite_changes INTEGER NOT NULL)"
    )
    event = event_metadata(intent)
    connection.execute(
        "INSERT INTO audit_events "
        "(event_id, occurred_at, actor, source, operation, sqlite_changes) VALUES (?, ?, ?, ?, ?, ?)",
        (*event.values(), changes),
    )
    check_control()
    require_module(intent.source, "write")


def account_event(previous: dict | None, operation: str) -> dict:
    """O diário da conta acompanha seu JSON atômico, inclusive após exclusão."""
    ledger = (previous or {}).get("_audit", {"revision": 0, "events": []})
    if not isinstance(ledger, dict) or not isinstance(ledger.get("events"), list):
        raise ValueError("Diário de auditoria da conta inválido.")
    revision = ledger.get("revision", 0)
    if not isinstance(revision, int) or revision != len(ledger["events"]):
        raise ValueError("Revisão de auditoria da conta inválida.")
    intent = AuditOperation("accounts", operation, fingerprint(current_principal().id))
    event = {**event_metadata(intent), "revision": revision + 1}
    return {"revision": revision + 1, "events": [*ledger["events"], event]}


def read_events(path: Path, *, data_root: Path, after: int = 0, limit: int = 1000) -> list[dict]:
    """Consulta administrativa paginada; não lê tabelas de negócio nem carrega modelos."""
    from core.file_security import validate_managed_path
    from core.json_persistence import read_json
    from core.sqlite_store import readonly_uri

    if current_principal().role != "admin":
        raise PermissionError("A exportação de auditoria exige administrador.")
    if after < 0 or not 1 <= limit <= 10000:
        raise ValueError("Página inválida; use até 10000 eventos.")
    path = validate_managed_path(path, data_root=data_root)
    if path.suffix == ".json":
        raw = read_json(path, {})
        return raw.get("_audit", {}).get("events", [])[after : after + limit]
    with closing(sqlite3.connect(readonly_uri(path), uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        exists = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_events'"
        ).fetchone()
        if not exists:
            return []
        return [
            dict(row)
            for row in connection.execute(
                "SELECT * FROM audit_events WHERE revision > ? ORDER BY revision LIMIT ?",
                (after, limit),
            )
        ]


def export_events(
    path: Path, destination: Path, *, data_root: Path, after: int = 0, limit: int = 1000
) -> dict:
    """Exporta uma página privada sem apagar o diário e sem sobrescrever arquivos."""
    import json

    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json, locked_path

    events = read_events(path, data_root=data_root, after=after, limit=limit)
    destination = validate_managed_path(destination, data_root=data_root)
    digest = hashlib.sha256(json.dumps(events, sort_keys=True).encode()).hexdigest()
    result = {
        "schema_version": 1,
        "source": fingerprint(str(path.resolve())),
        "after": after,
        "last_revision": events[-1]["revision"] if events else after,
        "count": len(events),
        "sha256": digest,
        "events": events,
    }
    with locked_path(destination):
        if destination.exists():
            raise FileExistsError("A exportação exige arquivo novo.")
        atomic_write_json(destination, result)
    return {key: value for key, value in result.items() if key != "events"}
