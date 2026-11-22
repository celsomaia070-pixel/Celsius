"""Offline, data-preserving privacy upgrade; never infer an account owner."""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from contextlib import closing
from pathlib import Path

from core.file_security import validate_managed_path
from core.json_persistence import locked_path
from core.sqlite_store import (
    SCHEMA_VERSION,
    connect,
    copy_database,
    db_path_for,
    init_schema,
    readonly_uri,
)


def plan_migration(memory_file: Path) -> dict:
    memory_file = Path(memory_file).resolve()
    database = db_path_for(memory_file)
    rows = []
    version = 0
    if database.exists():
        with closing(sqlite3.connect(readonly_uri(database), uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if version > SCHEMA_VERSION:
                raise ValueError("Banco com versão futura; não migrar com este código.")
            if connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='memories'"
            ).fetchone():
                columns = {row[1] for row in connection.execute("PRAGMA table_info(memories)")}
                if version >= 5 and not {"scope_version", "scope", "owner_id"} <= columns:
                    raise ValueError("Schema de privacidade inválido; restaurar cópia compatível.")
                rows = [
                    dict(row) for row in connection.execute("SELECT * FROM memories ORDER BY id")
                ]
    legacy_bytes = memory_file.read_bytes() if memory_file.exists() else b""
    digest = hashlib.sha256(
        json.dumps(
            {
                "version": version,
                "rows": rows,
                "legacy_hash": hashlib.sha256(legacy_bytes).hexdigest(),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return {
        "target_schema": SCHEMA_VERSION,
        "current_schema": version,
        "memory_rows": len(rows),
        "unassigned_rows": sum(row.get("scope_version", 0) == 0 for row in rows),
        "plan_digest": digest,
        "policy": "preserve_unassigned; never_infer_owner",
    }


def apply_migration(
    memory_file: Path, *, data_dir: Path, expected_digest: str, writers_stopped: bool
) -> dict:
    if not writers_stopped:
        raise ValueError("Pare os escritores Celsius antes da migração.")
    memory_file = Path(memory_file).resolve()
    database = db_path_for(memory_file)
    with locked_path(database):
        report = plan_migration(memory_file)
        if report["plan_digest"] != expected_digest:
            raise ValueError("Memórias alteradas após o plano; gere uma nova revisão.")
        if report["current_schema"] == SCHEMA_VERSION:
            return {**report, "state": "already_current"}
        backup_created = False
        if database.exists():
            destination = validate_managed_path(
                Path(data_dir)
                / "privacy_scope_backups"
                / f"memory-before-v5-{secrets.token_hex(8)}.db",
                data_root=Path(data_dir),
            )
            copy_database(database, destination, data_root=Path(data_dir))
            backup_created = True
        with connect(database) as connection:
            init_schema(connection)
        return {**report, "state": "applied", "private_database_backup_created": backup_created}
