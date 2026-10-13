"""E7.2 index candidates are benchmarked on synthetic DBs, not installed on live DBs."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.query_page import RECORD_ORDER_SQL
from core.settings import Settings
from core.sqlite_store import connect
from scripts.benchmark_e72_indexes import (
    INDEX_NAME,
    INDEX_SQL,
    _measure_candidate_supplier_collation,
    run_comparison,
)


def test_experiment_reports_same_ids_and_an_optimized_query_plan(tmp_path):
    report = run_comparison(tmp_path / "synthetic", rows=1000, samples=5)
    assert report["scope"] == "temporary_synthetic_sqlite_no_live_data"
    assert report["rows_per_module"] == 1000
    assert report["customer_index_creation_ms"] >= 0
    assert report["additional_db_file_bytes_estimate"] >= 0
    assert all(result["result_ids_unchanged"] for result in report["comparisons"].values())
    assert all(result["p95_speedup_x"] > 0 for result in report["comparisons"].values())
    assert any("USE TEMP B-TREE FOR ORDER BY" in line for line in report["query_plan_before"])
    assert any(INDEX_NAME in line for line in report["query_plan_after"])
    assert not any("USE TEMP B-TREE FOR ORDER BY" in line for line in report["query_plan_after"])


def test_unicode_collation_shortcut_rejected():
    alternative = _measure_candidate_supplier_collation()
    assert alternative["adopted"] is False
    assert alternative["unicode_order_match"] is False
    assert alternative["mismatch_requires_preserving_celsius_lower"] is True


def test_production_schema_does_not_install_experimental_index(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    service = BusinessRecordService(settings=settings)
    with connect(service.data_file) as db:
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='index'")}
    assert INDEX_NAME not in names


def test_legacy_invalid_json_update_still_allowed_to_fail_on_read(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    service = BusinessRecordService(settings=settings)
    record = {
        "id": "fake-1",
        "module_id": "customers",
        "title": "Synthetic",
        "updated_at": "12/10/2026 12:00",
        "created_at": "12/10/2026 12:00",
        "fields": {"status": "Ativo"},
    }
    with connect(service.data_file) as db:
        db.execute(
            "INSERT INTO business_records VALUES (?, ?, ?)",
            (record["id"], "customers", json.dumps(record)),
        )
    with connect(service.data_file) as db:
        db.execute("UPDATE business_records SET payload=? WHERE id=?", ("invalid-json", "fake-1"))
    with pytest.raises(sqlite3.OperationalError):
        service.search_page("customers")
    with connect(service.data_file) as db:
        db.execute(
            "UPDATE business_records SET payload=? WHERE id=?", (json.dumps(record), "fake-1")
        )

    # The tempting expression index would change this existing write contract.
    with connect(service.data_file) as db:
        db.execute(INDEX_SQL)
    with (
        connect(service.data_file) as db,
        pytest.raises(sqlite3.OperationalError, match="malformed JSON"),
    ):
        db.execute(
            "UPDATE business_records SET payload=? WHERE id=?",
            ("invalid-json", "fake-1"),
        )


@pytest.mark.parametrize(
    "args",
    [
        ["--rows", "999"],
        ["--samples", "2"],
        ["--output", "C:\\external-file.json"],
    ],
)
def test_cli_refuses_unsafe_benchmarks(tmp_path, args):
    script = Path(__file__).resolve().parents[1] / "scripts/benchmark_e72_indexes.py"
    result = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert result.returncode != 0


def test_existing_sql_order_expression_is_preserved():
    assert RECORD_ORDER_SQL.endswith(" DESC, rowid ASC")
    assert "julianday(CASE WHEN" in RECORD_ORDER_SQL
