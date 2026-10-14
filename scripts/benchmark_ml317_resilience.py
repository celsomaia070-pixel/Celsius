"""ML.3.17 — offline cache recovery, subprocess invalidation and backup rollback.

All SQLite databases and generated PDFs are synthetic under .tmp/ml317.
No customer data, network, real embeddings, live cleanup or production changes.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.rag_isolation import rag_db_path, trusted_chunk_metadata  # noqa: E402
from core.rag_source_provenance import SourceLedger  # noqa: E402
from core.vector_store import LocalVectorCollection  # noqa: E402
from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml315_exact_batched import nearest_rank  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml316_tenant_cache import MultiTenantCache  # noqa: E402


def backup_database(src: Path, dst: Path) -> None:
    """SQLite backup API for consistent per-database snapshot while idle."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(src)) as original, closing(sqlite3.connect(dst)) as copy:
        original.backup(copy)


def restore_database(backup: Path, target: Path) -> None:
    """LAB ONLY: an operator-like SQLite restore, never production paths."""
    with closing(sqlite3.connect(backup)) as original, closing(sqlite3.connect(target)) as dest:
        original.backup(dest)


def worker_change(scratch: Path, operation: str) -> int:
    """Independent interpreter touches only its own fixture under .tmp/ml317."""
    with acting_as("owner"):
        root = scratch / "data"
        if operation == "revoke":
            SourceLedger(root).revoke("record-owner")
        elif operation == "delete_vector":
            store = LocalVectorCollection(rag_db_path(root, "owner"))
            store.delete(ids=["managed-owner"])
        elif operation == "edit_file":
            path = root / "documents" / "files" / "fictional-owner.txt"
            path.write_text("FICTITIOUS_CHANGED_BY_ANOTHER_PROCESS", encoding="utf-8")
        else:
            return 92
    return 0


