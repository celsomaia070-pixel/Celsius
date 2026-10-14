"""ML.3.13 — read-only orphan inventory, revision races, backup and large SQLite retrieval.

Run explicitly with --run. Only fictional sources in ignored .tmp/ml313.
No migration, deletion, real model inference, live user files or network.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import StubEncoder, acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402

DIMENSION = 1024
VOLUMES = (10_000, 100_000)
QUERY_RUNS = 7


def read_only(path: Path):
    """Only caller-prepared existing SQLite; mode=ro without schema creation."""
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Read-only audit needs existing non-symlink SQLite")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def audit_read_only(
    vector_db: Path,
    ledger_db: Path,
    owner: str,
    files_root: Path,
) -> dict[str, int | bool]:
    """Reconcile vector metadata against an independent source ledger.

    No UPDATE/DELETE, schema init, VACUUM, file repair, automatic assignment
    or raw passages in report. Only aggregate counts. Physical-file hashing
    is cached per (filename, digest) to avoid repeated I/O.
    """
    from core.rag_source_provenance import sha256, trusted_file_bytes

    source_rows = {}
    passage_rows = {}
    with closing(read_only(ledger_db)) as ledger:
        for rec, filename, digest, revision, revoked in ledger.execute(
            "SELECT record_id, stored_filename, file_sha256, revision, revoked "
            "FROM managed_sources WHERE owner_id=?",
            (owner,),
        ):
            source_rows[rec] = (filename, digest, revision, revoked)
        for rec, chunk, digest, page, page_digest in ledger.execute(
            "SELECT record_id, chunk_id, chunk_sha256, source_page, page_text_sha256 "
            "FROM managed_passages WHERE owner_id=?",
            (owner,),
        ):
            passage_rows[(rec, chunk)] = (digest, page, page_digest)

    counts = dict.fromkeys(
        (
            "total_vectors",
            "unverified_legacy",
            "foreign_owner",
            "invalid_metadata",
            "missing_source",
            "revoked",
            "wrong_revision",
            "file_changed",
            "missing_passage_receipt",
            "different_chunk_bytes",
            "valid_managed",
            "orphan_passage_receipts",
        ),
        0,
    )
    seen = set()
    file_cache = {}
    with closing(read_only(vector_db)) as vectors:
        cursor = vectors.execute("SELECT id, document, metadata FROM vectors")
        while batch := cursor.fetchmany(1000):
            for chunk_id, text, encoded in batch:
                counts["total_vectors"] += 1
                try:
                    meta = json.loads(encoded)
                    if not isinstance(meta, dict):
                        raise ValueError("Metadata must be object")
                except (TypeError, ValueError):
                    counts["invalid_metadata"] += 1
                    continue
                if meta.get("owner_id") != owner:
                    counts["foreign_owner"] += 1
                    continue
                if meta.get("provenance_mode") != "managed":
                    counts["unverified_legacy"] += 1
                    continue
                record_id = meta.get("source_record_id")
                if isinstance(record_id, str):
                    seen.add((record_id, chunk_id))
                row = source_rows.get(record_id)
                if row is None:
                    counts["missing_source"] += 1
                    continue
                filename, fingerprint, revision, revoked = row
                if revoked:
                    counts["revoked"] += 1
                    continue
                if (
                    meta.get("source_revision") != revision
                    or meta.get("source_file_sha256") != fingerprint
                    or meta.get("stored_filename") != filename
                ):
                    counts["wrong_revision"] += 1
                    continue
                key = (filename, fingerprint)
                if key not in file_cache:
                    try:
                        file_cache[key] = (
                            sha256(trusted_file_bytes(files_root, filename)) == fingerprint
                        )
                    except (ValueError, OSError):
                        file_cache[key] = False
                if not file_cache[key]:
                    counts["file_changed"] += 1
                    continue
                passage_key = (record_id, chunk_id)
                passage = passage_rows.get(passage_key)
                if passage is None:
                    counts["missing_passage_receipt"] += 1
                    continue
                if (
                    passage[0] != sha256(text.encode("utf-8"))
                    or passage[0] != meta.get("chunk_sha256")
                    or passage[1] != meta.get("source_page")
                    or passage[2] != meta.get("page_text_sha256")
                ):
                    counts["different_chunk_bytes"] += 1
                    continue
                counts["valid_managed"] += 1
    counts["orphan_passage_receipts"] = len(set(passage_rows) - seen)
    counts["read_only"] = True
    counts["automatic_repair"] = False
    return counts


def fixture_source(config, *, owner="account_a", record_id="record-a"):
    from ai.rag import RAGService
    from core.rag_source_provenance import SourceLedger

    with (
        acting_as(owner),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as client,
    ):
        client.return_value.enabled = False
        ledger = SourceLedger(config.data_dir)
        ledger.root.mkdir(parents=True, exist_ok=True)
        filename = f"fictional-{record_id}.txt"
        (ledger.root / filename).write_text("INVENTED_AUDIT_REVISION_ONE_TEXT", encoding="utf-8")
        receipt = ledger.enroll(record_id, filename, filename)
        service = RAGService(settings=config)
        try:
            indexed = service.index_document(
                "INVENTED_AUDIT_REVISION_ONE_TEXT",
                filename,
                _source_receipt=receipt,
            )
            if not indexed:
                raise RuntimeError("Synthetic fixture indexing failed")
            indexed_rows = service.collection.get(where={"nome_doc": filename})
            return ledger, receipt, indexed_rows, service.collection.path
        finally:
            service.close()


def backup_sqlite(source: Path, dest: Path) -> None:
    """Consistent SQLite snapshot of an invented database, not a live user DB."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(source)) as reader, closing(sqlite3.connect(dest)) as writer:
        reader.backup(writer)


