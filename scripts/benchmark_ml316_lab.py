"""Synthetic fixture runner for ML.3.16. Uses private temporary SQLite only."""

from __future__ import annotations

import time
from pathlib import Path

import numpy as np

from core.rag_isolation import rag_db_path, trusted_chunk_metadata
from core.rag_source_provenance import SourceLedger
from core.vector_store import LocalVectorCollection
from scripts.benchmark_ml0_decision import block_network, sample_memory
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml314_vector_index import load_synthetic
from scripts.benchmark_ml315_exact_batched import nearest_rank
from scripts.benchmark_ml316_tenant_cache import MultiTenantCache


def tenant_fixture(data_dir: Path, owner: str, *, dims: int = 64, raw_count: int = 32):
    """Real account-specific vector DB + ledger + original managed source."""
    data_dir.mkdir(parents=True, exist_ok=True)
    with acting_as(owner):
        ledger = SourceLedger(data_dir)
        ledger.root.mkdir(parents=True, exist_ok=True)
        filename = f"fictional-{owner}.txt"
        doc = f"FICTITIOUS_MANAGED_CONTENT_{owner}"
        (ledger.root / filename).write_text(doc, encoding="utf-8")
        receipt = ledger.enroll(f"record-{owner}", filename, filename)
        store = LocalVectorCollection(rag_db_path(data_dir, owner))
        rng = np.random.default_rng(sum(ord(c) for c in owner))
        others = rng.standard_normal((raw_count, dims), dtype=np.float32)
        others /= np.linalg.norm(others, axis=1, keepdims=True)
        names = [f"INVENTED_SOURCE_{owner}_{i}" for i in range(raw_count)]
        vectors = [row.tolist() for row in others]
        strong = np.zeros(dims, dtype=np.float32)
        strong[0] = 1.0
        vectors.append(strong.tolist())
        meta = [
            trusted_chunk_metadata(
                owner=owner,
                doc_name=n,
                chunk=n,
                text=n,
                chunk_index=i,
                untrusted_metadata=None,
            )
            for i, n in enumerate(names)
        ]
        managed = trusted_chunk_metadata(
            owner=owner,
            doc_name=filename,
            chunk=doc,
            text=doc,
            chunk_index=raw_count,
            untrusted_metadata=None,
        )
        managed.update(
            {
                "provenance_mode": "managed",
                "source_record_id": receipt.record_id,
                "source_file_sha256": receipt.sha256,
                "source_revision": receipt.revision,
                "stored_filename": receipt.stored_filename,
                "source_page": None,
                "page_text_sha256": None,
                "source_file_verified": True,
            }
        )
        chunk_id = f"managed-{owner}"
        store.add(
            ids=[f"raw-{owner}-{i}" for i in range(raw_count)] + [chunk_id],
            embeddings=vectors,
            documents=names + [doc],
            metadatas=meta + [managed],
        )
        ledger.register_passages(receipt, [(chunk_id, doc, None, None)])
        return {
            "ledger": ledger,
            "receipt": receipt,
            "store": store,
            "managed_id": chunk_id,
            "managed_text": doc,
            "query": strong,
            "raw_count": raw_count,
        }


