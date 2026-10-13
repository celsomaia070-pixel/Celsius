"""E7.1: bounded synthetic customer/supplier page-load benchmark.

Run: python scripts/benchmark_e71_scale.py --rows 1000 10000 100000 --samples 7
Never opens live databases, does not load GGUF or send network messages.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.business_records import BusinessRecordService  # noqa: E402
from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.settings import Settings  # noqa: E402
from core.sqlite_store import connect  # noqa: E402
from core.suppliers import SupplierService  # noqa: E402


def percentile(values: list[float], proportion: float) -> float:
    ordered = sorted(values)
    return round(ordered[max(0, math.ceil(proportion * len(ordered)) - 1)], 3)


def samples_for(operation, count: int) -> tuple[dict, object]:
    # Do not include database initialization or seed time in search latency.
    operation()
    elapsed = []
    last = None
    for _ in range(count):
        start = time.perf_counter()
        last = operation()
        elapsed.append((time.perf_counter() - start) * 1000)
    return {
        "p50_ms": round(statistics.median(elapsed), 3),
        "p95_ms": percentile(elapsed, 0.95) if count >= 5 else None,
        "max_ms": round(max(elapsed), 3),
        "samples": count,
    }, last


def _customer_rows(rows: int):
    for i in range(rows):
        payload = {
            "id": f"c{i:06d}",
            "module_id": "customers",
            "title": f"Cliente sintético {i:06d}",
            "fields": {
                "status": "Ativo" if i % 2 else "Inativo",
                "contato": "Marília" if i % 100 == 1 else "Sintético",
            },
            "created_at": "12/10/2026 12:00",
            "updated_at": "12/10/2026 12:00",
        }
        yield payload["id"], "customers", json.dumps(payload, ensure_ascii=False)


def _supplier_rows(rows: int):
    for i in range(rows):
        payload = {
            "id": f"s{i:06d}",
            "nome": f"Fornecedor sintético {i:06d}",
            "status": "Ativo" if i % 2 else "Inativo",
            "categoria": "Marília" if i % 100 == 1 else "Sintético",
            "created_at": "12/10/2026 12:00",
            "updated_at": "12/10/2026 12:00",
        }
        yield payload["id"], json.dumps(payload, ensure_ascii=False)


def seed(connection, statement: str, values, *, batch_size: int = 1000):
    batch = []
    for value in values:
        batch.append(value)
        if len(batch) == batch_size:
            connection.executemany(statement, batch)
            batch.clear()
    if batch:
        connection.executemany(statement, batch)


def run_tier(base: Path, rows: int, samples: int) -> dict:
    try:
        import psutil
    except ImportError:
        process = None
    else:
        process = psutil.Process()

    def rss():
        return process.memory_info().rss if process is not None else None

    rss_before = rss()
    settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
    records = BusinessRecordService(settings=settings)
    suppliers = SupplierService(settings=settings)
    start = time.perf_counter()
    with connect(records.data_file) as db:
        seed(db, "INSERT INTO business_records VALUES (?, ?, ?)", _customer_rows(rows))
    with connect(suppliers.data_file) as db:
        seed(db, "INSERT INTO suppliers VALUES (?, ?)", _supplier_rows(rows))
    setup_seconds = round(time.perf_counter() - start, 2)
    rss_after_seed = rss()

    with connect(records.data_file) as db:
        assert (
            db.execute(
                "SELECT COUNT(*) FROM business_records WHERE module_id='customers'"
            ).fetchone()[0]
            == rows
        )
    with connect(suppliers.data_file) as db:
        assert db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == rows

    operations = {
        "customers_first": lambda: records.search_page("customers", limit=50),
        "customers_second": lambda: records.search_page("customers", limit=50, offset=50),
        "customers_filtered": lambda: records.search_page(
            "customers", field_filters={"status": "Ativo"}, limit=50
        ),
        "customers_text": lambda: records.search_page("customers", "MARÍLIA", limit=50),
        "suppliers_first": lambda: suppliers.search_page(limit=50),
        "suppliers_second": lambda: suppliers.search_page(limit=50, offset=50),
        "suppliers_filtered": lambda: suppliers.search_page(status="Ativo", limit=50),
        "suppliers_text": lambda: suppliers.search_page("MARÍLIA", limit=50),
    }
    cases = {}
    for name, operation in operations.items():
        timing, result = samples_for(operation, samples)
        assert len(result.items) == (min(50, rows // 100) if name.endswith("_text") else 50)
        assert len({entry.id for entry in result.items}) == len(result.items)
        if name.endswith("_filtered"):
            assert all(
                (entry.fields["status"] if name.startswith("customers") else entry.status)
                == "Ativo"
                for entry in result.items
            )
        if name.endswith("_text"):
            assert all(
                ("Marília" in entry.fields["contato"])
                if name.startswith("customers")
                else ("Marília" in entry.categoria)
                for entry in result.items
            )
        cases[name] = timing

    # Python allocations only; SQLite native heap, RAM/VRAM and OS cache not included.
    tracemalloc.start()
    try:
        operations["customers_first"]()
        peak_bytes = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()

    # Four independent read clients use existing service locks/policy and SQLite.
    queries = [operations["customers_first"], operations["suppliers_first"]] * 8
    start = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        concurrency_results = list(pool.map(lambda op: op(), queries))
    concurrent_seconds = time.perf_counter() - start
    assert all(len(page.items) == 50 for page in concurrency_results)
    rss_after_queries = rss()
    return {
        "rows_per_module": rows,
        "process_rss_snapshots_bytes": {
            "before": rss_before,
            "after_seed": rss_after_seed,
            "after_queries": rss_after_queries,
        },
        "seed_seconds": setup_seconds,
        "page_limit": 50,
        "cases": cases,
        "parallel_read_calls": len(queries),
        "parallel_workers": 4,
        "parallel_read_total_ms": round(concurrent_seconds * 1000, 3),
        "parallel_read_throughput_per_s": round(len(queries) / concurrent_seconds, 2),
        "python_allocation_peak_bytes_first_page": peak_bytes,
        "sqlite_native_ram_not_measured": True,
        "os_process_peak_rss_not_measured": True,
        "vram_not_measured_no_gguf": True,
        "correctness": "row_count_and_bounded_page_verified",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, nargs="+", default=[1000, 10000, 100000])
    parser.add_argument("--samples", type=int, default=7)
    parser.add_argument(
        "--output", type=Path, default=ROOT / ".tmp/enterprise-plan/E71-scale-20261012.json"
    )
    args = parser.parse_args()
    if not 5 <= args.samples <= 30:
        parser.error("Use 5..30 samples for p95.")
    if (
        not args.rows
        or len(set(args.rows)) != len(args.rows)
        or any(row not in (1000, 10000, 100000) for row in args.rows)
    ):
        parser.error("Allowed synthetic tiers: 1000, 10000, 100000, without repetition.")
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix != ".json":
        parser.error("Output must be a JSON file in the project .tmp directory.")
    output.parent.mkdir(parents=True, exist_ok=True)
    report = {
        "scope": "synthetic_only_no_personal_records_no_llm_no_whatsapp",
        "not_a_production_sla": True,
        "p95_method": "nearest_rank; 5+ samples, exploratory not SLA",
        "memory_method": "optional_psutil_process_rss_snapshots_not_peak_and_tracemalloc_python",
        "tiers": [],
    }
    with tempfile.TemporaryDirectory(prefix="celsius-e71-", dir=ROOT / ".tmp") as directory:
        for rows in args.rows:
            tier = run_tier(Path(directory) / str(rows), rows, args.samples)
            report["tiers"].append(tier)
            print(
                json.dumps(
                    {
                        "rows": rows,
                        "customers_p95_ms": tier["cases"]["customers_first"]["p95_ms"],
                        "suppliers_p95_ms": tier["cases"]["suppliers_first"]["p95_ms"],
                    },
                    ensure_ascii=False,
                ),
                flush=True,
            )
    atomic_write_json(output, report)
    print(f"Report saved: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