def restore_probe(scratch: Path) -> dict:
    from ai.rag import RAGService
    from core.rag_source_provenance import SourceLedger, sha256
    from core.vector_store import LocalVectorCollection

    config = settings_for(scratch)
    ledger, receipt, rows, vector_path = fixture_source(config)
    # Recreate the crash window: a vector was committed but its independent
    # receipt did not commit. The audit must flag it, and the RAG must deny it.
    orphan_text = "INVENTED_ORPHAN_VECTOR_WITHOUT_LEDGER"
    orphan_meta = {
        **rows["metadatas"][0],
        "chunk_sha256": sha256(orphan_text.encode("utf-8")),
    }
    LocalVectorCollection(vector_path).add(
        ids=["orphan-vector"],
        documents=[orphan_text],
        metadatas=[orphan_meta],
        embeddings=[[1.0, 0.0, 0.0, 0.0]],
    )
    orphan_inventory = audit_read_only(vector_path, ledger.path, receipt.owner_id, ledger.root)
    # Snapshot both SQLite files and the exact original bytes while idle.
    snapshot = scratch / "archive"
    snapshot.mkdir(parents=True, exist_ok=True)
    source_snapshot = snapshot / "ledger.sqlite3"
    vector_snapshot = snapshot / "vectors.sqlite3"
    backup_sqlite(ledger.path, source_snapshot)
    backup_sqlite(vector_path, vector_snapshot)
    original = ledger.root / receipt.stored_filename
    original_snapshot = snapshot / receipt.stored_filename
    shutil.copyfile(original, original_snapshot)
    with (
        acting_as("account_a"),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as client,
    ):
        client.return_value.enabled = False
        orphan_reader = RAGService(settings=config)
        try:
            orphan_hidden = not any(
                orphan_text in result for result in orphan_reader.search_context(orphan_text)
            )
        finally:
            orphan_reader.close()
        # Restore matching ledger/vector/files to an isolated NEW data dir.
        restored = settings_for(scratch / "restored_consistent")
        restored_ledger = SourceLedger(restored.data_dir)
        restored_ledger.root.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(original_snapshot, restored_ledger.root / receipt.stored_filename)
        shutil.copyfile(source_snapshot, restored_ledger.path)
        restored_rag = RAGService(settings=restored)
        try:
            target_vectors = restored_rag.collection.path
        finally:
            restored_rag.close()
        shutil.copyfile(vector_snapshot, target_vectors)
        healthy = RAGService(settings=restored)
        try:
            matched = bool(healthy.search_context("INVENTED_AUDIT_REVISION_ONE_TEXT"))
        finally:
            healthy.close()

        # Restore vectors after durable revocation: tombstone is still authoritative.
        ledger.revoke(receipt.record_id)
        shutil.copyfile(vector_snapshot, vector_path)
        revoked_rag = RAGService(settings=config)
        try:
            revoked_hidden = revoked_rag.search_context("INVENTED_AUDIT_REVISION_ONE_TEXT") == []
        finally:
            revoked_rag.close()
        revoked_inventory = audit_read_only(vector_path, ledger.path, "account_a", ledger.root)

        # Restoring only an outdated ledger next to an updated file/vectors
        # must never certify the new version.
        changed = settings_for(scratch / "restored_mismatch")
        changed_ledger = SourceLedger(changed.data_dir)
        changed_ledger.root.mkdir(parents=True, exist_ok=True)
        mismatch_text = "INVENTED_AUDIT_REVISION_TWO_TEXT"
        (changed_ledger.root / receipt.stored_filename).write_text(mismatch_text, encoding="utf-8")
        shutil.copyfile(source_snapshot, changed_ledger.path)
        changed_rag = RAGService(settings=changed)
        try:
            destination = changed_rag.collection.path
        finally:
            changed_rag.close()
        shutil.copyfile(vector_snapshot, destination)
        mismatch_rag = RAGService(settings=changed)
        try:
            mismatch_hidden = mismatch_rag.search_context("INVENTED_AUDIT_REVISION_ONE_TEXT") == []
        finally:
            mismatch_rag.close()
        mismatch_inventory = audit_read_only(
            destination, changed_ledger.path, "account_a", changed_ledger.root
        )
    return {
        "consistent_backup_recovers_authentic_passage": matched,
        "old_vectors_after_tombstone_hidden": revoked_hidden,
        "revoked_vectors_detected_read_only": revoked_inventory["revoked"] >= 1,
        "out_of_sync_file_and_ledger_hidden": mismatch_hidden,
        "changed_file_detected_read_only": mismatch_inventory["file_changed"] >= 1,
        "missing_receipt_vector_detected_read_only": (
            orphan_inventory["missing_passage_receipt"] >= 1
        ),
        "orphan_vector_denied_by_real_rag": orphan_hidden,
        "read_only_inventory": {
            "before_backup": orphan_inventory,
            "after_revocation": revoked_inventory,
            "after_inconsistent_restore": mismatch_inventory,
        },
        "pass": all((matched, revoked_hidden, mismatch_hidden, orphan_hidden))
        and orphan_inventory["missing_passage_receipt"] >= 1
        and revoked_inventory["revoked"] >= 1
        and mismatch_inventory["file_changed"] >= 1,
    }


