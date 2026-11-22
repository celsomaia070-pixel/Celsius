"""ML.3.11: trusted managed-file provenance and durable source revocation.

The managed library, not caller-supplied RAG metadata, enrolls source bytes.
Only sources in the private library root can receive verified file receipts.
This ledger is a local integrity/access control, not a cryptographic signature
against an attacker who can write both the SQLite ledger and managed files.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.file_security import restrict_private_file
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
from core.resource_access import current_principal

_MAX_SOURCE_BYTES = 128 * 1024 * 1024


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class SourceReceipt:
    owner_id: str
    record_id: str
    sha256: str
    revision: int
    stored_filename: str


def trusted_file_bytes(root: Path, stored_filename: str) -> bytes:
    """Reject traversal and symlinks; detect concurrent ordinary modifications."""
    root = root.resolve()
    if (
        not stored_filename
        or Path(stored_filename).name != stored_filename
        or stored_filename in (".", "..")
    ):
        raise ValueError("Nome de arquivo gerenciado inválido.")
    path = root / stored_filename
    if path.is_symlink() or not path.is_file() or path.resolve().parent != root:
        raise ValueError("Fonte gerenciada ausente ou fora do diretório autorizado.")
    before = path.stat()
    if before.st_size > _MAX_SOURCE_BYTES:
        raise ValueError("Fonte gerenciada excede o limite.")
    data = path.read_bytes()
    after = path.stat()
    if (before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_ino,
        after.st_size,
        after.st_mtime_ns,
    ) or len(data) != after.st_size:
        raise ValueError("Fonte modificada durante a leitura.")
    return data


class SourceLedger:
    """Independent source/fragment registry scoped by the authenticated owner."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.root = (self.data_dir / "documents" / "files").resolve()
        self.path = self.data_dir / "documents" / "rag_source_ledger.sqlite3"
        authority_location = os.environ.get(ENV_ROOT, "").strip()
        # Opt-in guarded deployment: external tombstones are outside the
        # normal restorable RAG data directory. An unavailable configured
        # authority denies access, never silently falls back to local state.
        self.authority = (
            RevocationAuthority(Path(authority_location), data_dir=self.data_dir)
            if authority_location
            else None
        )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS managed_sources (
                owner_id TEXT NOT NULL, record_id TEXT NOT NULL,
                stored_filename TEXT NOT NULL, document_name TEXT NOT NULL,
                file_sha256 TEXT NOT NULL, revision INTEGER NOT NULL,
                revoked INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY(owner_id, record_id)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS managed_passages (
                owner_id TEXT NOT NULL, record_id TEXT NOT NULL,
                chunk_id TEXT NOT NULL, chunk_sha256 TEXT NOT NULL,
                source_page INTEGER, page_text_sha256 TEXT,
                PRIMARY KEY(owner_id, record_id, chunk_id)
            )""")
        restrict_private_file(self.path)

    @contextmanager
    def _connect(self):
        # Ensure SQLite handles release immediately, not on Python GC.
        db = sqlite3.connect(self.path, timeout=10)
        try:
            db.execute("PRAGMA journal_mode=DELETE")
            db.execute("PRAGMA synchronous=FULL")
            db.execute("PRAGMA trusted_schema=OFF")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    @staticmethod
    def _owner() -> str:
        owner = current_principal().id
        if not isinstance(owner, str) or not owner or len(owner) > 256:
            raise PermissionError("Identidade de conta inválida para a origem RAG.")
        return owner

    def enroll(self, record_id: str, document_name: str, stored_filename: str) -> SourceReceipt:
        """Version trusted file bytes; tombstones cannot be silently resurrected."""
        if not isinstance(record_id, str) or not record_id or len(record_id) > 128:
            raise ValueError("ID de documento gerenciado inválido.")
        owner = self._owner()
        # A revoked record must be rejected even when its file is already gone.
        # The transaction below checks again after hashing to close this race.
        if self.source_is_revoked(record_id):
            raise PermissionError("Documento revogado: crie um novo registro autorizado.")
        fingerprint = sha256(trusted_file_bytes(self.root, stored_filename))
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT file_sha256, revision, revoked FROM managed_sources "
                "WHERE owner_id=? AND record_id=?",
                (owner, record_id),
            ).fetchone()
            if previous and previous[2]:
                raise PermissionError("Documento revogado: crie um novo registro autorizado.")
            if previous:
                version = previous[1] + (previous[0] != fingerprint)
                db.execute(
                    "UPDATE managed_sources SET stored_filename=?, document_name=?, "
                    "file_sha256=?, revision=? WHERE owner_id=? AND record_id=?",
                    (stored_filename, document_name, fingerprint, version, owner, record_id),
                )
                if previous[0] != fingerprint:
                    db.execute(
                        "DELETE FROM managed_passages WHERE owner_id=? AND record_id=?",
                        (owner, record_id),
                    )
            else:
                version = 1
                db.execute(
                    "INSERT INTO managed_sources "
                    "(owner_id, record_id, stored_filename, document_name, file_sha256, revision) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (owner, record_id, stored_filename, document_name, fingerprint, version),
                )
        return SourceReceipt(owner, record_id, fingerprint, version, stored_filename)

    def verified_pdf_pages(self, receipt: SourceReceipt) -> list[tuple[int, str]]:
        """Extract physical 1-based pages from the exact hashed PDF bytes.

        Text/OCR summaries, unsupported/large PDFs and scanned-only PDFs do
        not receive a page claim. A page claim is not a page-layout attestation.
        """
        if not receipt.stored_filename.lower().endswith(".pdf") or not self.validate_source(
            receipt
        ):
            return []
        import io

        try:
            from pypdf import PdfReader

            blob = trusted_file_bytes(self.root, receipt.stored_filename)
            if sha256(blob) != receipt.sha256:
                return []
            reader = PdfReader(io.BytesIO(blob), strict=True)
            if reader.is_encrypted or not (1 <= len(reader.pages) <= 48):
                return []
            pages = []
            for page_no, page in enumerate(reader.pages, start=1):
                content = str(page.extract_text() or "").strip()
                if content:
                    pages.append((page_no, content))
            return pages
        except (OSError, ValueError, TypeError, ImportError, Exception):
            # Invalid/scanned PDF is not a failure of ordinary RAG processing;
            # indexer may fall back but must mark physical pages unverified.
            return []

    def register_passages(
        self,
        receipt: SourceReceipt,
        rows: list[tuple[str, str, int | None, str | None]],
    ) -> None:
        """Called only after successful SQLite vector persistence."""
        if self._owner() != receipt.owner_id or not self.validate_source(receipt):
            raise PermissionError("Fonte gerenciada não está íntegra/ativa.")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            # A newer enrollment or a revocation can commit between the
            # initial source check and this write transaction. Recheck under
            # the SQLite write lock before replacing any passage receipts.
            current = db.execute(
                "SELECT stored_filename, file_sha256, revision, revoked "
                "FROM managed_sources WHERE owner_id=? AND record_id=?",
                (receipt.owner_id, receipt.record_id),
            ).fetchone()
            if current != (receipt.stored_filename, receipt.sha256, receipt.revision, 0):
                raise PermissionError("Revisão de fonte mudou durante registro dos trechos.")
            db.execute(
                "DELETE FROM managed_passages WHERE owner_id=? AND record_id=?",
                (receipt.owner_id, receipt.record_id),
            )
            db.executemany(
                "INSERT INTO managed_passages "
                "(owner_id, record_id, chunk_id, chunk_sha256, source_page, page_text_sha256) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (
                        receipt.owner_id,
                        receipt.record_id,
                        chunk_id,
                        sha256(text.encode("utf-8")),
                        page,
                        page_digest,
                    )
                    for chunk_id, text, page, page_digest in rows
                ],
            )

    def current_receipt(self, record_id: str, stored_filename: str) -> SourceReceipt:
        """Read existing exact ledger revision; never enroll or rewrite on recovery."""
        owner = self._owner()
        with self._connect() as db:
            row = db.execute(
                "SELECT stored_filename, file_sha256, revision, revoked "
                "FROM managed_sources WHERE owner_id=? AND record_id=?",
                (owner, record_id),
            ).fetchone()
        if not row or row[3] or row[0] != stored_filename:
            raise PermissionError("Origem não cadastrada ou revogada para recuperação.")
        receipt = SourceReceipt(owner, record_id, row[1], int(row[2]), row[0])
        if not self.validate_source(receipt):
            raise PermissionError("Origem não autorizada, alterada ou revogada.")
        return receipt

    def passage_ids(self, receipt: SourceReceipt) -> list[str]:
        if not self.validate_source(receipt):
            raise PermissionError("Origem não autorizada para conferir o índice.")
        with self._connect() as db:
            rows = db.execute(
                "SELECT chunk_id FROM managed_passages WHERE owner_id=? AND record_id=? "
                "ORDER BY chunk_id",
                (receipt.owner_id, receipt.record_id),
            ).fetchall()
        return [row[0] for row in rows]

    def validate_source(self, receipt: SourceReceipt) -> bool:
        if self._owner() != receipt.owner_id:
            return False
        if self.authority is not None:
            try:
                if self.authority.is_revoked(receipt.owner_id, receipt.record_id):
                    return False
            except PermissionError:
                return False  # fail closed when the external authority is down
        with self._connect() as db:
            row = db.execute(
                "SELECT stored_filename, file_sha256, revision, revoked "
                "FROM managed_sources WHERE owner_id=? AND record_id=?",
                (receipt.owner_id, receipt.record_id),
            ).fetchone()
        if (
            not row
            or row[3]
            or row[:3]
            != (
                receipt.stored_filename,
                receipt.sha256,
                receipt.revision,
            )
        ):
            return False
        try:
            return sha256(trusted_file_bytes(self.root, row[0])) == receipt.sha256
        except (OSError, ValueError):
            return False

    def valid_passage(self, chunk_id: str, chunk: str, meta: dict[str, Any]) -> bool:
        if meta.get("provenance_mode") != "managed":
            return False
        owner = self._owner()
        if owner != meta.get("owner_id"):
            return False
        try:
            receipt = SourceReceipt(
                owner,
                meta["source_record_id"],
                meta["source_file_sha256"],
                int(meta["source_revision"]),
                meta["stored_filename"],
            )
            page = meta.get("source_page")
            page_digest = meta.get("page_text_sha256")
        except (KeyError, ValueError, TypeError):
            return False
        if not self.validate_source(receipt):
            return False
        with self._connect() as db:
            saved = db.execute(
                "SELECT p.chunk_sha256, p.source_page, p.page_text_sha256, s.document_name "
                "FROM managed_passages p JOIN managed_sources s "
                "ON s.owner_id=p.owner_id AND s.record_id=p.record_id "
                "WHERE p.owner_id=? AND p.record_id=? AND p.chunk_id=? "
                "AND s.revoked=0 AND s.stored_filename=? AND s.file_sha256=? AND s.revision=?",
                (
                    owner,
                    receipt.record_id,
                    chunk_id,
                    receipt.stored_filename,
                    receipt.sha256,
                    receipt.revision,
                ),
            ).fetchone()
        return bool(
            saved
            and saved[0] == sha256(chunk.encode("utf-8"))
            and saved[1] == page
            and saved[2] == page_digest
            and meta.get("chunk_sha256") == saved[0]
            and meta.get("nome_doc") == saved[3]
        )

    def revoke(self, record_id: str) -> None:
        """Commit tombstone before deleting vectors or the managed file."""
        owner = self._owner()
        if self.authority is not None:
            # Persist the external tombstone FIRST. A crash before touching
            # the restorable ledger must still deny any later restoration.
            self.authority.revoke(owner, record_id)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "INSERT OR IGNORE INTO managed_sources "
                "(owner_id, record_id, stored_filename, document_name, file_sha256, revision, revoked) "
                "VALUES (?, ?, '', '', '', 0, 1)",
                (owner, record_id),
            )
            db.execute(
                "UPDATE managed_sources SET revoked=1 WHERE owner_id=? AND record_id=?",
                (owner, record_id),
            )
            db.execute(
                "DELETE FROM managed_passages WHERE owner_id=? AND record_id=?",
                (owner, record_id),
            )

    def owns_record(self, record_id: str, stored_filename: str) -> bool:
        """Independent owner binding for DocumentLibrary, including pending jobs."""
        with self._connect() as db:
            row = db.execute(
                "SELECT stored_filename, revoked FROM managed_sources "
                "WHERE owner_id=? AND record_id=?",
                (self._owner(), record_id),
            ).fetchone()
        if self.authority is not None:
            try:
                if self.authority.is_revoked(self._owner(), record_id):
                    return False
            except PermissionError:
                return False
        return bool(row and row[0] == stored_filename and not row[1])

    def source_is_revoked(self, record_id: str) -> bool:
        if self.authority is not None and self.authority.is_revoked(self._owner(), record_id):
            return True
        with self._connect() as db:
            row = db.execute(
                "SELECT revoked FROM managed_sources WHERE owner_id=? AND record_id=?",
                (self._owner(), record_id),
            ).fetchone()
        return bool(row and row[0])

    def legacy_inventory(self, legacy_vectors_path: Path) -> dict[str, int | bool]:
        """Read-only quarantine planning; never guess legacy source owner."""
        if not legacy_vectors_path.is_file():
            return {"present": False, "chunks": 0, "unattributed": 0, "auto_migrated": False}
        # SQLite URI mode=ro: no schema changes, file permissions changes or
        # implicit owner assignment when auditing an existing legacy index.
        with sqlite3.connect(legacy_vectors_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            rows = db.execute("SELECT metadata FROM vectors").fetchall()
        return {
            "present": True,
            "chunks": len(rows),
            "unattributed": sum(not json.loads(meta).get("source_record_id") for (meta,) in rows),
            "auto_migrated": False,
        }