def child(scratch: Path, action: str) -> dict:
    result = subprocess.run(
        [
            sys.executable,
            str(Path(__file__).resolve()),
            "--worker",
            action,
            "--scratch",
            str(scratch),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=35,
        check=False,
        env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
    )
    return {"exit": result.returncode, "ok": result.returncode == 0}


def multiprocess_probe(scratch: Path) -> dict:
    data = scratch / "data"
    fixture = tenant_fixture(data, "owner")
    result = {}
    manager = MultiTenantCache(data, budget_bytes=25_000, max_accounts=1)
    with acting_as("owner"):
        try:
            result["initially_visible"] = (
                fixture["managed_id"] in manager.query(fixture["query"])["ids"]
            )
            subprocess_status = child(scratch, "edit_file")
            result["subprocess_file_edit_exited_zero"] = subprocess_status["ok"]
            result["file_change_blocked"] = (
                fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            )
            path = fixture["ledger"].root / fixture["receipt"].stored_filename
            path.write_text(fixture["managed_text"], encoding="utf-8")
            result["restored_identical_bytes"] = (
                fixture["managed_id"] in manager.query(fixture["query"])["ids"]
            )
            subprocess_status = child(scratch, "revoke")
            result["subprocess_revoke_exited_zero"] = subprocess_status["ok"]
            result["cross_process_tombstone_hidden"] = (
                fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            )
            subprocess_status = child(scratch, "delete_vector")
            result["subprocess_delete_exited_zero"] = subprocess_status["ok"]
            result["cross_process_deleted_vector_hidden"] = (
                fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            )
            result["cache_rebuilds"] = manager.builds
        finally:
            manager.close()
    result["pass"] = all(v for k, v in result.items() if k != "cache_rebuilds")
    return result


def backup_rollback_probe(scratch: Path) -> dict:
    """Prove whether restoring a pre-revocation ledger resurrects a passage.

    Deliberately reports an unmitigated rollback if the legacy local ledger
    grants again: does not disguise successful cache invalidation as safety.
    """
    data = scratch / "data"
    fixture = tenant_fixture(data, "owner")
    ledger_backup = scratch / "backup" / "ledger.sqlite3"
    vector_backup = scratch / "backup" / "vectors.sqlite3"
    backup_database(fixture["ledger"].path, ledger_backup)
    backup_database(fixture["store"].path, vector_backup)
    manager = MultiTenantCache(data, budget_bytes=25_000, max_accounts=1)
    result = {}
    with acting_as("owner"):
        try:
            result["initially_visible"] = (
                fixture["managed_id"] in manager.query(fixture["query"])["ids"]
            )
            fixture["ledger"].revoke(fixture["receipt"].record_id)
            result["revoke_denied"] = (
                fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            )
            restore_database(vector_backup, fixture["store"].path)
            # Keep tombstone: older vectors must stay denied.
            result["vectors_only_restore_denied"] = (
                fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            )
            # Restore the old ledger itself: demonstrates backup anti-rollback
            # weakness if the local ledger is the only revocation authority.
            restore_database(ledger_backup, fixture["ledger"].path)
            after_restore = manager.query(fixture["query"])
            result["revoked_resurrected_by_old_ledger"] = (
                fixture["managed_id"] in after_restore["ids"]
            )
            result["anti_rollback_protection_present"] = not result[
                "revoked_resurrected_by_old_ledger"
            ]
            result["cache_rebuilt_after_restore"] = manager.builds >= 3
        finally:
            manager.close()
    result["no_false_claim_of_homologation"] = True
    return result


def make_large_pdf(path: Path, *, payload_mb: int) -> None:
    """Real synthetic PDF, no OCR or model download, only file-hash I/O."""
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, NameObject

    writer = PdfWriter()
    page = writer.add_blank_page(width=310, height=260)
    stream = DecodedStreamObject()
    # We only measure verified-file hashing, never claim semantic PDF quality.
    stream.set_data(b"% synthetic-pdf-scan-bytes\\n" + b"A" * (payload_mb * 1024**2))
    page[NameObject("/Contents")] = writer._add_object(stream)
    with path.open("wb") as handle:
        writer.write(handle)


def pdf_hash_probe(scratch: Path, *, payload_mb: int = 4) -> dict:
    from core.rag_source_provenance import SourceLedger

    data = scratch / "data"
    owner = "pdf_owner"
    with acting_as(owner):
        ledger = SourceLedger(data)
        ledger.root.mkdir(parents=True, exist_ok=True)
        stored = "fictional-book.pdf"
        file_path = ledger.root / stored
        make_large_pdf(file_path, payload_mb=payload_mb)
        receipt = ledger.enroll("fictional-book-record", stored, stored)
        chunk = "FICTITIOUS_PDF_PAGE_DATA_ONLY_NO_REAL_BOOK"
        chunk_id = "fictional-pdf-chunk"
        embedding = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
        meta = trusted_chunk_metadata(
            owner=owner,
            doc_name=stored,
            text=chunk,
            chunk=chunk,
            chunk_index=0,
            untrusted_metadata=None,
        )
        meta.update(
            {
                "provenance_mode": "managed",
                "source_record_id": receipt.record_id,
                "source_file_sha256": receipt.sha256,
                "source_revision": receipt.revision,
                "stored_filename": receipt.stored_filename,
                "source_page": None,
                "page_text_sha256": None,
            }
        )
        LocalVectorCollection(rag_db_path(data, owner)).add(
            ids=[chunk_id],
            documents=[chunk],
            embeddings=[embedding.tolist()],
            metadatas=[meta],
        )
        ledger.register_passages(receipt, [(chunk_id, chunk, None, None)])
        manager = MultiTenantCache(data, budget_bytes=30_000, max_accounts=1)
        try:
            times = []
            for _ in range(7):
                start = time.perf_counter()
                got = manager.query(embedding)
                times.append((time.perf_counter() - start) * 1000)
                if chunk_id not in got["ids"]:
                    raise AssertionError("Verified synthetic PDF lost its passage")
            file_path.write_bytes(file_path.read_bytes() + b"changed")
            after_edit = chunk_id not in manager.query(embedding)["ids"]
        finally:
            manager.close()
        return {
            "file_bytes": file_path.stat().st_size,
            "queries": len(times),
            "warm_p50_ms": round(nearest_rank(times[1:], 0.5), 2),
            "warm_p95_ms": round(nearest_rank(times[1:], 0.95), 2),
            "rehash_each_managed_source": True,
            "mutation_blocked": after_edit,
            "note": "PDF synthetically generated; no OCR, semantic extraction or inference",
        }


def rss_probe(scratch: Path, *, tenants: int = 5) -> dict:
    import psutil

    data = scratch / "data"
    rng = np.random.default_rng(317)
    proc = psutil.Process()
    baseline = proc.memory_info().rss
    raw_rows = 1500
    dimension = 128
    memory_cap = (raw_rows * (dimension * 4 + 4)) * 2 + 2000
    manager = MultiTenantCache(data, budget_bytes=memory_cap, max_accounts=2)
    observed = []
    try:
        for j in range(tenants):
            owner = f"lab_{j}"
            with acting_as(owner):
                SourceLedger(data)
                store = LocalVectorCollection(rag_db_path(data, owner))
                values = rng.standard_normal((raw_rows, dimension), dtype=np.float32)
                values /= np.linalg.norm(values, axis=1, keepdims=True)
                labels = [f"INVENTED_{owner}_{i}" for i in range(raw_rows)]
                store.add(
                    ids=[f"{owner}-{i}" for i in range(raw_rows)],
                    documents=labels,
                    embeddings=values.tolist(),
                    metadatas=[
                        trusted_chunk_metadata(
                            owner=owner,
                            doc_name=labels[i],
                            text=labels[i],
                            chunk=labels[i],
                            chunk_index=i,
                            untrusted_metadata=None,
                        )
                        for i in range(raw_rows)
                    ],
                )
                result = manager.query(values[0], top_k=5)
                observed.append(
                    {
                        "rows": result["cached_vectors"],
                        "memory_budget_respected": manager.memory_bytes <= memory_cap,
                        "resident_accounts": len(manager._entries),
                        "rss_bytes": proc.memory_info().rss,
                    }
                )
        return {
            "total_accounts": tenants,
            "resident_limit": 2,
            "cache_nominal_budget_bytes": memory_cap,
            "peak_rss_sampled_bytes": max(item["rss_bytes"] for item in observed),
            "rss_increase_bytes": max(item["rss_bytes"] for item in observed) - baseline,
            "all_nominal_budgets_respected": all(
                item["memory_budget_respected"] and item["resident_accounts"] <= 2
                for item in observed
            ),
            "evictions": manager.evictions,
            "process_rss_is_not_capped_by_matrix_budget": True,
        }
    finally:
        manager.close()


def run(scratch: Path, *, pdf_mb: int = 4) -> dict:

    scratch.mkdir(parents=True, exist_ok=True)
    with block_network(), sample_memory() as sampled:
        start = time.perf_counter()
        multi = multiprocess_probe(scratch / "multiprocess")
        rollback = backup_rollback_probe(scratch / "restoration")
        pdf = pdf_hash_probe(scratch / "pdf", payload_mb=pdf_mb)
        rss = rss_probe(scratch / "rss")
        hard_gates = {
            "multiprocess_changes_fail_closed": multi["pass"],
            "restoring_only_vectors_respects_tombstones": rollback["vectors_only_restore_denied"],
            "cache_invalidated_on_backup_restore": rollback["cache_rebuilt_after_restore"],
            "large_managed_pdf_checks_source_hash": pdf["mutation_blocked"],
            "multi_account_nominal_budget": rss["all_nominal_budgets_respected"],
            "durable_revocation_after_old_ledger_restore": rollback[
                "anti_rollback_protection_present"
            ],
        }
        return {
            "stage": "ML.3.17",
            "schema_version": 1,
            "status": "all_rollout_gates_pass"
            if all(hard_gates.values())
            else "rollout_blocked_by_security_gap",
            "rollout_gates": hard_gates,
            "multiprocess": multi,
            "backup_rollback": rollback,
            "synthetic_pdf": pdf,
            "process_memory": rss,
            "wall_ms": round((time.perf_counter() - start) * 1000, 2),
            "sampled_memory": sampled,
            "no_real_data": True,
            "production_changed": False,
            "cache_production_rollout_approved": False,
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--worker", choices=("revoke", "delete_vector", "edit_file"))
    parser.add_argument("--scratch")
    parser.add_argument("--pdf-mb", type=int, choices=(1, 4, 8), default=4)
    parser.add_argument("--output", default=".tmp/ml317/resilience.json")
    args = parser.parse_args(argv)
    from core.file_security import validate_managed_path

    area = validate_managed_path(ROOT / ".tmp/ml317", data_root=ROOT / ".tmp")
    if args.worker:
        if not args.scratch:
            parser.error("Worker requires scratch")
        safe = validate_managed_path(Path(args.scratch), data_root=area)
        return worker_change(safe, args.worker)
    if not args.run:
        parser.print_help()
        return 0
    target = validate_managed_path(ROOT / args.output, data_root=area)
    if target.suffix != ".json" or target.exists():
        parser.error("New JSON under .tmp/ml317 is required")
    area.mkdir(parents=True, exist_ok=True)
    from core.json_persistence import atomic_write_json

    with tempfile.TemporaryDirectory(
        prefix="synthetic-", dir=area, ignore_cleanup_errors=True
    ) as folder:
        report = run(Path(folder), pdf_mb=args.pdf_mb)
        atomic_write_json(target, report)
    print(
        {
            "status": report["status"],
            "failed_gates": [k for k, v in report["rollout_gates"].items() if not v],
            "report": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    # A detected security gap fails rollout but must not make the diagnostic
    # script lose its ability to persist the evidence as an audit result.
    return 0 if report["status"] == "all_rollout_gates_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
