"""ML.3.18 — external authoritative tombstones for RAG-managed documents.

This is an OPT-IN trust anchor independent of the restorable RAG data_dir.
Provision and protect the authority *outside* the normal RAG backup set.
No local SQLite backup can erase tombstones kept in this distinct authority.

The authority is not tamperproof if an administrator rolls back this external
root too, and does not claim to survive destruction of that external storage.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from core.file_security import restrict_private_file

ENV_ROOT = "CELSIUS_RAG_REVOCATION_AUTHORITY_DIR"
_FILENAME = "external_revocations.sqlite3"


def _digest(kind: str, name: str) -> str:
    return hashlib.sha256(f"celsius:ml318:{kind}:{name}".encode()).hexdigest()


def _safe_root(root: Path, data_dir: Path) -> Path:
    root = Path(root).absolute()
    data_dir = Path(data_dir).absolute()
    if not root.is_absolute() or root == data_dir or root.is_relative_to(data_dir):
        raise PermissionError("Autoridade de revogações não pode estar sob data_dir.")
    if not root.is_dir():
        raise PermissionError("Autoridade não provisionada: armazenamento externo ausente.")
    # Any symlink on the path may transparently redirect to a restorable folder.
    for candidate in (root, *root.parents):
        if candidate.is_symlink():
            raise PermissionError("Caminho simbólico não permitido na autoridade.")
    if root.resolve() == data_dir.resolve() or root.resolve().is_relative_to(data_dir.resolve()):
        raise PermissionError("Autoridade deve ficar fora do backup de dados RAG.")
    return root


class RevocationAuthority:
    """Independent, monotonic-only tombstones for source IDs per trusted owner."""

    def __init__(self, root: Path, *, data_dir: Path):
        self.root = _safe_root(root, data_dir)
        self.path = self.root / _FILENAME
        if self.path.is_symlink() or not self.path.is_file():
            raise PermissionError("Autoridade ausente: revogações não podem ser verificadas.")
        with self._connection(write=False) as db:
            # Refuse uninitialized or malformed databases, never silently
            # create an empty authority after a restore or lost storage.
            meta = db.execute("SELECT value FROM authority_meta WHERE key='schema'").fetchone()
            if meta != ("ml318-v1",):
                raise PermissionError("Versão da autoridade inválida.")

    @classmethod
    def provision(cls, root: Path, *, data_dir: Path) -> RevocationAuthority:
        """EXPLICIT administrator bootstrap, never invoked by a RAG read."""
        directory = _safe_root(root, data_dir)
        file = directory / _FILENAME
        if file.is_symlink():
            raise PermissionError("Autoridade simbólica não é permitida.")
        if file.exists():
            return cls(directory, data_dir=data_dir)
        # O_EXCL prevents accidental re-provision of an existing database.
        fd = os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.close(fd)
        try:
            # sqlite3.Connection.__exit__ commits but does NOT close the
            # handle. On Windows an open handle blocks restore/rename.
            with closing(sqlite3.connect(file, timeout=10)) as db:
                db.execute("PRAGMA journal_mode=DELETE")
                db.execute("PRAGMA synchronous=FULL")
                db.execute("PRAGMA trusted_schema=OFF")
                db.execute(
                    "CREATE TABLE authority_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
                )
                db.execute("INSERT INTO authority_meta(key,value) VALUES ('schema','ml318-v1')")
                db.execute(
                    "CREATE TABLE revoked_sources ("
                    "owner_key TEXT NOT NULL, record_key TEXT NOT NULL,"
                    "PRIMARY KEY(owner_key,record_key))"
                )
                db.commit()
            restrict_private_file(file)
        except BaseException:
            file.unlink(missing_ok=True)
            raise
        return cls(directory, data_dir=data_dir)

    @contextmanager
    def _connection(self, *, write: bool):
        # mode=rw (not r/w/c) refuses to auto-create missing authority files.
        if self.path.is_symlink() or not self.path.is_file():
            raise PermissionError("Autoridade indisponível: fail-closed.")
        uri = self.path.resolve().as_uri() + ("?mode=rw" if write else "?mode=ro")
        try:
            db = sqlite3.connect(uri, uri=True, timeout=10)
        except sqlite3.Error as exc:
            raise PermissionError("Falha ao consultar autoridade de revogações.") from exc
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            if write:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.commit()
        except BaseException:
            if write:
                db.rollback()
            raise
        finally:
            db.close()

    def is_revoked(self, owner: str, record_id: str) -> bool:
        if not owner or not record_id:
            raise ValueError("Identificador da origem inválido.")
        try:
            with self._connection(write=False) as db:
                row = db.execute(
                    "SELECT 1 FROM revoked_sources WHERE owner_key=? AND record_key=?",
                    (_digest("owner", owner), _digest("record", record_id)),
                ).fetchone()
                return bool(row)
        except sqlite3.Error as exc:
            raise PermissionError("Autoridade de revogações inacessível.") from exc

    def revoke(self, owner: str, record_id: str) -> None:
        """Commit external tombstone BEFORE local DB/file deletion.

        Monotonic: no un-revoke method or DELETE path exists here.
        """
        if not owner or not record_id or len(record_id) > 128:
            raise ValueError("Identificador da origem inválido.")
        try:
            with self._connection(write=True) as db:
                db.execute(
                    "INSERT OR IGNORE INTO revoked_sources (owner_key,record_key) VALUES (?,?)",
                    (_digest("owner", owner), _digest("record", record_id)),
                )
        except sqlite3.Error as exc:
            raise PermissionError("Revogação externa não pôde ser persistida.") from exc