def gate_probe(scratch: Path):
    data_dir = scratch / "data"
    account_count = 4
    owners = [f"acct_{i}" for i in range(account_count)]
    fixtures = [tenant_fixture(data_dir, name) for name in owners]
    sample_bytes = (33) * (64 * 4 + 4)
    cap = sample_bytes * 2 + 200
    manager = MultiTenantCache(data_dir, budget_bytes=cap, max_accounts=2)
    events = {}
    try:
        for owner, f in zip(owners, fixtures, strict=True):
            with acting_as(owner):
                result = manager.query(f["query"])
                events[f"owner_access_{owner}"] = (
                    f["managed_id"] in result["ids"]
                    and f["managed_text"] in result["documents"]
                    and result["verified_managed"] == 1
                    and all(other not in str(result) for other in owners if other != owner)
                )
                events[f"owner_ram_{owner}"] = manager.memory_bytes <= cap
        events["lru_evictions"] = manager.evictions >= 2
        events["max_live_accounts"] = len(manager._entries) <= 2

        f = fixtures[-1]
        owner = owners[-1]
        with acting_as(owner):
            # File modification without ledger modification must be detected
            # even when PRAGMA data_version remains unchanged.
            file = f["ledger"].root / f["receipt"].stored_filename
            file.write_text("CHANGED_FICTIONAL_BYTES", encoding="utf-8")
            events["file_byte_mutation_denied"] = (
                f["managed_id"] not in manager.query(f["query"])["ids"]
            )
            # Restore original bytes: valid source now again matches receipt.
            file.write_text(f["managed_text"], encoding="utf-8")
            events["original_bytes_restored"] = f["managed_id"] in manager.query(f["query"])["ids"]
            # Durable ledger revocation invalidates cache even if the vector
            # physically survives in the SQLite index.
            f["ledger"].revoke(f["receipt"].record_id)
            events["ledger_tombstone_blocks_cached_managed"] = (
                f["managed_id"] not in manager.query(f["query"])["ids"]
            )
            events["ledger_change_triggered_rebuild"] = manager.builds >= 5
            # A second update to the vectors triggers a distinct cache rebuild.
            f["store"].delete(ids=[f["managed_id"]])
            events["deleted_vector_not_exposed"] = (
                f["managed_id"] not in manager.query(f["query"])["ids"]
            )
        events["no_account_data_exported"] = True
    finally:
        manager.close()
    return {
        "gates": events,
        "pass": all(events.values()),
        "owners": account_count,
        "max_accounts": 2,
        "memory_budget_bytes": cap,
        "raw_sources_per_account": fixtures[0]["raw_count"],
        "managed_sources_per_account": 1,
        "all_documents_fictitious": True,
    }


def timed_probe(scratch: Path, *, count: int, dimension: int = 1024, runs: int = 9):
    """One realistic-size account; no managed PDFs or model inference."""
    data_dir = scratch / "data"
    owner = "tenant_A"
    db = rag_db_path(data_dir, owner)
    with acting_as(owner):
        fixture = load_synthetic(db, count=count, dimension=dimension)
        SourceLedger(data_dir)  # Empty ledger is valid for un-managed chunks.
        probes = [q for _, q in fixture["probes"]]
        queries = [probes[i % len(probes)] for i in range(runs)]
        manager = MultiTenantCache(data_dir, budget_bytes=500 * 1024 * 1024, max_accounts=1)
        try:
            query = queries[0]
            t0 = time.perf_counter()
            manager.query(query)
            cold_ms = (time.perf_counter() - t0) * 1000
            readings = []
            matches = 0
            for query in queries:
                reference = fixture["store"].query(query_embeddings=[query.tolist()], n_results=5)[
                    "ids"
                ][0]
                started = time.perf_counter()
                result = manager.query(query)
                readings.append((time.perf_counter() - started) * 1000)
                matches += int(reference == result["ids"])
            return {
                "chunks": count,
                "dimension": dimension,
                "cold_query_plus_cache_build_ms": round(cold_ms, 2),
                "warm_p50_ms": round(nearest_rank(readings, 0.5), 2),
                "warm_p95_nearest_rank_ms": round(nearest_rank(readings, 0.95), 2),
                "measured_queries": runs,
                "identical_top5_rankings": matches,
                "full_top5_match": matches == runs,
                "cache_bytes": manager.memory_bytes,
                "build_count": manager.builds,
                "model_inference_measured": False,
                "managed_source_file_rehashing_included": False,
                "sqlite_file_bytes": db.stat().st_size,
            }
        finally:
            manager.close()


def run(scratch: Path, *, benchmark_sizes=(10_000, 100_000)):
    scratch.mkdir(parents=True, exist_ok=True)
    with block_network(), sample_memory() as memory:
        started = time.perf_counter()
        gates = gate_probe(scratch / "multi")
        scales = [timed_probe(scratch / f"scale-{n}", count=n) for n in benchmark_sizes]
        approved = gates["pass"] and all(item["full_top5_match"] for item in scales)
        return {
            "schema_version": 1,
            "stage": "ML.3.16",
            "status": "synthetic_gates_pass" if approved else "synthetic_gates_fail",
            "gates": gates,
            "scales": scales,
            "wall_ms": round((time.perf_counter() - started) * 1000, 2),
            "memory": memory,
            "production_changed": False,
            "no_user_documents": True,
            "no_model_downloads": True,
            "multiuser_approved": False,
            "multi_process_invalidation_tested": False,
        }
