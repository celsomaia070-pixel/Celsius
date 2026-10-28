"""Shared SQLite persistence with automatic migration from legacy JSON.

Structured business data (inventory, long-term memory) is stored in SQLite so
writes are transactional and crash-safe. Legacy ``*.json`` files written by
older versions are migrated into the database on first access, keeping the
original files untouched for reference.

SQLite is already used for the vector index (``core/vector_store.py``); this
module provides the generic connection/schema helpers for business records.
"""

from __future__ import annotations

import datetime as _datetime
import json
import os
import sqlite3
import tempfile
import time
from collections.abc import Iterator
from contextlib import closing, contextmanager, suppress
from pathlib import Path
from typing import Any, cast

from core.file_security import restrict_private_file, validate_managed_path
from core.json_persistence import locked_path

INVENTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory_items (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    categoria TEXT NOT NULL,
    quantidade INTEGER NOT NULL DEFAULT 0,
    estoque_min INTEGER NOT NULL DEFAULT 0,
    estoque_max INTEGER NOT NULL DEFAULT 0,
    localizacao TEXT NOT NULL DEFAULT 'em_estoque',
    created_at TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS inventory_movements (
    id TEXT PRIMARY KEY,
    item_id TEXT NOT NULL,
    item_nome TEXT NOT NULL,
    tipo TEXT NOT NULL,
    quantidade INTEGER NOT NULL,
    quantidade_anterior INTEGER NOT NULL,
    quantidade_nova INTEGER NOT NULL,
    timestamp TEXT NOT NULL
);
"""

MEMORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    texto TEXT NOT NULL,
    data TEXT NOT NULL DEFAULT ''
);
"""

SCHEMAS: tuple[str, ...] = (INVENTORY_SCHEMA, MEMORY_SCHEMA)

#: Current schema version tracked in ``PRAGMA user_version``. Each target entry
#: runs only when the database is at an older version, so schema changes can be
#: shipped incrementally without dropping user data.
SCHEMA_VERSION = 5

_MEMORY_ORIGIN_MIGRATION = (
    "ALTER TABLE memories ADD COLUMN origem TEXT NOT NULL DEFAULT 'usuario';"
    "\nALTER TABLE memories ADD COLUMN conversation_id TEXT NOT NULL DEFAULT '';"
)

# A versão muda na mesma transação dos dados, inclusive para escritores externos em WAL.
_INVENTORY_STATE_MIGRATION = (
    "CREATE TABLE IF NOT EXISTS inventory_meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);"
    "\nINSERT OR IGNORE INTO inventory_meta VALUES ('revision', 0);"
    + "".join(
        f"\nCREATE TRIGGER IF NOT EXISTS {table}_{action.lower()}_revision "  # nosec B608
        f"AFTER {action} ON {table} BEGIN "
        "UPDATE inventory_meta SET value = value + 1 WHERE key = 'revision'; END;"
        for table in ("inventory_items", "inventory_movements")
        for action in ("INSERT", "UPDATE", "DELETE")
    )
)

_MEMORY_STATE_MIGRATION = (
    "CREATE TABLE IF NOT EXISTS memory_meta (key TEXT PRIMARY KEY, value INTEGER NOT NULL);"
    "\nINSERT OR IGNORE INTO memory_meta VALUES ('revision', 0);"
    + "".join(
        f"\nCREATE TRIGGER IF NOT EXISTS memories_{action.lower()}_revision "  # nosec B608
        f"AFTER {action} ON memories BEGIN "
        "UPDATE memory_meta SET value = value + 1 WHERE key = 'revision'; END;"
        for action in ("INSERT", "UPDATE", "DELETE")
    )
)

_MIGRATION_STEPS: tuple[tuple[int, str], ...] = (
    (1, INVENTORY_SCHEMA + MEMORY_SCHEMA),
    (2, _MEMORY_ORIGIN_MIGRATION),
    (3, _INVENTORY_STATE_MIGRATION),
    (4, _MEMORY_STATE_MIGRATION),
    (
        5,
        "ALTER TABLE memories ADD COLUMN scope_version INTEGER NOT NULL DEFAULT 0;"
        "ALTER TABLE memories ADD COLUMN scope TEXT NOT NULL DEFAULT 'legacy';"
        "ALTER TABLE memories ADD COLUMN owner_id TEXT NOT NULL DEFAULT '';",
    ),
)

_INVENTORY_ITEMS_EMPTY = "SELECT 1 FROM inventory_items LIMIT 1"
_MOVEMENTS_EMPTY = "SELECT 1 FROM inventory_movements LIMIT 1"
_MEMORIES_EMPTY = "SELECT 1 FROM memories LIMIT 1"

_INVENTORY_ITEM_INSERT = (
    "INSERT OR REPLACE INTO inventory_items "
    "(id, nome, categoria, quantidade, estoque_min, estoque_max, localizacao, "
    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)
_MOVEMENT_INSERT = (
    "INSERT OR REPLACE INTO inventory_movements "
    "(id, item_id, item_nome, tipo, quantidade, quantidade_anterior, "
    "quantidade_nova, timestamp) VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)
_MEMORY_INSERT = "INSERT INTO memories (texto, data, origem, conversation_id) VALUES (?, ?, ?, ?)"


def db_path_for(json_path: Path) -> Path:
    """Map a legacy JSON file path to its sibling SQLite database path."""
    return Path(json_path).with_suffix(".db")


@contextmanager
def connect(path: Path, *, exact_path: bool = False) -> Iterator[_StoreConnection]:
    """Open (creating if needed) a SQLite database with durable defaults.

    Writes inside the ``with`` block are committed atomically on normal exit
    and rolled back if any statement raises.
    """
    db_path = Path(path) if exact_path else db_path_for(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    created = not db_path.exists()
    connection = cast(
        _StoreConnection,
        sqlite3.connect(str(db_path), timeout=10.0, factory=_StoreConnection),
    )
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("PRAGMA synchronous = FULL")
        if created:
            restrict_private_file(db_path)
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


class _StoreConnection(sqlite3.Connection):
    """Impede que um commit antecipado separe o dado de seu diário."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from core.transaction_audit import current_operation

        self._intent = current_operation()
        self._checkpoint = self.total_changes
        self._ending = False
        self.set_authorizer(self._authorize)

    def _authorize(self, action, first, second, database, trigger):
        if (
            self._intent is not None
            and (
                (action == sqlite3.SQLITE_TRANSACTION and first in {"COMMIT", "ROLLBACK"})
                or (action == sqlite3.SQLITE_SAVEPOINT and first == "RELEASE")
            )
            and not self._ending
        ):
            return sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_OK

    def __setattr__(self, name, value):
        if getattr(self, "_intent", None) is not None and (
            (name == "isolation_level" and value is None)
            or (name == "autocommit" and value is True)
        ):
            raise RuntimeError("Autocommit não é permitido em gravação auditada.")
        super().__setattr__(name, value)

    def commit(self):
        from core.transaction_audit import append_transaction

        changes = self.total_changes - self._checkpoint
        if self._intent is not None and self.in_transaction and changes > 0:
            append_transaction(self, self._intent, changes)
        self._ending = True
        try:
            super().commit()
            self._checkpoint = self.total_changes
        finally:
            self._ending = False

    def set_audit_operation(self, intent):
        if self.total_changes != self._checkpoint:
            raise RuntimeError("Defina a origem de auditoria antes de alterar dados.")
        self._intent = intent
        # SQLite só autoriza na compilação: invalide SQL preparado antes desta origem.
        self.set_authorizer(self._authorize)

    def rollback(self):
        self._ending = True
        try:
            super().rollback()
            self._checkpoint = self.total_changes
        finally:
            self._ending = False

    def executescript(self, script):
        if self._intent is not None:
            raise RuntimeError(
                "Scripts com commit implícito não são permitidos em gravação auditada."
            )
        return super().executescript(script)

    def cursor(self, factory=None):
        return super().cursor(factory or _StoreCursor)


class _StoreCursor(sqlite3.Cursor):
    def executescript(self, script):
        if not isinstance(self.connection, _StoreConnection):
            raise RuntimeError("Cursor sem conexão auditada.")
        if self.connection._intent is not None:
            raise RuntimeError(
                "Scripts com commit implícito não são permitidos em gravação auditada."
            )
        return super().executescript(script)


def _execute_schema(connection: sqlite3.Connection, script: str) -> None:
    # executescript confirma a transação anterior; executar instruções mantém a unidade atômica.
    statement = ""
    for character in script:
        statement += character
        if character == ";" and sqlite3.complete_statement(statement):
            connection.execute(statement)
            statement = ""
    if statement.strip():
        connection.execute(statement)


def current_schema_version(connection: sqlite3.Connection) -> int:
    """Return the ``PRAGMA user_version`` of the connected database."""
    row = connection.execute("PRAGMA user_version").fetchone()
    return int(row[0]) if row else 0


def init_schema(connection: sqlite3.Connection) -> None:
    """Migrate the database schema up to :data:`SCHEMA_VERSION`.

    Runs idempotently: scripts use ``IF NOT EXISTS`` and ``user_version`` is
    bumped after every applied step, so re-opening an up-to-date database is a
    no-op.
    """
    version = current_schema_version(connection)
    for target, script in _MIGRATION_STEPS:
        if version < target:
            if (
                target == 5
                and not connection.in_transaction
                and (not isinstance(connection, _StoreConnection) or connection._intent is None)
            ):
                connection.executescript(
                    "BEGIN IMMEDIATE;" + script + f"PRAGMA user_version = {target};COMMIT;"
                )
                version = target
                continue
            if target == 5:
                if not connection.in_transaction:
                    connection.execute("BEGIN IMMEDIATE")
                _execute_schema(connection, script)
                connection.execute(f"PRAGMA user_version = {target}")
                version = target
                continue
            if isinstance(connection, _StoreConnection) and connection._intent is not None:
                _execute_schema(connection, script)
            else:
                connection.executescript(script)
            connection.execute(f"PRAGMA user_version = {target}")
            version = target


DEFAULT_BACKUP_KEEP = 10


def readonly_uri(path: Path) -> str:
    """Sem WAL existente, evita que até uma leitura crie sidecars na origem."""
    path = Path(path).resolve()
    wal = Path(str(path) + "-wal")
    return path.as_uri() + ("?mode=ro" if wal.exists() else "?mode=ro&immutable=1")


def copy_database(
    source: Path, destination: Path, *, data_root: Path, timeout: float = 30.0
) -> Path:
    """Exporta SQLite + WAL para um arquivo novo, sem checkpoint na origem."""
    source = Path(source).resolve()
    if timeout <= 0:
        raise ValueError("Prazo da cópia deve ser positivo.")
    deadline = time.monotonic() + timeout

    def check_progress(_status, _remaining, _total):
        if time.monotonic() >= deadline:
            raise TimeoutError("Prazo da cópia SQLite excedido; parar os escritores.")

    destination = validate_managed_path(destination, data_root=data_root)
    if source == destination:
        raise ValueError("A cópia não pode substituir a origem.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with locked_path(destination):
        if destination.exists():
            raise FileExistsError("O destino da cópia já existe.")
        fd, temporary = tempfile.mkstemp(prefix=".sqlite-copy-", dir=destination.parent)
        os.close(fd)
        try:
            restrict_private_file(temporary)
            with closing(sqlite3.connect(readonly_uri(source), uri=True)) as source_conn:
                destination_conn = sqlite3.connect(temporary)
                try:
                    source_conn.backup(
                        destination_conn, pages=256, progress=check_progress, sleep=0.05
                    )
                    if destination_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise sqlite3.DatabaseError("Cópia SQLite inválida; original preservado.")
                finally:
                    destination_conn.close()
            with open(temporary, "r+b") as handle:
                os.fsync(handle.fileno())
            os.replace(temporary, destination)
        finally:
            # Só remove o temporário criado por esta chamada, nunca a base original.
            Path(temporary).unlink(missing_ok=True)
    return destination


def backup_database(db_path: Path, *, keep: int = DEFAULT_BACKUP_KEEP) -> Path | None:
    """Copy a live SQLite database to ``backups/`` beside it.

    Uses the online backup API, so the copy is consistent even if another
    connection is writing. Retention is per source database, not shared across modules.
    Returns the backup path, or ``None`` when there is nothing to back up.
    """
    source = Path(db_path)
    if type(keep) is not int or keep < 1:
        raise ValueError("Retenção de backup deve ser um inteiro positivo.")
    if not source.exists():
        return None
    backup_dir = validate_managed_path(source.parent / "backups", data_root=source.parent)
    backup_dir.mkdir(parents=True, exist_ok=True)
    with locked_path(backup_dir / source.stem):
        stamp = _datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        fd, temporary = tempfile.mkstemp(prefix=f".{source.stem}-", suffix=".tmp", dir=backup_dir)
        os.close(fd)
        destination = backup_dir / f"{source.stem}-{stamp}-{Path(temporary).stem[-8:]}.db"
        try:
            restrict_private_file(temporary)
            # Não forçar checkpoint: a API inclui o WAL sem interromper os escritores.
            source_conn = sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)
            try:
                destination_conn = sqlite3.connect(temporary)
                try:
                    source_conn.backup(destination_conn)
                    if destination_conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise sqlite3.DatabaseError("Backup inválido; original preservado.")
                finally:
                    destination_conn.close()
            finally:
                source_conn.close()
            with open(temporary, "r+b") as handle:
                os.fsync(handle.fileno())
            os.replace(temporary, destination)
        except BaseException:
            with suppress(OSError):
                Path(temporary).unlink(missing_ok=True)
            raise
        _prune_backups(backup_dir, keep, stem=source.stem)
        return destination


def _prune_backups(backup_dir: Path, keep: int, *, stem: str) -> None:
    backups = sorted(
        (path for path in backup_dir.glob("*.db") if path.name.startswith(f"{stem}-")),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    for stale in backups[keep:]:
        with suppress(OSError):
            stale.unlink(missing_ok=True)


def _has_rows(connection: sqlite3.Connection, check: str) -> bool:
    return connection.execute(check).fetchone() is not None


def migrate_inventory_json(json_path: Path, connection: sqlite3.Connection) -> bool:
    """Import legacy ``inventory.json`` data into an empty database."""
    path = Path(json_path)
    imported = connection.execute(
        "SELECT value FROM inventory_meta WHERE key = 'legacy_imported'"
    ).fetchone()
    if imported:
        return False
    if (
        not path.exists()
        or _has_rows(connection, _INVENTORY_ITEMS_EMPTY)
        or _has_rows(connection, _MOVEMENTS_EMPTY)
    ):
        connection.execute("INSERT INTO inventory_meta VALUES ('legacy_imported', 1)")
        return False
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ValueError("Estoque legado inválido; migração não concluída.") from error
    if not isinstance(raw, dict):
        raise ValueError("Estoque legado inválido; esperado um objeto JSON.")

    items = raw.get("items") or raw.get("itens", [])
    if not isinstance(items, list):
        raise ValueError("Estoque legado inválido; itens devem ser uma lista.")
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("Estoque legado inválido; item não é um objeto.")
        connection.execute(
            _INVENTORY_ITEM_INSERT,
            (
                str(item.get("id") or ""),
                str(item.get("nome") or ""),
                str(item.get("categoria") or ""),
                int(item.get("quantidade") or 0),
                int(item.get("estoque_min") or 0),
                int(item.get("estoque_max") or 0),
                str(item.get("localizacao") or "em_estoque"),
                str(item.get("created_at") or ""),
                str(item.get("updated_at") or ""),
            ),
        )

    movements = raw.get("movimentacoes", [])
    if not isinstance(movements, list):
        raise ValueError("Estoque legado inválido; movimentações devem ser uma lista.")
    for movement in movements:
        if not isinstance(movement, dict):
            raise ValueError("Estoque legado inválido; movimentação não é um objeto.")
        connection.execute(
            _MOVEMENT_INSERT,
            (
                str(movement.get("id") or ""),
                str(movement.get("item_id") or ""),
                str(movement.get("item_nome") or ""),
                str(movement.get("tipo") or ""),
                int(movement.get("quantidade") or 0),
                int(movement.get("quantidade_anterior") or 0),
                int(movement.get("quantidade_nova") or 0),
                str(movement.get("timestamp") or ""),
            ),
        )
    # Não reimportar itens removidos quando o usuário esvaziar o estoque depois da migração.
    connection.execute("INSERT INTO inventory_meta VALUES ('legacy_imported', 1)")
    return True


def migrate_memories_json(json_path: Path, connection: sqlite3.Connection) -> bool:
    """Import legacy ``memorias.json`` entries into an empty database."""
    path = Path(json_path)
    if connection.execute("SELECT 1 FROM memory_meta WHERE key='legacy_imported'").fetchone():
        return False
    if _has_rows(connection, _MEMORIES_EMPTY):
        connection.execute("INSERT OR IGNORE INTO memory_meta VALUES ('legacy_imported', 1)")
        return False
    if not path.exists():
        connection.execute("INSERT OR IGNORE INTO memory_meta VALUES ('legacy_imported', 1)")
        return False
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(raw, list):
        return False
    for memory in raw:
        if isinstance(memory, dict):
            connection.execute(
                _MEMORY_INSERT,
                (
                    str(memory.get("texto") or ""),
                    str(memory.get("data") or ""),
                    str(memory.get("origem") or "usuario"),
                    str(memory.get("conversation_id") or ""),
                ),
            )
        else:
            connection.execute(_MEMORY_INSERT, (str(memory), "", "usuario", ""))
    connection.execute("INSERT OR IGNORE INTO memory_meta VALUES ('legacy_imported', 1)")
    return _has_rows(connection, _MEMORIES_EMPTY)


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    """Convert a :class:`sqlite3.Row` to a plain dict."""
    return dict(row)
