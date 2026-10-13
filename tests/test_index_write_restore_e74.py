"""E7.4: synthetic transactional writes, WAL backup/restore and rollback gates."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.record_query_indexes import (
    INVALID_INDEX,
    VALID_SORT_INDEX,
    create_staged_indexes,
    drop_staged_indexes,
    ready,
)
from core.settings import Settings
from core.sqlite_store import connect
from scripts.benchmark_e74_write_restore import (
    _row,
    compare,
    copy_sqlite,
    fingerprint,
    snapshot,
)


def _service(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    return BusinessRecordService(settings=settings)


def test_transactions_backup_restore_and_rollback_are_identical(tmp_path):
    report = compare(tmp_path / "isolated", rows=1000, samples=5)
    assert report["scope"] == "synthetic_only_no_active_databases"
    assert report["backup_restore_verified"] is True
    assert report["data_unchanged_after_index_rollback"]
    assert report["no_live_migration"]
    assert report["indexed"]["rollback"] == {
        "same_business_data": True,
        "same_first_page": True,
        "indexes_removed": True,
        "integrity_check": "ok",
    }
    assert (
        report["indexed"]["after_writes_fingerprint"]
        == report["baseline"]["after_writes_fingerprint"]
    )
    assert report["baseline"]["restored_db_integrity"] == "ok"
    assert report["indexed"]["restore_preserves_indexes"]
    assert report["baseline"]["restore_preserves_indexes"]
    assert not report["baseline"]["indexed"]
    assert report["indexed"]["indexed"]
    assert all(
        record["without_index"]["samples"] == 5
        and record["with_indexes"]["samples"] == 5
        and record["write_p95_overhead_x"] > 0
        for record in report["comparisons"].values()
    )


def test_backup_reads_committed_wal_but_not_uncommitted_changes(tmp_path):
    service = _service(tmp_path)
    source = service.data_file.with_suffix(".db")
    backup = tmp_path / "backup.db"
    with connect(service.data_file) as writer:
        writer.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("committed", "customers", _row("committed", "12/10/2026 12:00")),
        )
        create_staged_indexes(writer)
    with connect(source, exact_path=True) as writer:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("uncommitted", "customers", _row("uncommitted", "12/10/2026 13:00")),
        )
        copy_sqlite(source, backup)
        state = snapshot(backup)
        assert state["fingerprint"]["rows"] == 1
        assert state["staged_indexes_ready"]
        assert state["integrity_check"] == "ok"
        writer.rollback()
        # Fresh connection after rollback is still usable.
    with connect(backup, exact_path=True) as db:
        assert [row["id"] for row in db.execute("SELECT id FROM business_records")] == ["committed"]


def test_backup_refuses_overwrite_and_preserves_existing_copy(tmp_path):
    service = _service(tmp_path)
    source = service.data_file.with_suffix(".db")
    target = tmp_path / "copy.db"
    copy_sqlite(source, target)
    original = snapshot(target)
    with pytest.raises(FileExistsError):
        copy_sqlite(source, target)
    assert snapshot(target) == original


def test_index_rollback_does_not_erase_any_records_or_break_unicode(tmp_path):
    service = _service(tmp_path)
    with connect(service.data_file) as db:
        db.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("é-1", "customers", _row("é-1", "10/10/2026 12:00")),
        )
        db.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("é-2", "customers", _row("é-2", "11/10/2026 12:00")),
        )
        create_staged_indexes(db)
    path = service.data_file.with_suffix(".db")
    before = snapshot(path)
    ids_before = [row.id for row in service.search_page("customers", "MARÍLIA").items]
    with connect(path, exact_path=True) as db:
        drop_staged_indexes(db)
        assert not ready(db)
        drop_staged_indexes(db)  # idempotent cleanup
    after = snapshot(path)
    ids_after = [row.id for row in service.search_page("customers", "MARÍLIA").items]
    assert before["fingerprint"] == after["fingerprint"]
    assert ids_before == ids_after
    assert after["integrity_check"] == "ok"


def test_drop_indexes_is_atomic_when_second_drop_is_denied(tmp_path):
    service = _service(tmp_path)
    with connect(service.data_file) as db:
        create_staged_indexes(db)

        def deny_second(action, first, _second, _schema, _trigger):
            if action == sqlite3.SQLITE_DROP_INDEX and first == INVALID_INDEX:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        db.set_authorizer(deny_second)
        with pytest.raises(sqlite3.DatabaseError):
            drop_staged_indexes(db)
        db.set_authorizer(None)

    # Python/SQLite 3.10 can retain a denied cached prepared statement on
    # the authorizer connection after schema rollback. Reopen to verify
    # durable, process-visible atomic restoration rather than cached state.
    with connect(service.data_file) as fresh_db:
        assert ready(fresh_db)
        names = {
            row[0] for row in fresh_db.execute("SELECT name FROM sqlite_master WHERE type='index'")
        }
        assert {VALID_SORT_INDEX, INVALID_INDEX}.issubset(names)


def test_corrupt_backup_round_trip_preserves_payload_and_refuses_read(tmp_path):
    service = _service(tmp_path)
    source = service.data_file.with_suffix(".db")
    with connect(service.data_file) as db:
        create_staged_indexes(db)
        db.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            ("bad", "customers", "not-json"),
        )
    src = snapshot(source)
    assert src["invalid_rows"] == 1 and src["staged_indexes_ready"]
    backup = tmp_path / "corrupt-json-backup.db"
    restore = tmp_path / "restored-copy.db"
    copy_sqlite(source, backup)
    copy_sqlite(backup, restore)
    assert snapshot(restore) == src
    restored_service = BusinessRecordService(
        data_file=restore.with_suffix(".json"), settings=service.settings
    )
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        restored_service.search_page("customers")
    with connect(restore, exact_path=True) as db:
        db.execute(
            "UPDATE business_records SET payload=? WHERE id='bad'",
            (_row("bad", "12/10/2026 12:00"),),
        )
    assert restored_service.search_page("customers").items[0].id == "bad"


@pytest.mark.parametrize(
    "args",
    [
        ["--rows", "999"],
        ["--samples", "2"],
        ["--samples", "101"],
        ["--output", "C:\\nonisolated.json"],
    ],
)
def test_cli_rejects_unbounded_or_nonisolated_workloads(tmp_path, args):
    script = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_e74_write_restore.py"
    result = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=tmp_path,
        text=True,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode != 0


def test_fingerprint_tracks_payload_bytes_even_invalid_json(tmp_path):
    service = _service(tmp_path)
    with connect(service.data_file) as db:
        db.execute("INSERT INTO business_records VALUES ('r1', 'customers', 'invalid')")
        first = fingerprint(db)
        db.execute("UPDATE business_records SET payload='invalid-two' WHERE id='r1'")
        second = fingerprint(db)
    assert first["rows"] == second["rows"] == 1
    assert first["sha256"] != second["sha256"]
