"""Experimental exact tenant cache. Only activated by explicit RAG feature flag.

Uses independent SQLite snapshots; cached IDs must be revalidated in RAGService
before any context is returned. Never replaces source/permission enforcement.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections import OrderedDict
from contextlib import closing
from pathlib import Path

import numpy as np

from core.operation_control import OperationTimeoutError, cancellable_lock, check_control
from core.rag_isolation import eligible_chunk, rag_db_path, rag_owner_id
from core.rag_source_provenance import SourceLedger
from core.resource_access import current_principal, require_module

MAX_ROWS = 100_000
MAX_DIM = 2048
MAX_BYTES = 512 * 1024 * 1024
NEAR_TIE_MARGIN = 0.001


def _score_scalar(query: np.ndarray, vector: np.ndarray, query_norm: float) -> float:
    """Keep the legacy float32 cosine operations for near-tie refinement."""
    norm = query_norm * float(np.linalg.norm(vector))
    score = float(np.dot(query, vector) / norm) if norm else 0.0
    return max(-1.0, min(1.0, score))


def _file_identity(path: Path) -> tuple[int, int, int, int, int]:
    """Detect replacement and in-place restoration that PRAGMA data_version misses.

    This is a conservative invalidation heuristic, not an authenticated file
    signature; an adversary able to forge all file metadata remains out of scope.
    """
    if path.is_symlink() or not path.is_file():
        raise RuntimeError("SQLite source disappeared or became a symlink.")
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _readonly(path: Path):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Account index must exist; no legacy auto migration.")
    # A synchronized manager may evict a cache built by another worker.
    # check_same_thread=False is safe ONLY because the manager serializes
    # all query, rebuild and close operations with its RLock.
    return sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=10,
        check_same_thread=False,
    )


class AccountMatrix:
    """Single-owner immutable matrix with active DB version and ledger checks."""

    def __init__(self, data_dir: Path, *, dimension: int, max_bytes: int):
        check_control()
        require_module("knowledge", "read")
        self.owner = rag_owner_id()
        if self.owner == "local" or not current_principal().allows("knowledge", "read"):
            raise PermissionError("Authenticated knowledge-read principal required.")
        if dimension < 1 or dimension > MAX_DIM:
            raise ValueError("Invalid embedding dimension.")
        self.data_dir = Path(data_dir)
        self.path = rag_db_path(self.data_dir, self.owner)
        self.ledger_path = self.data_dir / "documents" / "rag_source_ledger.sqlite3"
        self.dimension = dimension
        self.closed = False
        self._db = _readonly(self.path)
        self._ledger_connection: sqlite3.Connection | None = None
        try:
            check_control()
            with closing(_readonly(self.ledger_path)) as _ledger_probe:
                _ledger_probe.execute("SELECT 1 FROM managed_sources LIMIT 1").fetchall()
            self._ledger_connection = _readonly(self.ledger_path)
            raw_count = self._db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
            if raw_count > MAX_ROWS or raw_count * (dimension * 4 + 4) > max_bytes:
                raise MemoryError("Per-account cache budget exceeded before allocation.")
            check_control()
            matrix = np.empty((raw_count, dimension), dtype=np.float32)
            ids: list[str] = []
            cursor = self._db.execute(
                "SELECT id,document,metadata,embedding,dimensions FROM vectors ORDER BY rowid"
            )
            while batch := cursor.fetchmany(512):
                check_control()
                for item_id, doc, raw_meta, raw_vec, dims in batch:
                    if dims != dimension or len(raw_vec) != 4 * dimension:
                        continue
                    try:
                        meta = json.loads(raw_meta)
                    except (TypeError, ValueError):
                        continue
                    if not eligible_chunk(self.owner, doc, meta):
                        continue
                    v = np.frombuffer(raw_vec, dtype="<f4", count=dimension)
                    if not np.isfinite(v).all():
                        continue
                    matrix[len(ids), :] = v
                    ids.append(item_id)
            self.ids = ids
            self.matrix = matrix[: len(ids)]
            self.norms = np.linalg.norm(self.matrix, axis=1)
            check_control()
            # A fatia mantém o buffer inteiro vivo, inclusive linhas rejeitadas pela política.
            self.bytes = int(matrix.nbytes + self.norms.nbytes)
            self.vector_version = self._db.execute("PRAGMA data_version").fetchone()[0]
            self.vector_file_identity = _file_identity(self.path)
            self.ledger_file_identity = _file_identity(self.ledger_path)
            self.ledger_version = self._ledger_connection.execute("PRAGMA data_version").fetchone()[
                0
            ]
            check_control()
        except BaseException:
            self.close()
            raise

    def close(self):
        if not self.closed:
            self._db.close()
            if self._ledger_connection is not None:
                self._ledger_connection.close()
            self.closed = True
            # Fechar conexões não libera matrizes se outro código ainda guarda a instância.
            self.matrix = np.empty((0, self.dimension), dtype=np.float32)
            self.norms = np.empty(0, dtype=np.float32)
            self.ids = []
            self.bytes = 0

    def _check_version(self):
        check_control()
        require_module("knowledge", "read")
        if self.closed:
            raise RuntimeError("Cache already evicted.")
        if self._ledger_connection is None:
            raise RuntimeError("Ledger connection unavailable: invalidate snapshot.")
        if rag_owner_id() != self.owner:
            raise PermissionError("Cache belongs to another account.")
        if _file_identity(self.path) != self.vector_file_identity:
            raise RuntimeError("Vector DB changed: SQLite file identity or metadata differs.")
        if _file_identity(self.ledger_path) != self.ledger_file_identity:
            raise RuntimeError("Ledger changed: SQLite file identity or metadata differs.")
        if self._db.execute("PRAGMA data_version").fetchone()[0] != self.vector_version:
            raise RuntimeError("Vector DB changed: invalidate snapshot.")
        if (
            self._ledger_connection.execute("PRAGMA data_version").fetchone()[0]
            != self.ledger_version
        ):
            raise RuntimeError("Ledger changed: invalidate snapshot.")
        check_control()

    def query(self, value: np.ndarray, *, top_k: int = 5, before_return=None) -> dict:
        self._check_version()
        query = np.asarray(value, dtype=np.float32).reshape(-1)
        if query.size != self.dimension or not np.isfinite(query).all() or not 1 <= top_k <= 30:
            raise ValueError("Invalid query dimensions or limit.")
        qnorm = float(np.linalg.norm(query))
        if not np.isfinite(qnorm):
            raise ValueError("Invalid query norm.")
        if not self.ids:
            return {"ids": [], "documents": [], "distances": [], "verified_managed": 0}
        if qnorm:
            raw = self.matrix @ query
            approx = np.divide(
                raw,
                self.norms * qnorm,
                out=np.zeros(len(raw), dtype=np.float32),
                where=self.norms > 0,
            )
            approx = np.clip(approx, -1.0, 1.0)
        else:
            approx = np.zeros(len(self.ids), dtype=np.float32)

        order = np.argsort(-approx, kind="stable")
        check_control()
        # Tight score range is rescored using the same scalar arithmetic as
        # LocalVectorCollection, and results are sorted by (score, rowid).
        # We must allow backfilling whenever a revoked chunk ranks top.
        gathered: list[tuple[float, int, str, str, bool]] = []
        source_ledger = SourceLedger(self.data_dir)
        checked = 0
        for ix in order:
            check_control()
            i = int(ix)
            if len(gathered) >= top_k:
                threshold = min(x[0] for x in gathered)
                if float(approx[i]) < threshold - NEAR_TIE_MARGIN:
                    break
            item_id = self.ids[i]
            fresh = self._db.execute(
                "SELECT document,metadata FROM vectors WHERE id=?", (item_id,)
            ).fetchone()
            if not fresh:
                continue
            doc, meta_json = fresh
            try:
                meta = json.loads(meta_json)
            except (TypeError, ValueError):
                continue
            if not eligible_chunk(self.owner, doc, meta):
                continue
            managed = meta.get("provenance_mode") == "managed"
            if managed and not source_ledger.valid_passage(item_id, doc, meta):
                continue
            score = 0.0 if qnorm == 0 else _score_scalar(query, self.matrix[i], qnorm)
            gathered.append((score, -i, item_id, doc, managed))
            gathered.sort(reverse=True)
            gathered = gathered[:top_k]
            checked += 1

        if before_return is not None:
            before_return()
        # Recheck all source proofs immediately before delivery and reject
        # the whole query if either DB/ledger changed during the query.
        self._check_version()
        fresh_result = []
        for entry in gathered:
            check_control()
            score, order_key, item_id, previously_read, managed = entry
            current = self._db.execute(
                "SELECT document,metadata FROM vectors WHERE id=?", (item_id,)
            ).fetchone()
            if not current or current[0] != previously_read:
                continue
            try:
                meta = json.loads(current[1])
            except (ValueError, TypeError):
                continue
            if not eligible_chunk(self.owner, current[0], meta):
                continue
            if managed != (meta.get("provenance_mode") == "managed"):
                continue
            if managed and not source_ledger.valid_passage(item_id, current[0], meta):
                continue
            fresh_result.append(entry)
        self._check_version()
        return {
            "ids": [entry[2] for entry in fresh_result],
            "documents": [entry[3] for entry in fresh_result],
            "distances": [1.0 - entry[0] for entry in fresh_result],
            "verified_managed": sum(entry[4] for entry in fresh_result),
            "checked_candidates": checked,
            "cached_vectors": len(self.ids),
            "policy": "always_validate_current_source_and_permissions",
        }


class MultiTenantCache:
    """Bounded per-owner LRU; all operations synchronized in this *process*.

    Lock across query/eviction avoids use-after-close. It also serializes
    multiple tenants and is not a distributed or scalable locking protocol.
    """

    def __init__(
        self,
        data_dir: Path,
        *,
        budget_bytes: int = MAX_BYTES,
        max_accounts: int = 3,
        max_per_account_bytes: int | None = None,
    ):
        if not 1 <= budget_bytes <= 2 * 1024**3 or not 1 <= max_accounts <= 16:
            raise ValueError("Cache global limits invalid.")
        self.data_dir = Path(data_dir)
        self.budget_bytes = budget_bytes
        self.max_accounts = max_accounts
        self.per_account_limit = max_per_account_bytes or budget_bytes
        self._guard = threading.RLock()
        self._entries: OrderedDict[str, AccountMatrix] = OrderedDict()
        self.evictions = 0
        self.builds = 0

    @property
    def memory_bytes(self) -> int:
        with cancellable_lock(self._guard):
            return sum(item.bytes for item in self._entries.values())

    def _evict(self, owner):
        item = self._entries.pop(owner)
        item.close()
        self.evictions += 1

    def query(
        self, value: np.ndarray, *, top_k: int = 5, dimension: int | None = None, before_return=None
    ) -> dict:
        check_control()
        require_module("knowledge", "read")
        owner = rag_owner_id()
        if owner == "local" or not current_principal().allows("knowledge", "read"):
            raise PermissionError("Account must be authorized for knowledge.")
        vector = np.asarray(value, np.float32).reshape(-1)
        dim = dimension or vector.size
        with cancellable_lock(self._guard):
            entry = self._entries.get(owner)
            if entry is not None:
                try:
                    entry._check_version()
                    if entry.dimension != dim:
                        raise RuntimeError("Embedding model dimension changed.")
                except OperationTimeoutError:
                    raise
                except RuntimeError:
                    self._evict(owner)
                    entry = None
            if entry is None:
                while len(self._entries) >= self.max_accounts:
                    self._evict(next(iter(self._entries)))
                # Do not allocate a second huge matrix while the previous one
                # uses most of the quota: pre-evict based on DB row-count bound.
                path = rag_db_path(self.data_dir, owner)
                with closing(_readonly(path)) as db:
                    count = db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
                estimated = count * (dim * 4 + 4)
                if estimated > self.budget_bytes or estimated > self.per_account_limit:
                    raise MemoryError("Per-account/total RAM budget exceeded.")
                while self._entries and self.memory_bytes + estimated > self.budget_bytes:
                    self._evict(next(iter(self._entries)))
                entry = AccountMatrix(
                    self.data_dir,
                    dimension=dim,
                    max_bytes=min(self.per_account_limit, self.budget_bytes),
                )
                try:
                    check_control()
                except BaseException:
                    entry.close()
                    raise
                if entry.bytes > self.budget_bytes:
                    entry.close()
                    raise MemoryError("Actual memory budget exceeded.")
                self._entries[owner] = entry
                self.builds += 1
            self._entries.move_to_end(owner)
            result = entry.query(vector, top_k=top_k, before_return=before_return)
            check_control()
            return result

    def close(self):
        with self._guard:
            for entry in self._entries.values():
                entry.close()
            self._entries.clear()