def revision_probe(scratch: Path) -> dict:
    """Two concurrent revision operations; stale passage registration must fail."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    from core.rag_source_provenance import SourceLedger

    config = settings_for(scratch)
    ledger, first, rows, _vectors = fixture_source(config)
    original = ledger.root / first.stored_filename
    inside_old_check = Event()
    release_old = Event()

    def stale_worker():
        with acting_as(first.owner_id):
            own_ledger = SourceLedger(config.data_dir)
            saved_validate = own_ledger.validate_source

            def intercept(receipt):
                valid = saved_validate(receipt)
                if receipt.revision == 1 and valid:
                    inside_old_check.set()
                    if not release_old.wait(timeout=15):
                        raise TimeoutError("Revision barrier timed out")
                return valid

            with patch.object(own_ledger, "validate_source", side_effect=intercept):
                try:
                    own_ledger.register_passages(
                        first, [("raced_chunk", "STALE_SYNTHETIC", None, None)]
                    )
                    return False
                except PermissionError:
                    return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(stale_worker)
        if not inside_old_check.wait(timeout=15):
            release_old.set()
            raise TimeoutError("Stale worker did not reach barrier")
        with acting_as(first.owner_id):
            original.write_text("INVENTED_AUDIT_REVISION_TWO_TEXT", encoding="utf-8")
            current = SourceLedger(config.data_dir).enroll(
                first.record_id, "same-owner", first.stored_filename
            )
        release_old.set()
        stale_blocked = future.result(timeout=15)
    with acting_as(first.owner_id):
        verify = SourceLedger(config.data_dir)
        return {
            "latest_revision": current.revision,
            "stale_revision_blocked_after_validation_race": stale_blocked,
            "old_receipt_denied": not verify.validate_source(first),
            "new_receipt_valid": verify.validate_source(current),
            "pass": (
                stale_blocked
                and current.revision == first.revision + 1
                and not verify.validate_source(first)
                and verify.validate_source(current)
            ),
        }


def percentile_nearest(samples: list[float], percentile: float) -> float:
    """Simple nearest rank; explicitly not a production SLA estimate."""
    from math import ceil

    ordered = sorted(samples)
    if not ordered:
        raise ValueError("No latency samples")
    return ordered[max(0, ceil(percentile / 100 * len(ordered)) - 1)]


def scale_probe(
    scratch: Path,
    *,
    volumes: tuple[int, ...] = VOLUMES,
    dimension: int = DIMENSION,
    query_runs: int = QUERY_RUNS,
) -> list[dict]:
    """Real SQLite scan with deterministic 1,024-d float32 vectors in batches."""
    import gc

    from core.vector_store import LocalVectorCollection

    if not 1 <= query_runs <= 50 or not 1 <= dimension <= 2048:
        raise ValueError("Scale budget exceeded")
    scratch.mkdir(parents=True, exist_ok=True)
    measurements = []
    for count in volumes:
        if not 1 <= count <= 100_000:
            raise ValueError("Maximum 100k synthetic chunks")
        with tempfile.TemporaryDirectory(
            prefix="bulk-", dir=scratch, ignore_cleanup_errors=True
        ) as place:
            store = LocalVectorCollection(Path(place) / "vectors.sqlite3")
            random = np.random.default_rng(1313)
            start = time.perf_counter()
            for offset in range(0, count, 512):
                batch = min(512, count - offset)
                data = random.standard_normal((batch, dimension), dtype=np.float32)
                store.add(
                    ids=[f"synthetic-{i}" for i in range(offset, offset + batch)],
                    embeddings=data.tolist(),
                    documents=[f"Fictional record {i}" for i in range(offset, offset + batch)],
                    metadatas=[
                        {"owner_id": "fictional_owner", "chunk_index": i}
                        for i in range(offset, offset + batch)
                    ],
                )
            insert_ms = (time.perf_counter() - start) * 1000
            query = np.zeros((dimension,), dtype=np.float32)
            query[0] = 1.0
            latencies = []
            validation = []
            for _ in range(query_runs):
                t0 = time.perf_counter()
                found = store.query(query_embeddings=[query.tolist()], n_results=5)
                latencies.append((time.perf_counter() - t0) * 1000)
                t1 = time.perf_counter()
                current = store.get_by_ids(found["ids"][0])
                validation.append((time.perf_counter() - t1) * 1000)
                if len(current) != 5:
                    raise AssertionError("Missing 5 synthetic search hits")
            measurements.append(
                {
                    "chunks": count,
                    "dimension": dimension,
                    "float32_bytes_per_vector": 4 * dimension,
                    "sqlite_file_bytes": store.path.stat().st_size,
                    "batch_size": 512,
                    "bulk_insert_ms": round(insert_ms, 2),
                    "retrieval_p50_ms": round(percentile_nearest(latencies, 50), 2),
                    "retrieval_p95_nearest_rank_ms": round(percentile_nearest(latencies, 95), 2),
                    "query_runs": query_runs,
                    "validation_p50_ms": round(statistics.median(validation), 2),
                    "model_embedding_inference_included": False,
                    "bm25_and_generation_included": False,
                    "actual_pdf_source_hashing_included": False,
                }
            )
            del store
            gc.collect()
    return measurements


def run(scratch: Path, *, volumes: tuple[int, ...] = VOLUMES) -> dict:
    scratch.mkdir(parents=True, exist_ok=True)
    with block_network(), sample_memory() as memory:
        started = time.perf_counter()
        recovery = restore_probe(scratch / "restoration")
        revisions = revision_probe(scratch / "revisions")
        sizes = scale_probe(scratch / "scale", volumes=volumes)
        return {
            "stage": "ML.3.13",
            "status": "synthetic_gates_pass"
            if recovery["pass"] and revisions["pass"]
            else "synthetic_gates_fail",
            "restore_and_reconcile": recovery,
            "concurrent_revision_gate": revisions,
            "scale": sizes,
            "memory": memory,
            "wall_ms": round((time.perf_counter() - started) * 1000, 2),
            "audit_only_no_auto_cleanup": True,
            "no_live_documents": True,
            "production_not_modified": True,
            "real_model_not_loaded": True,
            "migration_not_authorized": True,
            "multiuser_rollout_approved": False,
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--max-chunks", choices=(1000, 10000, 100000), type=int, default=100000)
    parser.add_argument("--output", default=".tmp/ml313/reconciliation-scale.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml313", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("New JSON report under .tmp/ml313 only")
    volumes = (
        (1000,) if args.max_chunks == 1000 else ((10000,) if args.max_chunks == 10000 else VOLUMES)
    )
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="synthetic-", dir=area, ignore_cleanup_errors=True
    ) as scratch:
        report = run(Path(scratch), volumes=volumes)
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "restore": report["restore_and_reconcile"]["pass"],
            "concurrent_revisions": report["concurrent_revision_gate"]["pass"],
            "sizes": [row["chunks"] for row in report["scale"]],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] == "synthetic_gates_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
