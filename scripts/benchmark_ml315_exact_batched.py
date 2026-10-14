"""ML.3.15 — experimental EXACT NumPy-batched streaming over tenant SQLite.

No modification to production vector_store/RAG; no ANN and no new model.
Never returns managed-file passages: their original-file provenance must be
revalidated in production RAG, which this benchmark does not implement.
Tested against LocalVectorCollection.query on eligible synthetic corpora.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sqlite3
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.rag_isolation import eligible_chunk, rag_owner_id  # noqa: E402
from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml314_vector_index import load_synthetic  # noqa: E402

DIMENSION = 1024
BATCH = 512
RUNS = 9
K = 5
NUMERIC_GUARD = 0.001  # refine near-ties with exact scalar NumPy semantics


def _open_readonly(path: Path):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("An existing nonsymlink synthetic SQLite is required.")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)


def _score_scalar(query: np.ndarray, vector: np.ndarray, query_norm: float) -> float:
    """Same float32 per-row operations, clipping and zero-norm as legacy query."""
    denominator = query_norm * float(np.linalg.norm(vector))
    sim = float(np.dot(query, vector) / denominator) if denominator else 0.0
    return max(-1.0, min(1.0, sim))


def exact_batched_query(
    path: Path,
    query: np.ndarray,
    *,
    n_results: int = K,
    batch_size: int = BATCH,
    require_verified_file: bool = True,
    before_finalize=None,
) -> dict:
    """Score ONLY rows belonging to the current trusted principal.

    Selection: vectorized NumPy scores, refined with the legacy scalar
    arithmetic for any candidates close to current top-k threshold.
    Hamming/ANN buckets are never used. This is an experimental full scan.

    Existing SQLite rows are re-fetched at the end and rechecked to avoid
    exposing deleted/revoked/corrupted results after a concurrent mutation.
    Managed documents are conservatively denied, never silently attested.
    """
    owner = rag_owner_id()
    if owner == "local":
        raise PermissionError("Experimento ML315 não abre o índice legado local.")
    vector = np.asarray(query, dtype=np.float32).reshape(-1)
    if (
        vector.size == 0
        or vector.size > 2048
        or not np.isfinite(vector).all()
        or not 1 <= n_results <= 100
        or not 1 <= batch_size <= 2048
    ):
        raise ValueError("Invalid query, dimension or bounded retrieval budget.")
    query_norm = float(np.linalg.norm(vector))
    if not np.isfinite(query_norm):
        raise ValueError("Query norm is nonfinite")

    # Tuple ordering: (exact similarity, -row position, item id).
    # sqlite rowid order matches the baseline's natural SQLite scan
    # and explicitly preserves earlier rows on equal cosine distances.
    heap: list[tuple[float, int, str]] = []
    vectors_eligible = 0
    rejected = 0
    row_pos = 0
    with closing(_open_readonly(path)) as db:
        cursor = db.execute(
            "SELECT id,document,metadata,embedding,dimensions FROM vectors ORDER BY rowid"
        )
        while batch := cursor.fetchmany(batch_size):
            clean = []
            for item_id, document, encoded, raw, dims in batch:
                position = row_pos
                row_pos += 1
                if dims != vector.size or len(raw) != dims * 4:
                    rejected += 1
                    continue
                try:
                    meta = json.loads(encoded)
                except (TypeError, ValueError):
                    rejected += 1
                    continue
                if (
                    not eligible_chunk(owner, document, meta)
                    or meta.get("provenance_mode") == "managed"
                ):
                    rejected += 1
                    continue
                vec = np.frombuffer(raw, dtype="<f4", count=dims)
                if not np.isfinite(vec).all():
                    rejected += 1
                    continue
                clean.append((position, item_id, vec))
            if not clean:
                continue
            vectors_eligible += len(clean)
            if query_norm:
                matrix = np.stack([vec for _, _, vec in clean])
                norms = np.linalg.norm(matrix, axis=1)
                # einsum vectorizes all rows without depending on BLAS
                # cross-row reduction order for the approximate prefilter.
                dot = np.einsum("ij,j->i", matrix, vector, optimize=False)
                sims = np.divide(
                    dot,
                    norms * query_norm,
                    out=np.zeros(len(clean), np.float32),
                    where=(norms > 0),
                )
                sims = np.clip(sims, -1.0, 1.0)
            else:
                sims = np.zeros(len(clean), dtype=np.float32)
            for (position, item_id, vec), approx in zip(clean, sims, strict=True):
                if len(heap) >= n_results and float(approx) < heap[0][0] - NUMERIC_GUARD:
                    continue
                # Recompute contender scores precisely as the legacy store.
                sim = 0.0 if query_norm == 0 else _score_scalar(vector, vec, query_norm)
                entry = (sim, -position, item_id)
                if len(heap) < n_results:
                    heapq.heappush(heap, entry)
                elif entry > heap[0]:
                    heapq.heapreplace(heap, entry)

    if before_finalize is not None:
        before_finalize()  # explicit synthetic TOCTOU hook, not in prod
    ranked = sorted(heap, key=lambda e: (-e[0], -e[1]))
    ids = [entry[2] for entry in ranked]
    # Fresh read through the real store's parametrized ID lookup.
    # Do not initialize/alter the original database to fetch the passages.
    fresh: dict[str, tuple[str, dict]] = {}
    with closing(_open_readonly(path)) as db:
        for start in range(0, len(ids), 800):
            group = ids[start : start + 800]
            placeholders = ",".join("?" for _ in group)
            for item_id, document, metadata in db.execute(
                f"SELECT id,document,metadata FROM vectors WHERE id IN ({placeholders})", group
            ):
                try:
                    info = json.loads(metadata)
                except (ValueError, TypeError):
                    continue
                if eligible_chunk(owner, document, info) and (
                    info.get("provenance_mode") != "managed"
                ):
                    fresh[item_id] = (document, info)
    # Fail-closed when a row changed since scoring: return fewer results,
    # never search through other owners' data to fill holes.
    passed = [(entry, fresh[entry[2]]) for entry in ranked if entry[2] in fresh]
    return {
        "ids": [entry[2] for entry, _ in passed],
        "distances": [1.0 - entry[0] for entry, _ in passed],
        "documents": [doc for _, (doc, _) in passed],
        "metadatas": [meta for _, (_, meta) in passed],
        "eligible": vectors_eligible,
        "rejected": rejected,
        "scanned": row_pos,
        "provenance_managed_verified": False,
        "full_scan": True,
        "automatic_model_activation": False,
    }


class WarmExactSnapshot:
    """Shadow in-memory exact NumPy scorer, one authenticated owner and SQLite version.

    This intentionally is NOT a production cache. Memory scales linearly
    (100k x 1024 x 4 bytes ~= 391 MiB), plus indexing structures.
    A change by another SQLite connection requires a complete rebuild:
    stale ranking is never served. Revocation/managed passages are denied.
    """

    def __init__(self, path: Path, *, dimension: int, max_vectors: int = 100_000):
        self.owner = rag_owner_id()
        if self.owner == "local":
            raise PermissionError("Cache experimental não acessa banco legado local.")
        if not 1 <= dimension <= 2048 or not 1 <= max_vectors <= 100_000:
            raise ValueError("Unbounded vector dimensions or cache count.")
        self.path = Path(path)
        self._db = _open_readonly(self.path)
        self.dimension = dimension
        self.closed = False
        try:
            row_count = self._db.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]
            if row_count > max_vectors:
                raise ValueError("Warm cache exceeds bounded 100k rows.")
            self.matrix = np.empty((row_count, dimension), dtype=np.float32)
            self.ids: list[str] = []
            cursor = self._db.execute(
                "SELECT id,document,metadata,embedding,dimensions FROM vectors ORDER BY rowid"
            )
            while rows := cursor.fetchmany(BATCH):
                for item_id, document, encoded, raw, dims in rows:
                    if dims != dimension or len(raw) != 4 * dims:
                        continue
                    try:
                        meta = json.loads(encoded)
                    except (ValueError, TypeError):
                        continue
                    if (
                        not eligible_chunk(self.owner, document, meta)
                        or meta.get("provenance_mode") == "managed"
                    ):
                        continue
                    vec = np.frombuffer(raw, dtype="<f4", count=dims)
                    if not np.isfinite(vec).all():
                        continue
                    pos = len(self.ids)
                    self.ids.append(item_id)
                    self.matrix[pos, :] = vec
            self.matrix = self.matrix[: len(self.ids)]
            self.norms = np.linalg.norm(self.matrix, axis=1)
            self.data_version = self._db.execute("PRAGMA data_version").fetchone()[0]
        except BaseException:
            self._db.close()
            self.closed = True
            raise

    @property
    def vector_bytes(self) -> int:
        return int(self.matrix.nbytes + self.norms.nbytes)

    def close(self) -> None:
        if not self.closed:
            self._db.close()
            self.closed = True

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        self.close()

    def _guard(self):
        if self.closed:
            raise RuntimeError("Warm snapshot closed.")
        if rag_owner_id() != self.owner:
            raise PermissionError("Warm snapshot belongs to a different tenant.")
        if self._db.execute("PRAGMA data_version").fetchone()[0] != self.data_version:
            raise RuntimeError("SQLite changed: rebuild warm snapshot before use.")

    def query(self, query: np.ndarray, *, n_results: int = K) -> dict:
        self._guard()
        vector = np.asarray(query, dtype=np.float32).reshape(-1)
        if (
            vector.size != self.dimension
            or not np.isfinite(vector).all()
            or not 1 <= n_results <= 100
        ):
            raise ValueError("Invalid warm query dimensions or budget.")
        qnorm = float(np.linalg.norm(vector))
        if not np.isfinite(qnorm):
            raise ValueError("Nonfinite query norm.")
        if not self.ids:
            return {
                "ids": [],
                "distances": [],
                "documents": [],
                "cached_rows": 0,
                "provenance_managed_verified": False,
            }
        if qnorm == 0:
            candidate_indices = np.arange(min(n_results, len(self.ids)), dtype=int)
        else:
            # BLAS matrix multiply is exact in search coverage, not necessarily
            # bit-identical arithmetic; all near-ties get scalar rescoring.
            dot = self.matrix @ vector
            approximate = np.divide(
                dot,
                self.norms * qnorm,
                out=np.zeros(len(self.ids), dtype=np.float32),
                where=self.norms > 0,
            )
            approximate = np.clip(approximate, -1.0, 1.0)
            top = min(n_results, len(self.ids))
            threshold = float(np.partition(approximate, -top)[-top])
            candidate_indices = np.flatnonzero(approximate >= threshold - NUMERIC_GUARD)
        ranked = []
        for idx in candidate_indices:
            exact_sim = 0.0 if qnorm == 0 else _score_scalar(vector, self.matrix[int(idx)], qnorm)
            ranked.append((exact_sim, -int(idx), self.ids[int(idx)]))
        ranked.sort(reverse=True)
        best = ranked[:n_results]
        # Recheck current DB version and the actual source rows before return.
        self._guard()
        ids = [r[2] for r in best]
        fresh = {}
        for start in range(0, len(ids), 800):
            group = ids[start : start + 800]
            placeholders = ",".join("?" * len(group))
            for item_id, doc, encoded in self._db.execute(
                f"SELECT id,document,metadata FROM vectors WHERE id IN ({placeholders})",
                group,
            ):
                try:
                    meta = json.loads(encoded)
                except (ValueError, TypeError):
                    continue
                if (
                    eligible_chunk(self.owner, doc, meta)
                    and meta.get("provenance_mode") != "managed"
                ):
                    fresh[item_id] = doc
        self._guard()
        passing = [r for r in best if r[2] in fresh]
        return {
            "ids": [r[2] for r in passing],
            "distances": [1.0 - r[0] for r in passing],
            "documents": [fresh[r[2]] for r in passing],
            "cached_rows": len(self.ids),
            "provenance_managed_verified": False,
        }


def nearest_rank(values: list[float], fraction: float) -> float:
    if not values:
        raise ValueError("Missing samples")
    ordered = sorted(values)
    return ordered[max(0, math.ceil(fraction * len(ordered)) - 1)]


def benchmark(
    scratch: Path,
    *,
    sizes: tuple[int, ...] = (10_000, 100_000),
    dimension: int = DIMENSION,
    runs: int = RUNS,
) -> list[dict]:
    if runs < 5 or runs > 30:
        raise ValueError("Invalid number of measurements")
    scratch.mkdir(parents=True, exist_ok=True)
    report = []
    with acting_as("tenant_A"), block_network():
        for n in sizes:
            if n < 10 or n > 100_000:
                raise ValueError("Exceeds 100k synthetic vectors")
            db_path = scratch / f"exact-{n}.sqlite3"
            fixture = load_synthetic(db_path, count=n, dimension=dimension)
            queries = [q for _, q in sorted(fixture["probes"], key=lambda p: p[0])]
            # Rotating deterministic queries make the comparison less
            # sensitive to repeatedly accessing the same top-k candidates.
            baseline_ms = []
            batched_ms = []
            truths: list[tuple[np.ndarray, list[str]]] = []
            matching = 0
            compared = 0
            mismatched = []
            for index in range(runs):
                if index < len(queries):
                    query = queries[index]
                else:
                    q = (
                        np.random.default_rng(31500 + index)
                        .standard_normal(dimension)
                        .astype(np.float32)
                    )
                    query = q / np.linalg.norm(q)
                order = index % 2

                def baseline(store=fixture["store"], q=query):
                    t = time.perf_counter()
                    data = store.query(query_embeddings=[q.tolist()], n_results=K)
                    return data, (time.perf_counter() - t) * 1000

                def batched(db=db_path, q=query):
                    t = time.perf_counter()
                    data = exact_batched_query(db, q)
                    return data, (time.perf_counter() - t) * 1000

                if order == 0:
                    old, old_ms = baseline()
                    new, new_ms = batched()
                else:
                    new, new_ms = batched()
                    old, old_ms = baseline()
                baseline_ms.append(old_ms)
                batched_ms.append(new_ms)
                truth = old["ids"][0]
                truths.append((query.copy(), list(truth)))
                matching += len(set(truth) & set(new["ids"]))
                compared += len(truth)
                if truth != new["ids"]:
                    mismatched.append(index)
            warm_times = []
            warm_matches = 0
            build_start = time.perf_counter()
            with WarmExactSnapshot(db_path, dimension=dimension) as warm:
                build_ms = (time.perf_counter() - build_start) * 1000
                cached_vectors = len(warm.ids)
                warm_bytes = warm.vector_bytes
                for query, ground in truths:
                    t0 = time.perf_counter()
                    actual = warm.query(query)
                    warm_times.append((time.perf_counter() - t0) * 1000)
                    warm_matches += int(actual["ids"] == ground)
            report.append(
                {
                    "chunks": n,
                    "dimension": dimension,
                    "sample_queries": runs,
                    "legacy_p50_ms": round(nearest_rank(baseline_ms, 0.5), 2),
                    "legacy_p95_nearest_rank_ms": round(nearest_rank(baseline_ms, 0.95), 2),
                    "numpy_batched_p50_ms": round(nearest_rank(batched_ms, 0.5), 2),
                    "numpy_batched_p95_nearest_rank_ms": round(nearest_rank(batched_ms, 0.95), 2),
                    "observed_recall_at_5": round(matching / compared, 6) if compared else 0,
                    "identical_topk_order_queries": runs - len(mismatched),
                    "mismatched_query_numbers": mismatched,
                    "all_orderings_equal": len(mismatched) == 0,
                    "warm_cache_build_ms": round(build_ms, 2),
                    "warm_cache_vector_bytes": warm_bytes,
                    "warm_cache_indexed_chunks": cached_vectors,
                    "warm_cache_p50_ms": round(nearest_rank(warm_times, 0.5), 2),
                    "warm_cache_p95_nearest_rank_ms": round(nearest_rank(warm_times, 0.95), 2),
                    "warm_cache_order_matches": warm_matches,
                    "warm_cache_all_rank_equal": warm_matches == runs,
                    "warm_cache_requires_rebuild_after_db_change": True,
                    "sqlite_bytes": db_path.stat().st_size,
                    "embeddings_real_model": False,
                    "managed_provenance_benchmarked": False,
                    "same_sqlite_corpus_and_queries": True,
                    "baseline_unfiltered_but_all_fixture_rows_authorized": True,
                }
            )
            del fixture
    return report


def run(scratch: Path, *, sizes=(10_000, 100_000)) -> dict:
    with sample_memory() as memory:
        t = time.perf_counter()
        findings = benchmark(scratch, sizes=sizes)
        verified = all(
            x["all_orderings_equal"] and x["warm_cache_all_rank_equal"] for x in findings
        )
        return {
            "stage": "ML.3.15",
            "status": "synthetic_exact_ranking_pass" if verified else "ranking_divergence_detected",
            "results": findings,
            "memory": memory,
            "wall_ms": round((time.perf_counter() - t) * 1000, 2),
            "sample_size_is_not_production_sla": True,
            "production_modified": False,
            "real_customer_data_used": False,
            "model_inference_used": False,
            "managed_file_provenance_not_implemented": True,
            "multitenant_rollout_approved": False,
        }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--small", action="store_true", help="1000 vector pilot")
    p.add_argument("--output", default=".tmp/ml315/exact-batched.json")
    args = p.parse_args(argv)
    if not args.run:
        p.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml315", data_root=ROOT / ".tmp")
    target = validate_managed_path(ROOT / args.output, data_root=area)
    if target.suffix != ".json" or target.exists():
        p.error("New JSON file must be under .tmp/ml315")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ml315-", dir=area, ignore_cleanup_errors=True) as d:
        result = run(Path(d), sizes=(1000,) if args.small else (10_000, 100_000))
        atomic_write_json(target, result)
    print(
        {
            "status": result["status"],
            "sizes": [row["chunks"] for row in result["results"]],
            "all_exact_order": [row["all_orderings_equal"] for row in result["results"]],
            "output": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if result["status"] == "synthetic_exact_ranking_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
