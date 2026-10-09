"""Compara movimentações sintéticas com cópia anterior recuperável; não acessa estoque real."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import math
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_snapshot(directory: Path):
    from core.file_security import validate_path

    loaded = {}
    for component in ("sqlite_store", "inventory"):
        path = validate_path(directory / "core" / f"{component}.py")
        name = f"_inventory_baseline_{component}"
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        loaded[component] = module
    previous = loaded["inventory"]
    # A referência usa seus próprios helpers/schema; não adicionar triggers novos ao caso antigo.
    for name in ("connect", "db_path_for", "init_schema", "migrate_inventory_json", "row_to_dict"):
        setattr(previous, name, getattr(loaded["sqlite_store"], name))
    return previous


def measure(module, path: Path, rows: int, samples: int) -> dict:
    with module.connect(path) as conn:
        module.init_schema(conn)
        conn.executemany(
            "INSERT INTO inventory_items "
            "(id, nome, categoria, quantidade, estoque_min, estoque_max) VALUES (?, ?, ?, ?, ?, ?)",
            [(f"item-{i}", "Peça sintética", "Teste", 300, 1, 500) for i in range(rows)],
        )
        conn.executemany(
            "INSERT INTO inventory_movements VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (f"move-{i}", "item-0", "Peça sintética", "entrada", 1, i, i + 1, "synthetic")
                for i in range(300)
            ],
        )
    started = time.perf_counter()
    service = module.InventoryService(data_file=path)
    load_ms = (time.perf_counter() - started) * 1000
    timings = []
    for _ in range(samples):
        started = time.perf_counter()
        movement = service.entrada("item-0", 1)
        assert movement is not None
        timings.append((time.perf_counter() - started) * 1000)
    with module.connect(path) as conn:
        quantity = conn.execute(
            "SELECT quantidade FROM inventory_items WHERE id='item-0'"
        ).fetchone()[0]
        history = conn.execute("SELECT COUNT(*) FROM inventory_movements").fetchone()[0]
        count = conn.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0]
    assert quantity == 300 + samples and count == rows
    return {
        "samples": samples,
        "rows": rows,
        "initial_load_ms": round(load_ms, 3),
        "median_write_ms": round(statistics.median(timings), 3),
        "p95_write_ms": round(sorted(timings)[math.ceil(0.95 * samples) - 1], 3),
        "max_write_ms": round(max(timings), 3),
        "history_rows": history,
        "expected_history_rows": 300 + samples,
        "balance_verified": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before-snapshot", required=True)
    parser.add_argument("--samples", type=int, default=30)
    parser.add_argument("--output", default="data/enterprise_baselines/inventory-write.json")
    args = parser.parse_args()
    if not 1 <= args.samples <= 100:
        parser.error("samples: 1–100")
    import core.inventory as current
    from core.file_security import restrict_private_directory, validate_managed_path, validate_path
    from core.json_persistence import atomic_write_json

    snapshot = validate_managed_path(
        ROOT / args.before_snapshot, data_root=ROOT / ".tmp/enterprise-plan"
    )
    output = validate_managed_path(ROOT / args.output, data_root=ROOT / "data/enterprise_baselines")
    scratch = validate_managed_path(ROOT / "data/enterprise_baselines", data_root=ROOT)
    restrict_private_directory(scratch)
    previous = load_snapshot(snapshot)
    hashes = {}
    for label, directory in (("before", snapshot), ("after", ROOT)):
        hashes[label] = {
            component: hashlib.sha256(
                validate_path(directory / "core" / f"{component}.py").read_bytes()
            ).hexdigest()
            for component in ("inventory", "sqlite_store")
        }
    report = {
        "scope": "synthetic_direct_service_no_llm_no_live_data",
        "source_hashes": hashes,
        "cases": {},
    }
    with tempfile.TemporaryDirectory(prefix="stock-", dir=scratch) as directory:
        local = Path(directory)
        for rows in (1000, 10000):
            report["cases"][str(rows)] = {
                "before": measure(previous, local / f"before-{rows}.json", rows, args.samples),
                "after": measure(current, local / f"after-{rows}.json", rows, args.samples),
            }
    atomic_write_json(output, report)
    print(f"Comparação salva em {output.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
