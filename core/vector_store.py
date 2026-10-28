"""Small local vector store backed by SQLite and cosine distance."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np

from core.file_security import restrict_private_file
from core.operation_control import check_control


class LocalVectorCollection:
    """Subset of the collection API needed by Celsius RAG."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._initialize()

    @contextmanager
    def _connect(self):
        # sqlite3.Connection.__exit__ commits/rolls back but does NOT close.
        # Explicit closing is essential on Windows and for concurrent DB access.
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            connection.execute("PRAGMA journal_mode=DELETE")
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA trusted_schema=OFF")
            yield connection
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._lock, self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS vectors (
                    id TEXT PRIMARY KEY,
                    document TEXT NOT NULL,
                    metadata TEXT NOT NULL,
                    embedding BLOB NOT NULL,
                    dimensions INTEGER NOT NULL
                )
                """
            )
        restrict_private_file(self.path)

    @staticmethod
    def read_document_snapshot(path: Path) -> dict[str, list[Any]]:
        """Read committed passages without an encoder lock or schema writes."""
        result: dict[str, list[Any]] = {"ids": [], "documents": [], "metadatas": []}
        if not path.is_file():
            return result
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            rows = connection.execute(
                "SELECT id, document, metadata FROM vectors ORDER BY id"
            ).fetchall()
        finally:
            connection.close()
        for item_id, document, metadata_json in rows:
            result["ids"].append(item_id)
            result["documents"].append(document)
            result["metadatas"].append(json.loads(metadata_json))
        return result

    @staticmethod
    def read_passage(path: Path, item_id: str) -> tuple[str, dict[str, Any]] | None:
        """Read one committed passage without creating an index or loading vectors."""
        check_control()
        if not path.is_file():
            return None
        connection = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)
        try:
            row = connection.execute(
                "SELECT document, metadata FROM vectors WHERE id=?", (item_id,)
            ).fetchone()
        finally:
            connection.close()
        check_control()
        if row is None or not isinstance(row[0], str):
            return None
        try:
            metadata = json.loads(row[1])
        except (ValueError, TypeError):
            return None
        return (row[0], metadata) if isinstance(metadata, dict) else None

    def count(self) -> int:
        with self._lock, self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) FROM vectors").fetchone()
        return int(row[0]) if row else 0

    def add(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not (len(ids) == len(embeddings) == len(documents) == len(metadatas)):
            raise ValueError("Dados vetoriais com tamanhos incompativeis.")
        rows = []
        for item_id, embedding, document, metadata in zip(
            ids, embeddings, documents, metadatas, strict=True
        ):
            vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
            if not vector.size or not np.isfinite(vector).all():
                raise ValueError("Embedding invalido.")
            rows.append(
                (
                    item_id,
                    document,
                    json.dumps(metadata, ensure_ascii=False),
                    vector.tobytes(),
                    int(vector.size),
                )
            )
        with self._lock, self._connect() as connection:
            connection.executemany(
                """
                INSERT INTO vectors (id, document, metadata, embedding, dimensions)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    document=excluded.document,
                    metadata=excluded.metadata,
                    embedding=excluded.embedding,
                    dimensions=excluded.dimensions
                """,
                rows,
            )

    def replace_managed_document_atomic(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
        receipt: Any,
        ledger: Any,
        document_name: str,
        pages: list[tuple[int | None, str | None]],
        _failure_hook: Any = None,
    ) -> None:
        """Atomically replace managed vectors and source passage receipts.

        SQLite ATTACH + rollback journals uses a super-journal for atomic
        cross-file commit. This is local-filesystem only, not a distributed
        transaction and not a transaction with the business-record catalog.
        """
        from core.module_tool_access import require_sources
        from core.rag_source_provenance import sha256
        from core.resource_access import current_principal, require_module

        require_module("knowledge", "write")
        require_sources("knowledge")
        if (
            not ids
            or not (len(ids) == len(embeddings) == len(documents) == len(metadatas) == len(pages))
            or len(ids) != len(set(ids))
            or current_principal().id != receipt.owner_id
        ):
            raise ValueError("Invalid managed source update")
        # Fail before any attempt to change a WAL ledger's journaling mode.
        # All attached databases must use rollback journaling for the
        # cross-file super-journal atomicity guarantee.
        with sqlite3.connect(ledger.path, timeout=3) as mode_check:
            mode = mode_check.execute("PRAGMA journal_mode").fetchone()[0].lower()
        if mode != "delete":
            raise RuntimeError("Cross-database atomicity requires SQLite DELETE journals")
        if not ledger.validate_source(receipt):
            raise PermissionError("Managed source no longer valid")
        rows = []
        passage_rows = []
        for item_id, embedding, document, metadata, (page, page_digest) in zip(
            ids, embeddings, documents, metadatas, pages, strict=True
        ):
            if (
                metadata.get("owner_id") != receipt.owner_id
                or metadata.get("provenance_mode") != "managed"
                or metadata.get("source_record_id") != receipt.record_id
                or metadata.get("source_file_sha256") != receipt.sha256
                or metadata.get("source_revision") != receipt.revision
                or metadata.get("stored_filename") != receipt.stored_filename
                or metadata.get("nome_doc") != document_name
            ):
                raise PermissionError("Managed vector metadata does not match its trusted origin")
            vector = np.asarray(embedding, dtype=np.float32).reshape(-1)
            if not vector.size or not np.isfinite(vector).all():
                raise ValueError("Invalid managed embedding")
            rows.append(
                (
                    item_id,
                    document,
                    json.dumps(metadata, ensure_ascii=False),
                    vector.tobytes(),
                    int(vector.size),
                )
            )
            passage_rows.append(
                (
                    receipt.owner_id,
                    receipt.record_id,
                    item_id,
                    sha256(document.encode("utf-8")),
                    page,
                    page_digest,
                )
            )
        with self._lock, self._connect() as db:
            db.execute("ATTACH DATABASE ? AS source_ledger", (str(ledger.path),))
            main_journal = db.execute("PRAGMA main.journal_mode").fetchone()[0].lower()
            source_journal = db.execute("PRAGMA source_ledger.journal_mode").fetchone()[0].lower()
            if main_journal != "delete" or source_journal != "delete":
                raise RuntimeError("Cross-database atomicity requires SQLite DELETE journals")
            db.execute("BEGIN IMMEDIATE")
            # SQLite write lock prevents concurrent ledger revision/tombstone
            # updates before our commit; source authority remains fail-closed
            # when queried, and retrieval rechecks subsequent revocations.
            saved = db.execute(
                "SELECT stored_filename,file_sha256,revision,revoked "
                "FROM source_ledger.managed_sources WHERE owner_id=? AND record_id=?",
                (receipt.owner_id, receipt.record_id),
            ).fetchone()
            if saved != (receipt.stored_filename, receipt.sha256, receipt.revision, 0):
                raise PermissionError("Managed source was modified or revoked before commit")
            # Check the external authority and the original file again.
            if not ledger.validate_source(receipt):
                raise PermissionError("Managed source was revoked before commit")
            prior = db.execute("SELECT id,metadata FROM main.vectors").fetchall()
            stale_ids = []
            for existing_id, encoded_meta in prior:
                old = json.loads(encoded_meta)
                if old.get("nome_doc") == document_name:
                    if (
                        old.get("provenance_mode") == "managed"
                        and old.get("source_record_id") != receipt.record_id
                    ):
                        raise PermissionError("Another managed record owns the document name")
                    if existing_id not in ids:
                        stale_ids.append(existing_id)
            db.executemany(
                "INSERT INTO main.vectors (id,document,metadata,embedding,dimensions) "
                "VALUES (?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
                "document=excluded.document,metadata=excluded.metadata,"
                "embedding=excluded.embedding,dimensions=excluded.dimensions",
                rows,
            )
            if _failure_hook is not None:
                _failure_hook("after_vectors")
            db.execute(
                "DELETE FROM source_ledger.managed_passages WHERE owner_id=? AND record_id=?",
                (receipt.owner_id, receipt.record_id),
            )
            db.executemany(
                "INSERT INTO source_ledger.managed_passages "
                "(owner_id,record_id,chunk_id,chunk_sha256,source_page,page_text_sha256) "
                "VALUES (?,?,?,?,?,?)",
                passage_rows,
            )
            if _failure_hook is not None:
                _failure_hook("after_passages")
            if stale_ids:
                db.executemany(
                    "DELETE FROM main.vectors WHERE id=?",
                    ((item_id,) for item_id in stale_ids),
                )
            if _failure_hook is not None:
                _failure_hook("before_commit")
            # _connect commits BOTH attached databases together on exit.

    def get(self, where: dict[str, Any] | None = None) -> dict[str, list[Any]]:
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, document, metadata FROM vectors ORDER BY id"
            ).fetchall()
        result: dict[str, list[Any]] = {"ids": [], "documents": [], "metadatas": []}
        for item_id, document, metadata_json in rows:
            metadata = json.loads(metadata_json)
            if where and any(metadata.get(key) != value for key, value in where.items()):
                continue
            result["ids"].append(item_id)
            result["documents"].append(document)
            result["metadatas"].append(metadata)
        return result

    def get_by_ids(self, ids: list[str]) -> dict[str, tuple[str, dict[str, Any]]]:
        """Read the *current* SQLite passages before exposing RAG context.

        Avoid stale BM25 caches and deleted chunks without scanning the whole
        document set. IDs are parameters, never interpolated from model text.
        """
        if not ids:
            return {}
        ordered = list(dict.fromkeys(ids))
        results: dict[str, tuple[str, dict[str, Any]]] = {}
        with self._lock, self._connect() as connection:
            for start in range(0, len(ordered), 800):
                batch = ordered[start : start + 800]
                placeholders = ",".join("?" for _ in batch)
                rows = connection.execute(
                    f"SELECT id, document, metadata FROM vectors WHERE id IN ({placeholders})",
                    batch,
                ).fetchall()
                for item_id, document, meta in rows:
                    results[item_id] = (document, json.loads(meta))
        return results

    def delete(self, *, ids: list[str]) -> None:
        if not ids:
            return
        with self._lock, self._connect() as connection:
            connection.executemany(
                "DELETE FROM vectors WHERE id = ?", ((item_id,) for item_id in ids)
            )

    def query(
        self,
        *,
        query_embeddings: list[list[float]],
        n_results: int,
        candidate_filter: Callable[[str, str, dict[str, Any]], bool] | None = None,
    ) -> dict[str, list[list[Any]]]:
        if not query_embeddings or n_results <= 0:
            return {"ids": [[]], "documents": [[]], "distances": [[]], "metadatas": [[]]}
        query = np.asarray(query_embeddings[0], dtype=np.float32).reshape(-1)
        with self._lock, self._connect() as connection:
            rows = connection.execute(
                "SELECT id, document, metadata, embedding, dimensions FROM vectors ORDER BY rowid"
            ).fetchall()

        ranked: list[tuple[float, str, str, dict[str, Any]]] = []
        query_norm = float(np.linalg.norm(query))
        if not np.isfinite(query).all() or not np.isfinite(query_norm):
            raise ValueError("Embedding de consulta inválido.")
        for position, (item_id, document, metadata_json, blob, dimensions) in enumerate(rows):
            if position % 1024 == 0:
                check_control()
            if dimensions != query.size:
                continue
            if len(blob) != dimensions * 4:
                continue
            vector = np.frombuffer(blob, dtype=np.float32, count=dimensions)
            if not np.isfinite(vector).all():
                continue
            try:
                metadata = json.loads(metadata_json)
            except (TypeError, ValueError):
                continue
            denominator = query_norm * float(np.linalg.norm(vector))
            similarity = float(np.dot(query, vector) / denominator) if denominator else 0.0
            distance = 1.0 - max(-1.0, min(1.0, similarity))
            ranked.append((distance, item_id, document, metadata))
        ranked.sort(key=lambda item: item[0])
        selected = []
        for item in ranked:
            if candidate_filter is not None:
                check_control()
                if not isinstance(item[3], dict) or not candidate_filter(item[1], item[2], item[3]):
                    continue
            selected.append(item)
            if len(selected) >= n_results:
                break
        check_control()
        return {
            "ids": [[item[1] for item in selected]],
            "documents": [[item[2] for item in selected]],
            "distances": [[item[0] for item in selected]],
            "metadatas": [[item[3] for item in selected]],
        }
