"""Durable, fail-closed reservation of incoming chat request IDs.

This is a guard against accidental replay, not a replayable job store.
Only account IDs, client keys and SHA-256 fingerprints are persisted; no text
or attachments are retained in this table. Reservations are never evicted
automatically because old request IDs may have produced external effects.
"""

from __future__ import annotations

import sqlite3
import time
from pathlib import Path

from core.file_security import validate_managed_path
from core.json_persistence import locked_path
from core.sqlite_store import connect


class ChatRequestLedger:
    def __init__(self, data_dir: Path):
        self.path = validate_managed_path(
            Path(data_dir) / "chat_request_ids.db", data_root=Path(data_dir)
        )

    def reserve(self, principal_id: str, request_id: str, fingerprint: str) -> bool:
        """Return True only to the first claimant; reject modified replays.

        Database failures must propagate so callers refuse to execute the turn.
        A crash after reservation may require reviewing history and using a
        new key; automatically freeing a key could repeat an external effect.
        """
        # Serialize WAL bootstrap and reservation across threads/processes.
        with locked_path(self.path), connect(self.path) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS request_ids (
                    principal_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    PRIMARY KEY (principal_id, request_id)
                )"""
            )
            inserted = db.execute(
                "INSERT OR IGNORE INTO request_ids VALUES (?, ?, ?, ?)",
                (principal_id, request_id, fingerprint, time.time()),
            ).rowcount
            if inserted:
                return True
            row = db.execute(
                "SELECT fingerprint FROM request_ids WHERE principal_id=? AND request_id=?",
                (principal_id, request_id),
            ).fetchone()
            if row is None:
                raise sqlite3.OperationalError("Request reservation not readable.")
            if row["fingerprint"] != fingerprint:
                raise ValueError(
                    "Identificador reutilizado com conteúdo diferente. Crie um novo pedido."
                )
            return False
