"""E7.4: benchmark durable writes and verify WAL backup, restore, rollback.

Disposable synthetic databases only. Deliberately no --database or --apply
flag: this executable cannot target an existing operational Celsius store.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.business_records import BusinessRecordService  # noqa: E402
from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.record_query_indexes import (  # noqa: E402
    create_staged_indexes,
    drop_staged_indexes,
    ready,
)
from core.settings import Settings  # noqa: E402
from core.sqlite_store import connect  # noqa: E402
from scripts.benchmark_e71_scale import _customer_rows, seed  # noqa: E402


def _sample(items: list[float]) -> dict:
    ordered = sorted(items)
    return {
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
        "total_ms": round(sum(ordered), 3),
        "samples": len(ordered),
    }


def fingerprint(db) -> dict:
    """Hash complete table content, including invalid payloads and module IDs."""
    digest = hashlib.sha256()
    count = 0
    for row in db.execute("SELECT id, module_id, payload FROM business_records ORDER BY id"):
        for part in (row["id"], row["module_id"], row["payload"]):
            encoded = part.encode("utf-8")
            digest.update(len(encoded).to_bytes(8, "big"))
            digest.update(encoded)
        count += 1
    return {"rows": count, "sha256": digest.hexdigest()}


def snapshot(file: Path) -> dict:
    """Read all committed data + index state using the durable store connection."""
    with connect(file, exact_path=True) as db:
        check = db.execute("PRAGMA integrity_check").fetchone()[0]
        return {
            "integrity_check": check,
            "fingerprint": fingerprint(db),
            "staged_indexes_ready": ready(db),
            "invalid_rows": db.execute(
                "SELECT COUNT(*) FROM business_records WHERE NOT json_valid(payload)"
            ).fetchone()[0],
        }


def copy_sqlite(source: Path, target: Path) -> None:
    """Online SQLite backup API, not a risky copy of the main WAL file."""
    if target.exists():
        raise FileExistsError("Refusing to replace an existing backup or restored database")
    with (
        connect(source, exact_path=True) as origin,
        connect(target, exact_path=True) as destination,
    ):
        origin.backup(destination)


def _row(identifier: str, date: str, status: str = "Ativo") -> str:
    return json.dumps(
        {
            "id": identifier,
            "module_id": "customers",
            "title": f"Cliente sintético {identifier}",
            "fields": {"status": status, "contato": "Marília"},
            "created_at": date,
            "updated_at": date,
        },
        ensure_ascii=False,
    )


def write_cycle(service: BusinessRecordService, rows: int, samples: int) -> dict:
    """Same durable, single-row transactions in both schemas."""
    result = {}
    for kind in ("insert", "update", "delete"):
        durations = []
        for i in range(samples):
            identifier = f"e74_{i:04d}"
            target = f"c{i % rows:06d}"
            start = time.perf_counter()
            with connect(service.data_file) as db:
                if kind == "insert":
                    db.execute(
                        "INSERT INTO business_records VALUES (?, 'customers', ?)",
                        (identifier, _row(identifier, "12/10/2026 12:00")),
                    )
                elif kind == "update":
                    db.execute(
                        "UPDATE business_records SET payload=? WHERE id=?",
                        (_row(target, "13/10/2026 12:00", "Inativo"), target),
                    )
                else:
                    db.execute("DELETE FROM business_records WHERE id=?", (identifier,))
            durations.append((time.perf_counter() - start) * 1000)
        result[kind] = _sample(durations)
    return result


def one_run(base: Path, rows: int, samples: int, indexed: bool) -> dict:
    settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
    service = BusinessRecordService(settings=settings)
    db_file = service.data_file.with_suffix(".db")
    with connect(service.data_file) as db:
        seed(db, "INSERT INTO business_records VALUES (?, ?, ?)", _customer_rows(rows))
        if indexed:
            create_staged_indexes(db)
    before = snapshot(db_file)
    assert before["fingerprint"]["rows"] == rows
    assert before["staged_indexes_ready"] == indexed
    writes = write_cycle(service, rows, samples)
    after_writes = snapshot(db_file)
    with connect(db_file, exact_path=True) as db:
        db_logical_bytes = (
            db.execute("PRAGMA page_size").fetchone()[0]
            * db.execute("PRAGMA page_count").fetchone()[0]
        )
    assert after_writes["fingerprint"]["rows"] == rows
    assert after_writes["integrity_check"] == "ok"
    assert after_writes["invalid_rows"] == 0

    # Backup after WAL commits, then restore it into an entirely new DB.
    backup_file = base / "isolated-backup.db"
    restore_file = base / "isolated-restore.db"
    copy_sqlite(db_file, backup_file)
    backup_state = snapshot(backup_file)
    copy_sqlite(backup_file, restore_file)
    restore_state = snapshot(restore_file)
    if backup_state != after_writes or restore_state != after_writes:
        raise AssertionError("Backup/restore changed rows, integrity or index state")

    restored_service = BusinessRecordService(
        data_file=restore_file.with_suffix(".json"), settings=settings
    )
    original_page = service.search_page("customers", limit=50)
    restored_page = restored_service.search_page("customers", limit=50)
    assert [row.id for row in original_page.items] == [row.id for row in restored_page.items]
    assert original_page.has_more == restored_page.has_more

    # Deliberately introduce a corrupted row on the restored COPY only.
    with connect(restore_file, exact_path=True) as db:
        db.execute(
            "INSERT INTO business_records VALUES (?, 'customers', ?)",
            ("invalid_synthetic", "malformed-json"),
        )
    try:
        restored_service.search_page("customers", limit=50)
    except Exception as exc:
        if not ("malformed JSON" in str(exc) or isinstance(exc, ValueError)):
            raise
    else:
        raise AssertionError("A corrupted restored row was silently hidden")

    rollback = None
    if indexed:
        # Delete the synthetic corruption before assessing exact rollback data.
        with connect(restore_file, exact_path=True) as db:
            db.execute("DELETE FROM business_records WHERE id='invalid_synthetic'")
            drop_staged_indexes(db)
        rollback_state = snapshot(restore_file)
        if rollback_state["fingerprint"] != after_writes["fingerprint"]:
            raise AssertionError("Dropping indexes altered business data")
        if rollback_state["staged_indexes_ready"]:
            raise AssertionError("Index rollback left the optimization active")
        rolled_back_page = restored_service.search_page("customers", limit=50)
        assert [row.id for row in rolled_back_page.items] == [row.id for row in original_page.items]
        rollback = {
            "same_business_data": True,
            "same_first_page": True,
            "indexes_removed": True,
            "integrity_check": rollback_state["integrity_check"],
        }
    return {
        "indexed": indexed,
        "rows": rows,
        "transactions_per_operation": samples,
        "writes": writes,
        "backup_restores_original_fingerprint": True,
        "restore_preserves_indexes": backup_state["staged_indexes_ready"] == indexed,
        "original_db_integrity": after_writes["integrity_check"],
        "restored_db_integrity": restore_state["integrity_check"],
        "logical_db_bytes_after_writes": db_logical_bytes,
        "backup_file_bytes": backup_file.stat().st_size,
        "before_writes_fingerprint": before["fingerprint"],
        "after_writes_fingerprint": after_writes["fingerprint"],
        "rollback": rollback,
        "corrupted_restored_copy_rejected": True,
    }


def compare(base: Path, rows: int, samples: int) -> dict:
    if rows not in (1000, 10000, 100000) or not 5 <= samples <= 100:
        raise ValueError("Only 1k/10k/100k records and 5-100 transactions are supported.")
    # Both groups use equal synthetic records and the same number of committed
    # transactions. Environment and OS caching can still affect the timings.
    baseline = one_run(base / "without", rows, samples, False)
    indexed = one_run(base / "with", rows, samples, True)
    if baseline["before_writes_fingerprint"] != indexed["before_writes_fingerprint"]:
        raise AssertionError("The benchmark datasets are not identical")
    if baseline["after_writes_fingerprint"] != indexed["after_writes_fingerprint"]:
        raise AssertionError("Index maintenance changed final business records")
    comparison = {}
    for name in ("insert", "update", "delete"):
        old, new = baseline["writes"][name], indexed["writes"][name]
        comparison[name] = {
            "without_index": old,
            "with_indexes": new,
            "write_p95_overhead_x": round(new["p95_ms"] / max(old["p95_ms"], 0.001), 2),
            "write_p95_added_ms": round(new["p95_ms"] - old["p95_ms"], 3),
        }
    return {
        "scope": "synthetic_only_no_active_databases",
        "rows_per_module": rows,
        "samples_per_write_operation": samples,
        "comparisons": comparison,
        "baseline": baseline,
        "indexed": indexed,
        "data_unchanged_after_index_rollback": bool(indexed["rollback"]["same_business_data"]),
        "backup_restore_verified": True,
        "no_live_migration": True,
        "limitations": [
            "Warm OS cache and small synthetic rows; not a production write SLA.",
            "Serial single-process transactions only; no real parallel writers.",
            "Not a disaster-recovery drill for the user's operational machine.",
            "Backup and restore were performed in separate disposable directories.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=100000, choices=(1000, 10000, 100000))
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E74-write-and-restore.json",
    )
    args = parser.parse_args()
    if not 5 <= args.samples <= 100:
        parser.error("Samples must be in 5..100.")
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix != ".json":
        parser.error("Output must be a .json file inside the project .tmp.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-e74-", dir=ROOT / ".tmp") as directory:
        report = compare(Path(directory), args.rows, args.samples)
    atomic_write_json(output, report)
    print(
        json.dumps(
            {
                "rows": report["rows_per_module"],
                "overhead_p95_x": {
                    name: entry["write_p95_overhead_x"]
                    for name, entry in report["comparisons"].items()
                },
                "backup_restore_verified": report["backup_restore_verified"],
                "index_rollback_preserves_data": report["data_unchanged_after_index_rollback"],
                "output": str(output),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )


if __name__ == "__main__":
    raise SystemExit(main())
