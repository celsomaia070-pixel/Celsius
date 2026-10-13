"""E7.2 - compare legacy business-record ordering with an exact-expression index.

All databases are transient and synthetic. No production schema migration is
performed by this script, no network access, no GGUF or contact delivery.

Usage: python scripts/benchmark_e72_indexes.py --rows 100000 --samples 12
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.business_records import BusinessRecordService  # noqa: E402
from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.query_page import RECORD_ORDER_SQL, RECORD_SORT_EXPRESSION  # noqa: E402
from core.settings import Settings  # noqa: E402
from core.sqlite_store import connect  # noqa: E402
from core.suppliers import SupplierService  # noqa: E402
from scripts.benchmark_e71_scale import (  # noqa: E402
    _customer_rows,
    _supplier_rows,
    samples_for,
    seed,
)

INDEX_NAME = "business_records_module_date_e72"
INDEX_SQL = (
    "CREATE INDEX IF NOT EXISTS "
    + INDEX_NAME
    + " ON business_records(module_id, "
    + RECORD_SORT_EXPRESSION
    + " DESC)"
)
EXPLAIN_SQL = (
    "EXPLAIN QUERY PLAN SELECT payload FROM business_records WHERE module_id=? "
    "ORDER BY " + RECORD_ORDER_SQL + " LIMIT 51 OFFSET 0"
)


def _run_customer_cases(records: BusinessRecordService, count: int) -> tuple[dict, dict]:
    cases = {
        "first": lambda: records.search_page("customers", limit=50),
        "second": lambda: records.search_page("customers", limit=50, offset=50),
        "filtered": lambda: records.search_page(
            "customers", limit=50, field_filters={"status": "Ativo"}
        ),
        "text": lambda: records.search_page("customers", "MARÍLIA", limit=50),
    }
    metrics, identity = {}, {}
    for name, operation in cases.items():
        stats, result = samples_for(operation, count)
        metrics[name] = stats
        identity[name] = {
            "ids": [item.id for item in result.items],
            "has_more": result.has_more,
        }
    return metrics, identity


def _plan(records: BusinessRecordService):
    with connect(records.data_file) as connection:
        return [
            str(row["detail"]) for row in connection.execute(EXPLAIN_SQL, ("customers",)).fetchall()
        ]


def _measure_candidate_supplier_collation() -> dict:
    """Demonstrate why built-in NOCASE cannot replace Python Unicode lower."""
    import sqlite3

    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE suppliers (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
        for identifier, name in (
            ("first", "éclair"),
            ("second", "Éclair"),
            ("third", "Zebra"),
            ("fourth", "Algodão"),
        ):
            db.execute(
                "INSERT INTO suppliers VALUES (?, ?)",
                (identifier, json.dumps({"nome": name}, ensure_ascii=False)),
            )
        db.create_function(
            "celsius_lower",
            1,
            lambda value: value.lower() if isinstance(value, str) else "",
            deterministic=True,
        )
        expected = [
            row[0]
            for row in db.execute(
                "SELECT id FROM suppliers ORDER BY "
                "celsius_lower(json_extract(payload, '$.nome')), rowid ASC"
            )
        ]
        candidate = [
            row[0]
            for row in db.execute(
                "SELECT id FROM suppliers ORDER BY "
                "json_extract(payload, '$.nome') COLLATE NOCASE, rowid ASC"
            )
        ]
    return {
        "strategy": "sqlite_builtin_nocase_expression_index",
        "adopted": False,
        "unicode_order_match": expected == candidate,
        "mismatch_requires_preserving_celsius_lower": expected != candidate,
    }


def run_comparison(base: Path, *, rows: int = 100000, samples: int = 12) -> dict:
    if rows not in {1000, 10000, 100000} or not 5 <= samples <= 30:
        raise ValueError("Use 1k, 10k or 100k rows and 5..30 samples.")
    settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
    records = BusinessRecordService(settings=settings)
    suppliers = SupplierService(settings=settings)
    started = time.perf_counter()
    with connect(records.data_file) as connection:
        seed(
            connection,
            "INSERT INTO business_records VALUES (?, ?, ?)",
            _customer_rows(rows),
        )
    with connect(suppliers.data_file) as connection:
        seed(
            connection,
            "INSERT INTO suppliers VALUES (?, ?)",
            _supplier_rows(rows),
        )
    setup_seconds = round(time.perf_counter() - started, 3)

    with connect(records.data_file) as connection:
        connection.execute("DROP INDEX IF EXISTS " + INDEX_NAME)

    before_plan = _plan(records)
    baseline_stats, baseline_pages = _run_customer_cases(records, samples)

    with connect(records.data_file) as connection:
        page_size = connection.execute("PRAGMA page_size").fetchone()[0]
        pages_before = connection.execute("PRAGMA page_count").fetchone()[0]
        started = time.perf_counter()
        connection.execute(INDEX_SQL)
        index_create_ms = round((time.perf_counter() - started) * 1000, 3)
        pages_after = connection.execute("PRAGMA page_count").fetchone()[0]
        additional_file_bytes_estimate = max(0, pages_after - pages_before) * page_size

    after_plan = _plan(records)
    indexed_stats, indexed_pages = _run_customer_cases(records, samples)
    if baseline_pages != indexed_pages:
        raise AssertionError("Indexed query changed order, count or page boundaries.")
    if not any(INDEX_NAME in step for step in after_plan):
        raise AssertionError("SQLite query planner did not use the intended index.")
    if any("USE TEMP B-TREE FOR ORDER BY" in step for step in after_plan):
        raise AssertionError("Indexed query still requires the old temporary sort.")

    supplier_strategy = _measure_candidate_supplier_collation()
    if supplier_strategy["unicode_order_match"]:
        raise AssertionError("Unicode mismatch fixture did not distinguish NOCASE.")

    comparisons = {}
    for name in baseline_stats:
        previous, optimized = baseline_stats[name], indexed_stats[name]
        comparisons[name] = {
            "before": previous,
            "after": optimized,
            "p95_speedup_x": round(previous["p95_ms"] / optimized["p95_ms"], 2),
            "result_ids_unchanged": True,
        }
    return {
        "scope": "temporary_synthetic_sqlite_no_live_data",
        "rows_per_module": rows,
        "samples": samples,
        "setup_seconds": setup_seconds,
        "customer_index_creation_ms": index_create_ms,
        "additional_db_file_bytes_estimate": additional_file_bytes_estimate,
        "query_plan_before": before_plan,
        "query_plan_after": after_plan,
        "comparisons": comparisons,
        "supplier_candidate": supplier_strategy,
        "limitations": [
            "p95 uses nearest rank over few synthetic local samples",
            "no inference, VRAM, user interface, cold-cache, production data, or live network",
            "customer index rebuild adds disk and write overhead; no SLA implied",
            "supplier NOCASE index rejected because it changes Unicode ordering",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=100000, choices=(1000, 10000, 100000))
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument(
        "--output", type=Path, default=ROOT / ".tmp/enterprise-plan/E72-index-comparison.json"
    )
    args = parser.parse_args()
    if not 5 <= args.samples <= 30:
        parser.error("Use 5..30 samples.")
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix != ".json":
        parser.error("Output must be .json inside the project .tmp.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="e72-index-", dir=ROOT / ".tmp") as scratch:
        result = run_comparison(Path(scratch), rows=args.rows, samples=args.samples)
    atomic_write_json(output, result)
    print(
        json.dumps(
            {
                "rows": result["rows_per_module"],
                "speedups_p95_x": {
                    name: values["p95_speedup_x"] for name, values in result["comparisons"].items()
                },
                "additional_db_file_bytes_estimate": result["additional_db_file_bytes_estimate"],
                "supplier_nocase_rejected": result["supplier_candidate"][
                    "mismatch_requires_preserving_celsius_lower"
                ],
                "output": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
