"""E7.5: multi-process WAL, crash-recovery and consistent read snapshots."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.record_query_indexes import create_staged_indexes
from core.settings import Settings
from core.sqlite_store import connect
from scripts.benchmark_e75_multiprocess import rehearse


def _service(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    service = BusinessRecordService(settings=settings)
    with connect(service.data_file) as db:
        for identifier in ("one", "two"):
            db.execute(
                "INSERT INTO business_records VALUES (?, ?, ?)",
                (
                    identifier,
                    "customers",
                    json.dumps(
                        {
                            "id": identifier,
                            "module_id": "customers",
                            "title": "Marília",
                            "fields": {"status": "Ativo"},
                            "updated_at": "12/10/2026 12:00",
                        },
                        ensure_ascii=False,
                    ),
                ),
            )
        create_staged_indexes(db)
    return service


def test_preflight_and_page_use_same_wal_snapshot(tmp_path, monkeypatch):
    """Committed corruption between preflight and page is not silently hidden.

    The currently running reader must return its consistent *older* snapshot;
    the next reader must observe the newly committed malformed row and fail.
    """
    service = _service(tmp_path)
    from core import record_query_indexes

    original = record_query_indexes.require_valid_records
    calls = []

    def insert_after_preflight(connection, module_id):
        original(connection, module_id)
        if calls:
            return
        calls.append("one")
        with connect(service.data_file) as writer:
            writer.execute(
                "INSERT INTO business_records VALUES ('new_bad', 'customers', 'invalid-json')"
            )

    monkeypatch.setattr(record_query_indexes, "require_valid_records", insert_after_preflight)
    page = service.search_page("customers")
    assert {record.id for record in page.items} == {"one", "two"}
    assert calls == ["one"]
    with pytest.raises(sqlite3.OperationalError, match="malformed JSON"):
        service.search_page("customers")
    with connect(service.data_file) as db:
        db.execute("DELETE FROM business_records WHERE id='new_bad'")
    assert len(service.search_page("customers").items) == 2


def test_snapshot_preserves_schema_if_another_process_drops_indexes(tmp_path, monkeypatch):
    service = _service(tmp_path)
    from core import record_query_indexes

    original = record_query_indexes.require_valid_records

    def drop_after_preflight(connection, module_id):
        original(connection, module_id)
        # SQLite WAL allows a schema change after the reader takes its snapshot.
        from core.record_query_indexes import drop_staged_indexes

        with connect(service.data_file) as writer:
            drop_staged_indexes(writer)

    monkeypatch.setattr(record_query_indexes, "require_valid_records", drop_after_preflight)
    page = service.search_page("customers", limit=2)
    assert len(page.items) == 2
    assert len(service.search_page("customers", limit=2).items) == 2


def test_spawned_sqlite_writers_readers_crashes_and_rollback(tmp_path):
    report = rehearse(tmp_path / "multi", rows=1000, writers=2, readers=1, cycles=5)
    assert report["expected_additional_records"] == 6
    assert report["final_rows"] == 1006
    assert report["all_children_exit_zero"]
    assert report["index_install_drop_cycles"] == 3
    assert len(report["schema_operations_ms"]) == 6
    assert report["writer_losses_or_duplicates"] == 0
    assert report["backup_midflight_integrity"] == "ok"
    assert report["crashed_uncommitted_write_rolled_back"]
    assert report["crashed_index_savepoint_rolled_back"]
    assert report["data_unchanged_after_reinstall_rollback"]
    assert report["final_integrity_check"] == "ok"
    assert report["final_schema_legacy"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rows": 100000, "writers": 2, "readers": 1, "cycles": 5},
        {"rows": 1000, "writers": 0, "readers": 1, "cycles": 5},
        {"rows": 1000, "writers": 2, "readers": 0, "cycles": 5},
        {"rows": 1000, "writers": 2, "readers": 1, "cycles": 61},
    ],
)
def test_synthetic_rehearsal_has_fixed_limits(tmp_path, kwargs):
    with pytest.raises(ValueError):
        rehearse(tmp_path / "not-created", **kwargs)
    assert not (tmp_path / "not-created").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["--rows", "100000"],
        ["--writers", "5"],
        ["--readers", "0"],
        ["--cycles", "1"],
        ["--output", "C:\\external.json"],
    ],
)
def test_script_rejects_unbounded_jobs_and_nonproject_destinations(tmp_path, args):
    script = Path(__file__).resolve().parents[1] / "scripts/benchmark_e75_multiprocess.py"
    result = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode != 0
