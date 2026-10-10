"""Compara consultas empresariais em base sintética isolada, sem modelo/canais reais."""

import argparse
import json
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.business_records import BusinessRecordService
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.settings import Settings
from core.sqlite_store import connect
from core.suppliers import SupplierService


def run_benchmark(root: Path, *, rows: int = 10000, samples: int = 3):
    if not 10 <= rows <= 100000 or not 1 <= samples <= 10:
        raise ValueError("Use 10..100000 registros e 1..10 amostras.")
    temporary_root = validate_managed_path(root / ".tmp", data_root=root)
    temporary_root.mkdir(parents=True, exist_ok=True)
    report = {
        "scope": "synthetic_sql_services_no_llm_or_live_transport",
        "rows_per_module": rows,
        "samples_per_case": samples,
        "page_size": 50,
        "not_a_sla": True,
        "cases": {},
    }
    with tempfile.TemporaryDirectory(prefix="celsius-pages-", dir=temporary_root) as directory:
        settings = Settings(_env_file=None, base_dir=root, data_dir=Path(directory))
        records = BusinessRecordService(settings=settings)
        suppliers = SupplierService(settings=settings)
        timestamp = "09/10/2026 23:00"
        with connect(records.data_file) as connection:
            connection.executemany(
                "INSERT INTO business_records VALUES (?, ?, ?)",
                (
                    (
                        f"c{i:06}",
                        "customers",
                        json.dumps(
                            {
                                "id": f"c{i:06}",
                                "module_id": "customers",
                                "title": f"Cliente {i:06}",
                                "fields": {
                                    "status": "Ativo" if i % 2 else "Inativo",
                                    "contato": "Marília" if i % 100 == 1 else "Sintético",
                                },
                                "created_at": timestamp,
                                "updated_at": timestamp,
                            },
                            ensure_ascii=False,
                        ),
                    )
                    for i in range(rows)
                ),
            )
        with connect(suppliers.data_file) as connection:
            connection.executemany(
                "INSERT INTO suppliers VALUES (?, ?)",
                (
                    (
                        f"s{i:06}",
                        json.dumps(
                            {
                                "id": f"s{i:06}",
                                "nome": f"Fornecedor {i:06}",
                                "status": "Ativo" if i % 2 else "Inativo",
                                "categoria": "Marília" if i % 100 == 1 else "Sintético",
                                "created_at": timestamp,
                                "updated_at": timestamp,
                            },
                            ensure_ascii=False,
                        ),
                    )
                    for i in range(rows)
                ),
            )
        for kind, store in (("customers", records), ("suppliers", suppliers)):
            for case, term, status in (
                ("first_page", "", ""),
                ("text", "MARÍLIA", ""),
                ("status_page", "", "Ativo"),
            ):

                def legacy(store=store, kind=kind, term=term, status=status):
                    items = (
                        store.search("customers", term)
                        if kind == "customers"
                        else store.search(term)
                    )
                    if status:
                        items = [
                            item
                            for item in items
                            if (item.fields.get("status") if kind == "customers" else item.status)
                            == status
                        ]
                    return [item.id for item in items[:50]]

                def paged(store=store, kind=kind, term=term, status=status):
                    page = (
                        store.search_page("customers", term, field_filters={"status": status})
                        if kind == "customers"
                        else store.search_page(term, status=status)
                    )
                    return [item.id for item in page.items]

                assert legacy() == paged(), (kind, case)
                measurements = {"legacy": [], "paged": []}
                for _ in range(samples):
                    for name, operation in (("legacy", legacy), ("paged", paged)):
                        start = time.perf_counter()
                        result = operation()
                        measurements[name].append((time.perf_counter() - start) * 1000)
                peaks = {}
                # Medir alocação Python separadamente: tracemalloc distorce a duração.
                for name, operation in (("legacy", legacy), ("paged", paged)):
                    tracemalloc.start()
                    try:
                        operation()
                        peaks[name] = tracemalloc.get_traced_memory()[1]
                    finally:
                        tracemalloc.stop()
                report["cases"][kind + "_" + case] = {
                    "ids_match": True,
                    "result_count": len(result),
                    "duration_ms": measurements,
                    "median_ms": {
                        key: statistics.median(values) for key, values in measurements.items()
                    },
                    "python_peak_bytes": peaks,
                    "sqlite_native_memory_not_measured": True,
                }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=10000)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(args.output.resolve(), data_root=root / ".tmp")
    if output.suffix != ".json":
        raise ValueError("A saída deve ser JSON no diretório .tmp do projeto.")
    report = run_benchmark(root, rows=args.rows, samples=args.samples)
    atomic_write_json(output, report)
    print(json.dumps({key: value["median_ms"] for key, value in report["cases"].items()}))


if __name__ == "__main__":
    main()
