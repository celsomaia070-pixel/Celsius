"""E7.3 opt-in safe-index benchmark on disposable SQLite databases only."""

from __future__ import annotations

import argparse
import json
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
from core.query_page import RECORD_ORDER_SQL, controlled_query  # noqa: E402
from core.record_query_indexes import (  # noqa: E402
    INVALID_INDEX,
    VALID_SORT_INDEX,
    create_staged_indexes,
    ready,
)
from core.settings import Settings  # noqa: E402
from core.sqlite_store import connect  # noqa: E402
from scripts.benchmark_e71_scale import _customer_rows, samples_for, seed  # noqa: E402


def _cases(service: BusinessRecordService, samples: int):
    operations = {
        "first": lambda: service.search_page("customers", limit=50),
        "second": lambda: service.search_page("customers", limit=50, offset=50),
        "status": lambda: service.search_page(
            "customers", limit=50, field_filters={"status": "Ativo"}
        ),
        "unicode_text": lambda: service.search_page("customers", "MARÍLIA", limit=50),
    }
    result = {}
    for name, operation in operations.items():
        stats, page = samples_for(operation, samples)
        result[name] = {
            "stats": stats,
            "ids": [item.id for item in page.items],
            "has_more": page.has_more,
        }
    return result


def measure(base: Path, rows: int, samples: int):
    if rows not in {1000, 10000, 100000} or not 5 <= samples <= 30:
        raise ValueError("Invalid synthetic benchmark size or samples.")
    settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
    service = BusinessRecordService(settings=settings)
    with connect(service.data_file) as db:
        seed(db, "INSERT INTO business_records VALUES (?, ?, ?)", _customer_rows(rows))
    baseline = _cases(service, samples)
    with connect(service.data_file) as db:
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        size_before = db.execute("PRAGMA page_count").fetchone()[0]
        start = time.perf_counter()
        create_staged_indexes(db)
        build_ms = round((time.perf_counter() - start) * 1000, 3)
        size_after = db.execute("PRAGMA page_count").fetchone()[0]
        assert ready(db)
        with controlled_query(db):
            valid_plan = [
                row["detail"]
                for row in db.execute(
                    "EXPLAIN QUERY PLAN SELECT payload FROM business_records "
                    "WHERE module_id=? AND json_valid(payload) "
                    "ORDER BY " + RECORD_ORDER_SQL + " LIMIT 51",
                    ("customers",),
                )
            ]
            invalid_plan = [
                row["detail"]
                for row in db.execute(
                    "EXPLAIN QUERY PLAN SELECT 1 FROM business_records "
                    "WHERE module_id=? AND NOT json_valid(payload) LIMIT 1",
                    ("customers",),
                )
            ]
    if not any(VALID_SORT_INDEX in line for line in valid_plan):
        raise RuntimeError("Sort index not used.")
    if not any(INVALID_INDEX in line for line in invalid_plan):
        raise RuntimeError("Invalid-row safety index not used.")
    after = _cases(service, samples)
    cases = {}
    for name in baseline:
        old, new = baseline[name], after[name]
        if (old["ids"], old["has_more"]) != (new["ids"], new["has_more"]):
            raise RuntimeError("Partial index changed page ordering or results.")
        cases[name] = {
            "p95_before_ms": old["stats"]["p95_ms"],
            "p95_after_ms": new["stats"]["p95_ms"],
            "p50_before_ms": old["stats"]["p50_ms"],
            "p50_after_ms": new["stats"]["p50_ms"],
            "speedup_p95_x": round(old["stats"]["p95_ms"] / max(0.001, new["stats"]["p95_ms"]), 2),
            "identical_page_and_cursor": True,
        }
    with connect(service.data_file) as db:
        db.execute(
            "INSERT INTO business_records VALUES ('synthetic-bad', 'customers', 'broken-json')"
        )
    corruption_detected = False
    try:
        service.search_page("customers")
    except sqlite3.OperationalError as exc:
        corruption_detected = "malformed JSON" in str(exc)
    if not corruption_detected:
        raise RuntimeError("Corrupt row was silently hidden.")
    with connect(service.data_file) as db:
        db.execute("DELETE FROM business_records WHERE id='synthetic-bad'")
    assert service.search_page("customers", limit=1).items
    return {
        "rows": rows,
        "samples": samples,
        "scope": "disposable_synthetic_sqlite_only",
        "auto_activation": False,
        "index_build_ms": build_ms,
        "db_growth_estimated_bytes": (size_after - size_before) * page_size,
        "valid_plan": valid_plan,
        "invalid_plan": invalid_plan,
        "cases": cases,
        "invalid_json_writable_and_read_refused": corruption_detected,
        "limitations": [
            "No real database or active server was modified.",
            "Uses synthetic warm-cache records; not production SLA.",
            "Does not validate long-term migration, backup/restore, or write throughput.",
            "Explicit rollout requires operational approval and rollback testing.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, choices=(1000, 10000, 100000), default=100000)
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument(
        "--output", type=Path, default=ROOT / ".tmp/enterprise-plan/E73-safe-index.json"
    )
    args = parser.parse_args()
    if not 5 <= args.samples <= 30:
        parser.error("Samples must be 5..30.")
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix != ".json":
        parser.error("Output must be a JSON file in the project .tmp.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="e73-staged-", dir=ROOT / ".tmp") as scratch:
        result = measure(Path(scratch), args.rows, args.samples)
    atomic_write_json(output, result)
    print(
        json.dumps(
            {
                "rows": result["rows"],
                "p95_speedups": {
                    name: entry["speedup_p95_x"] for name, entry in result["cases"].items()
                },
                "invalid_json_writable_and_read_refused": result[
                    "invalid_json_writable_and_read_refused"
                ],
                "report": str(output),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
