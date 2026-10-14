"""ML.3.14: OFFLINE shadow multi-probe LSH over per-account SQLite vectors.

Exploratory only. Never wired to production RAG. Builds a sidecar bucket
index exclusively in synthetic .tmp/ml314 databases. No downloads.
Measures recall@5 against actual LocalVectorCollection.query exact search,
plus query / build latencies and disk overhead. Does NOT replace managed
file provenance verification: shadow refuses those candidates fail-closed.
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sqlite3
import statistics
import sys
import tempfile
import time
from contextlib import closing
from math import ceil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.rag_isolation import eligible_chunk, rag_owner_id  # noqa: E402
from core.vector_store import LocalVectorCollection  # noqa: E402
from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402

DEFAULT_DIM = 1024
BITS = 8
TOP_K = 5
QUERY_COUNT = 7
BATCH = 512


def planes_for(dimension: int, *, seed: int = 14014) -> np.ndarray:
    return np.random.default_rng(seed).standard_normal((dimension, BITS)).astype("float32")


def buckets(vectors: np.ndarray, planes: np.ndarray) -> np.ndarray:
    projected = vectors @ planes
    weights = 1 << np.arange(planes.shape[1], dtype=np.int32)
    return (projected >= 0).astype(np.int32) @ weights


def nearby_buckets(bucket: int, *, radius: int) -> list[int]:
    if radius not in (0, 1, 2):
        raise ValueError("Radius must be 0, 1 or 2")
    choices = [bucket]
    for distance in range(1, radius + 1):
        for bit_positions in itertools.combinations(range(BITS), distance):
            mask = 0
            for bit in bit_positions:
                mask |= 1 << bit
            choices.append(bucket ^ mask)
    return choices


def connection(path: Path, *, read_only: bool = False):
    if read_only:
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError("Expected existing non-symlink SQLite")
        return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=15)
    return sqlite3.connect(path, timeout=15)


def load_synthetic(
    path: Path,
    *,
    count: int,
    dimension: int = DEFAULT_DIM,
    clusters: int = 64,
) -> dict:
    """Synthetic float32 embeddings with clustered topics (not a real corpus)."""
    if count < 10 or count > 100_000 or not 16 <= dimension <= 1024:
        raise ValueError("Outside synthetic fixture limits")
    start = time.perf_counter()
    store = LocalVectorCollection(path)
    seed = np.random.default_rng(314)
    centers = seed.standard_normal((clusters, dimension), dtype=np.float32)
    centers /= np.linalg.norm(centers, axis=1, keepdims=True)
    probes: list[tuple[str, np.ndarray]] = []
    picks = {0, count // 7, count // 3, count // 2, count * 5 // 7, count - 1}
    sample_count = 0
    with closing(connection(path)) as db:
        for offset in range(0, count, BATCH):
            n = min(BATCH, count - offset)
            indices = np.arange(offset, offset + n)
            center_ids = indices % clusters
            noise = seed.standard_normal((n, dimension), dtype=np.float32)
            data = centers[center_ids] + noise * 0.025
            data /= np.linalg.norm(data, axis=1, keepdims=True)
            rows = []
            for j, vector in enumerate(data):
                number = offset + j
                item_id = f"synthetic_{number:06d}"
                title = f"Invented topic {number % clusters} passage {number}"
                # Reuse ML.3.10 integrity gate as a second shadow guard.
                digest = hashlib.sha256(title.encode()).hexdigest()
                metadata = {
                    "owner_id": "tenant_A",
                    "rag_scope_version": 1,
                    "chunk_sha256": digest,
                    "index_source_sha256": digest,
                    "nome_doc": "synthetic",
                    "chunk_index": number,
                }
                rows.append(
                    (
                        item_id,
                        title,
                        json.dumps(metadata, sort_keys=True),
                        vector.astype("<f4", copy=False).tobytes(),
                        dimension,
                    )
                )
                if number in picks:
                    probes.append((item_id, vector.copy()))
            db.executemany(
                "INSERT INTO vectors(id,document,metadata,embedding,dimensions) VALUES(?,?,?,?,?)",
                rows,
            )
            db.commit()
            sample_count += len(rows)
    assert sample_count == count
    return {
        "store": store,
        "probes": probes,
        "ingest_ms": round((time.perf_counter() - start) * 1000, 2),
        "bytes_before_index": path.stat().st_size,
    }


def make_index(
    path: Path,
    *,
    planes: np.ndarray,
    owner: str | None = None,
) -> dict:
    """Experimental bucket sidecar. All writes restricted to temporary corpus."""
    active_owner = rag_owner_id()
    if active_owner == "local" or (owner is not None and owner != active_owner):
        raise PermissionError("ANN experimental exige escopo de conta autenticada.")
    owner = active_owner
    started = time.perf_counter()
    total = 0
    with closing(connection(path)) as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS ml314_shadow_bucket("
            "owner_id TEXT NOT NULL, item_id TEXT PRIMARY KEY, bucket INTEGER NOT NULL)"
        )
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_ml314_owner_bucket "
            "ON ml314_shadow_bucket(owner_id,bucket)"
        )
        # Same temporary DB connection owns both the cursor and the sidecar
        # writes. A separate ro connection in DELETE-journal mode would block
        # commits while the scan cursor held a read lock on Windows.
        cursor = db.execute("SELECT id, document, metadata, embedding, dimensions FROM vectors")
        while batch := cursor.fetchmany(512):
            valid: list[tuple[str, bytes]] = []
            for item_id, document, encoded, embedding, dimensions in batch:
                metadata = json.loads(encoded)
                if (
                    dimensions == planes.shape[0]
                    and eligible_chunk(owner, document, metadata)
                    and metadata.get("provenance_mode") != "managed"
                ):
                    valid.append((item_id, embedding))
            if not valid:
                continue
            matrix = np.stack([np.frombuffer(raw, dtype="<f4") for _id, raw in valid])
            assignment = buckets(matrix, planes)
            db.executemany(
                "INSERT OR REPLACE INTO ml314_shadow_bucket(owner_id,item_id,bucket) VALUES(?,?,?)",
                [
                    (owner, item_id, int(b))
                    for (item_id, _), b in zip(valid, assignment, strict=True)
                ],
            )
            db.commit()
            total += len(valid)
    return {
        "indexed": total,
        "build_ms": round((time.perf_counter() - started) * 1000, 2),
        "bytes_after_index": path.stat().st_size,
    }


def shadow_query(
    path: Path,
    query: np.ndarray,
    planes: np.ndarray,
    *,
    radius: int = 1,
    limit: int = TOP_K,
) -> dict:
    """Rank candidates drawn ONLY from current principal's indexed buckets.

    Production RAG remains untouched; managed docs are conservatively denied
    here because only the production provenance gate can verify them.
    """
    owner = rag_owner_id()
    if owner == "local":
        raise PermissionError("ANN experimental bloqueado no índice legado local.")
    shape = (planes.shape[0],)
    if query.shape != shape or not np.isfinite(query).all():
        raise ValueError("Invalid query embedding")
    wanted = nearby_buckets(int(buckets(query[None], planes)[0]), radius=radius)
    marks = ",".join("?" * len(wanted))
    with closing(connection(path, read_only=True)) as db:
        matches = db.execute(
            "SELECT v.id,v.document,v.metadata,v.embedding,v.dimensions "
            "FROM ml314_shadow_bucket s JOIN vectors v ON v.id=s.item_id "
            f"WHERE s.owner_id=? AND s.bucket IN ({marks})",
            [owner, *wanted],
        ).fetchall()
    safe: list[tuple[str, bytes]] = []
    for item_id, document, encoded, vector, dimensions in matches:
        try:
            meta = json.loads(encoded)
        except (ValueError, TypeError):
            continue
        if (
            dimensions == query.size
            and eligible_chunk(owner, document, meta)
            and meta.get("provenance_mode") != "managed"
        ):
            safe.append((item_id, vector))
    if not safe:
        return {"ids": [], "eligible": 0, "buckets": len(wanted)}
    matrix = np.stack([np.frombuffer(raw, dtype="<f4") for _, raw in safe])
    lengths = np.linalg.norm(matrix, axis=1)
    qnorm = np.linalg.norm(query)
    similarities = matrix @ query / np.maximum(lengths * qnorm, 1e-20)
    best = np.argsort(-similarities, kind="stable")[:limit]
    return {
        "ids": [safe[int(k)][0] for k in best],
        "eligible": len(safe),
        "buckets": len(wanted),
    }


def percentile(values: list[float], p: float) -> float:
    data = sorted(values)
    return data[max(0, ceil(len(data) * p / 100) - 1)]


def benchmark(
    scratch: Path,
    *,
    sizes: tuple[int, ...] = (10_000, 100_000),
    dimension: int = DEFAULT_DIM,
    query_count: int = QUERY_COUNT,
) -> list[dict]:
    scratch.mkdir(parents=True, exist_ok=True)
    planes = planes_for(dimension)
    measurements: list[dict] = []
    with acting_as("tenant_A"), block_network():
        for size in sizes:
            db = scratch / f"shadow-{size}.sqlite3"
            fixture = load_synthetic(db, count=size, dimension=dimension)
            store = fixture["store"]
            index = make_index(db, planes=planes)
            probes = sorted(fixture["probes"], key=lambda x: x[0])
            # A random out-of-distribution query demonstrates LSH's weakness.
            out_of_distribution = np.random.default_rng(999).standard_normal(
                dimension, dtype=np.float32
            )
            out_of_distribution /= np.linalg.norm(out_of_distribution)
            queries = [(f"document-{i}", q) for i, (_, q) in enumerate(probes[: query_count - 1])]
            queries.append(("unstructured", out_of_distribution))
            stats: dict[str, dict] = {}
            exact_results = {}
            for radius in (0, 1, 2):
                exact_times = []
                ann_times = []
                recalls = []
                counts = []
                first_hits = []
                for category, query in queries:
                    if radius == 0:
                        t = time.perf_counter()
                        truth = store.query(query_embeddings=[query.tolist()], n_results=TOP_K)[
                            "ids"
                        ][0]
                        exact_times.append((time.perf_counter() - t) * 1000)
                    else:
                        # Reuse ground truth (computed once per query).
                        truth = exact_results[category]
                    t = time.perf_counter()
                    result = shadow_query(db, query, planes, radius=radius)
                    ann_times.append((time.perf_counter() - t) * 1000)
                    recalls.append(len(set(result["ids"]) & set(truth)) / TOP_K)
                    first_hits.append(bool(truth and truth[0] in result["ids"]))
                    counts.append(result["eligible"])
                    if radius == 0:
                        exact_results[category] = truth
                stats[str(radius)] = {
                    "query_p50_ms": round(percentile(ann_times, 50), 2),
                    "query_p95_nearest_rank_ms": round(percentile(ann_times, 95), 2),
                    "recall_at_5": round(statistics.mean(recalls), 4),
                    "top1_hit_rate": round(statistics.mean(first_hits), 4),
                    "candidates_avg": round(statistics.mean(counts), 1),
                    "query_count": len(queries),
                    "recall_per_query": [round(v, 4) for v in recalls],
                }
                if radius == 0:
                    exact_baseline = {
                        "query_p50_ms": round(percentile(exact_times, 50), 2),
                        "query_p95_nearest_rank_ms": round(percentile(exact_times, 95), 2),
                        "query_count": len(queries),
                    }
            measurements.append(
                {
                    "chunks": size,
                    "dimension": dimension,
                    "bits": BITS,
                    "ingest_ms": fixture["ingest_ms"],
                    "shadow_index": index,
                    "exact_baseline": exact_baseline,
                    "lsh_radius": stats,
                    "managed_source_provenance_excluded": True,
                    "synthetic_corpus": "64-topic normalized random vector clusters + 1 unstructured query",
                    "no_model_inference": True,
                }
            )
            del store
    return measurements


def run(scratch: Path, *, sizes: tuple[int, ...] = (10_000, 100_000)) -> dict:
    with sample_memory() as memory:
        started = time.perf_counter()
        results = benchmark(scratch / "indexes", sizes=sizes)
        return {
            "stage": "ML.3.14",
            "status": "shadow_ann_benchmarked_not_production_enabled",
            "index": results,
            "memory": memory,
            "wall_ms": round((time.perf_counter() - started) * 1000, 2),
            "source": "synthetic temporary SQLite only",
            "production_changed": False,
            "no_downloads": True,
            "requires_provenance_integration": True,
            "multiuser_rollout_approved": False,
        }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--small", action="store_true", help="1k pilot only")
    p.add_argument("--output", default=".tmp/ml314/vector-index.json")
    args = p.parse_args(argv)
    if not args.run:
        p.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml314", data_root=ROOT / ".tmp")
    out = validate_managed_path(ROOT / args.output, data_root=area)
    if out.suffix != ".json" or out.exists():
        p.error("New output JSON under .tmp/ml314 required")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="shadow-", dir=area, ignore_cleanup_errors=True) as d:
        result = run(Path(d), sizes=(1000,) if args.small else (10_000, 100_000))
        atomic_write_json(out, result)
    print(
        {
            "status": result["status"],
            "chunks": [entry["chunks"] for entry in result["index"]],
            "output": str(out.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
