"""E7.5 multi-process WAL, staged-index and crash-recovery rehearsal.

Creates ONLY disposable synthetic SQLite databases under this repo's .tmp.
Public CLI intentionally cannot accept a source database, service or data path.
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing
import os
import sqlite3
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
    _VALID_INDEX_SQL,
    create_staged_indexes,
    drop_staged_indexes,
    ready,
)
from core.settings import Settings  # noqa: E402
from core.sqlite_store import connect  # noqa: E402
from scripts.benchmark_e71_scale import _customer_rows, seed  # noqa: E402
from scripts.benchmark_e74_write_restore import (  # noqa: E402
    _row,
    copy_sqlite,
    snapshot,
)


def _writer(db_path: str, worker: int, cycles: int, gate, signal) -> None:
    """Independent uncoordinated SQLite writer simulating another app process."""
    try:
        signal.put(("ready", "writer", worker))
        if not gate.wait(timeout=15):
            raise TimeoutError("Writer launch gate expired")
        for i in range(cycles):
            identifier = f"e75_writer_{worker}_{i:04d}"
            with connect(Path(db_path), exact_path=True) as db:
                db.execute(
                    "INSERT INTO business_records VALUES (?, 'customers', ?)",
                    (identifier, _row(identifier, "12/10/2026 12:00")),
                )
            with connect(Path(db_path), exact_path=True) as db:
                db.execute(
                    "UPDATE business_records SET payload=? WHERE id=?",
                    (_row(identifier, "13/10/2026 12:00", "Inativo"), identifier),
                )
            if i % 4 == 0:
                with connect(Path(db_path), exact_path=True) as db:
                    db.execute("DELETE FROM business_records WHERE id=?", (identifier,))
            time.sleep(0.002)
        signal.put(("done", "writer", worker))
    except BaseException as exc:
        signal.put(("error", "writer", worker, type(exc).__name__, str(exc)))
        raise


def _reader(db_path: str, worker: int, cycles: int, gate, signal) -> None:
    try:
        file = Path(db_path)
        settings = Settings(_env_file=None, base_dir=file.parent, data_dir=file.parent)
        service = BusinessRecordService(data_file=file.with_suffix(".json"), settings=settings)
        signal.put(("ready", "reader", worker))
        if not gate.wait(timeout=15):
            raise TimeoutError("Reader launch gate expired")
        for _ in range(cycles):
            page = service.search_page("customers", limit=50)
            if len(page.items) != 50 or len({item.id for item in page.items}) != 50:
                raise AssertionError("Unexpected page size or duplicates during concurrent writes")
            filtered = service.search_page("customers", "MARÍLIA", limit=10)
            if len(filtered.items) != 10:
                raise AssertionError("Unicode filtering changed under concurrency")
            time.sleep(0.002)
        signal.put(("done", "reader", worker))
    except BaseException as exc:
        signal.put(("error", "reader", worker, type(exc).__name__, str(exc)))
        raise


def _crash_with_uncommitted_write(db_path: str) -> None:
    with sqlite3.connect(db_path, timeout=10) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "INSERT INTO business_records VALUES ('e75_uncommitted', 'customers', 'invalid')"
        )
        os._exit(71)


def _crash_inside_index_savepoint(db_path: str) -> None:
    with sqlite3.connect(db_path, timeout=10) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("SAVEPOINT e75_crash")
        db.execute(_VALID_INDEX_SQL)
        os._exit(72)


def _must_exit_after_crash(ctx, target, db_path: Path, expected: int) -> None:
    process = ctx.Process(target=target, args=(str(db_path),))
    process.start()
    process.join(timeout=15)
    if process.is_alive():
        process.terminate()
        process.join(timeout=5)
        raise TimeoutError("Crash simulation child did not terminate")
    if process.exitcode != expected:
        raise AssertionError(
            f"Crash subprocess exited with {process.exitcode}, expected {expected}"
        )


def rehearse(
    base: Path, *, rows: int = 1000, writers: int = 3, readers: int = 2, cycles: int = 12
) -> dict:
    if rows not in (1000, 10000) or not 2 <= writers <= 4 or not 1 <= readers <= 4:
        raise ValueError("Only controlled synthetic writer/reader scenarios are supported")
    if not 5 <= cycles <= 60:
        raise ValueError("5..60 cycles required")
    settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
    service = BusinessRecordService(settings=settings)
    source = service.data_file.with_suffix(".db")
    with connect(source, exact_path=True) as db:
        seed(db, "INSERT INTO business_records VALUES (?, ?, ?)", _customer_rows(rows))
    baseline = snapshot(source)
    assert baseline["fingerprint"]["rows"] == rows and not baseline["staged_indexes_ready"]
    ctx = multiprocessing.get_context("spawn")
    gate, signal = ctx.Event(), ctx.Queue()
    children = [
        ctx.Process(target=_writer, args=(str(source), i, cycles, gate, signal))
        for i in range(writers)
    ] + [
        ctx.Process(target=_reader, args=(str(source), i, cycles * 2, gate, signal))
        for i in range(readers)
    ]
    durations = []
    checkpoint = None
    in_flight_backup = base / "active-wal-snapshot.db"
    errors = []
    ready_count = 0
    try:
        for child in children:
            child.start()
        deadline = time.monotonic() + 25
        while ready_count < len(children):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Child startup timed out")
            import queue

            try:
                status = signal.get(timeout=min(remaining, 1))
            except queue.Empty:
                if any(child.exitcode not in (None, 0) for child in children):
                    raise RuntimeError("A worker failed before startup") from None
                continue
            if status[0] != "ready":
                raise RuntimeError(f"Unexpected startup state {status}")
            ready_count += 1
        gate.set()

        # DDL and other-app writers contend through native SQLite WAL locks.
        # Both E7.3 indexes are always installed/dropped as one savepoint unit.
        for _ in range(3):
            start = time.perf_counter()
            with connect(source, exact_path=True) as db:
                create_staged_indexes(db)
                assert ready(db)
            durations.append(round((time.perf_counter() - start) * 1000, 3))
            assert service.search_page("customers", limit=1).items
            with connect(source, exact_path=True) as db:
                checkpoint = list(db.execute("PRAGMA wal_checkpoint(PASSIVE)").fetchone())
            start = time.perf_counter()
            with connect(source, exact_path=True) as db:
                drop_staged_indexes(db)
                assert not ready(db)
            durations.append(round((time.perf_counter() - start) * 1000, 3))

        # Online backup while workers are still eligible to commit.
        copy_sqlite(source, in_flight_backup)
        active_backup = snapshot(in_flight_backup)
        if active_backup["integrity_check"] != "ok":
            raise AssertionError("Concurrent online backup was not integral")

        for child in children:
            child.join(timeout=45)
            if child.is_alive():
                raise TimeoutError("A concurrent worker did not complete")
            if child.exitcode != 0:
                raise RuntimeError(f"Worker failed with exit={child.exitcode}")
        completions = []
        for _ in children:
            status = signal.get(timeout=10)
            if status[0] == "error":
                errors.append(status)
            elif status[0] == "done":
                completions.append(status)
            else:
                raise RuntimeError(f"Unexpected worker completion: {status}")
        if errors or len(completions) != len(children):
            raise RuntimeError(f"Missing worker completions or errors: {errors}")

    finally:
        gate.set()
        for child in children:
            if child.is_alive():
                child.terminate()
            child.join(timeout=5)
        signal.close()
        signal.join_thread()

    final = snapshot(source)
    expected_added = writers * (cycles - math.ceil(cycles / 4))
    if final["fingerprint"]["rows"] != rows + expected_added:
        raise AssertionError(f"Lost or duplicated committed writes: {final}")
    if final["integrity_check"] != "ok" or final["staged_indexes_ready"]:
        raise AssertionError("Schema or integrity damaged after concurrent DDL")
    # A concurrent backup can precede a DELETE and therefore contain more
    # rows than the final database, while still being a valid WAL snapshot.
    if not rows <= active_backup["fingerprint"]["rows"] <= rows + writers * cycles:
        raise AssertionError("Online backup includes an impossible number of rows")
    with connect(source, exact_path=True) as db:
        for worker in range(writers):
            actual = db.execute(
                "SELECT COUNT(*) FROM business_records WHERE id LIKE ?",
                (f"e75_writer_{worker}_%",),
            ).fetchone()[0]
            if actual != cycles - math.ceil(cycles / 4):
                raise AssertionError(f"Worker {worker} committed only {actual} rows")

    # Crash AFTER DML but BEFORE commit must neither corrupt nor persist it.
    _must_exit_after_crash(ctx, _crash_with_uncommitted_write, source, 71)
    after_crash = snapshot(source)
    if after_crash["fingerprint"] != final["fingerprint"]:
        raise AssertionError("Interrupted uncommitted write persisted")

    # Crash DURING the first index within SAVEPOINT: no partial schema survives.
    _must_exit_after_crash(ctx, _crash_inside_index_savepoint, source, 72)
    after_ddl_crash = snapshot(source)
    if after_ddl_crash != after_crash:
        raise AssertionError("Interrupted index creation persisted a partial schema")

    with connect(source, exact_path=True) as db:
        create_staged_indexes(db)
        assert ready(db)
    indexed = snapshot(source)
    with connect(source, exact_path=True) as db:
        drop_staged_indexes(db)
    restored = snapshot(source)
    if indexed["fingerprint"] != final["fingerprint"] or restored != final:
        raise AssertionError("Staging and rollback modified committed records")

    return {
        "scope": "synthetic_multi_process_WAL_only",
        "rows_start": rows,
        "writers": writers,
        "readers": readers,
        "cycles_per_writer": cycles,
        "expected_additional_records": expected_added,
        "final_rows": final["fingerprint"]["rows"],
        "writer_losses_or_duplicates": 0,
        "all_children_exit_zero": True,
        "index_install_drop_cycles": 3,
        "schema_operations_ms": durations,
        "last_passive_wal_checkpoint": checkpoint,
        "backup_midflight_integrity": active_backup["integrity_check"],
        "backup_midflight_rows": active_backup["fingerprint"]["rows"],
        "crashed_uncommitted_write_rolled_back": True,
        "crashed_index_savepoint_rolled_back": True,
        "data_unchanged_after_reinstall_rollback": True,
        "final_integrity_check": restored["integrity_check"],
        "final_schema_legacy": not restored["staged_indexes_ready"],
        "not_production_acceptance": True,
        "limitations": [
            "Independent local Python processes only; no live desktop/web services.",
            "All databases and WAL/backup snapshots are discarded after the run.",
            "No live restore, user data, GGUF inference, WhatsApp or remote clients.",
            "Crash simulation uses deliberate subprocess termination on synthetic copies.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=1000, choices=(1000, 10000))
    parser.add_argument("--writers", type=int, default=3)
    parser.add_argument("--readers", type=int, default=2)
    parser.add_argument("--cycles", type=int, default=12)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E75-multiprocess-wal.json",
    )
    args = parser.parse_args()
    if not 2 <= args.writers <= 4 or not 1 <= args.readers <= 4:
        parser.error("Only 2..4 writers and 1..4 readers allowed")
    if not 5 <= args.cycles <= 60:
        parser.error("Only 5..60 cycles allowed")
    path = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if path.suffix != ".json":
        parser.error("Report must be .json inside project .tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-e75-", dir=ROOT / ".tmp") as directory:
        report = rehearse(
            Path(directory),
            rows=args.rows,
            writers=args.writers,
            readers=args.readers,
            cycles=args.cycles,
        )
    atomic_write_json(path, report)
    print(
        json.dumps(
            {
                "final_rows": report["final_rows"],
                "writers": report["writers"],
                "readers": report["readers"],
                "no_lost_commits": report["writer_losses_or_duplicates"] == 0,
                "crash_rollback_ok": report["crashed_index_savepoint_rolled_back"],
                "report": str(path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
