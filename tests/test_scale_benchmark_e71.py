"""E7.1 synthetic scaling harness guards and bounded pagination.

No real databases, hardware-specific latency thresholds or external channels.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.benchmark_e71_scale import (
    _customer_rows,
    _supplier_rows,
    percentile,
    run_tier,
    samples_for,
)


def test_percentile_uses_nearest_rank_and_does_not_invent_precision():
    assert percentile([9, 1, 4, 2, 5], 0.95) == 9
    assert percentile([9, 1, 4, 2, 5], 0.50) == 4
    assert percentile([0.1, 0.2, 0.3, 0.4, 0.5], 0.95) == 0.5


def test_sampling_keeps_warmup_out_of_metrics():
    called = []

    def operation():
        called.append(len(called))
        return len(called)

    stats, result = samples_for(operation, 5)
    assert result == 6 and len(called) == 6
    assert stats["samples"] == 5
    assert 0 <= stats["p50_ms"] <= stats["p95_ms"] <= stats["max_ms"]


def test_dataset_is_synthetic_and_seed_generator_is_bounded():
    customers = list(_customer_rows(3))
    suppliers = list(_supplier_rows(3))
    assert len(customers) == len(suppliers) == 3
    assert all(record[0].startswith("c") and record[1] == "customers" for record in customers)
    assert all(record[0].startswith("s") for record in suppliers)
    assert "senha" not in str(customers + suppliers).lower()
    assert "@" not in str(customers + suppliers)


def test_scale_tier_correctness_latency_and_concurrent_reads(tmp_path):
    report = run_tier(tmp_path / "isolated", 1000, 5)
    assert report["rows_per_module"] == 1000
    assert report["correctness"] == "row_count_and_bounded_page_verified"
    assert report["page_limit"] == 50
    assert report["parallel_read_calls"] == 16
    assert report["parallel_workers"] == 4
    assert report["parallel_read_throughput_per_s"] > 0
    assert report["python_allocation_peak_bytes_first_page"] > 0
    snapshots = report["process_rss_snapshots_bytes"]
    assert set(snapshots) == {"before", "after_seed", "after_queries"}
    assert all(value is None or value > 0 for value in snapshots.values())
    assert report["sqlite_native_ram_not_measured"]
    assert report["os_process_peak_rss_not_measured"]
    assert report["vram_not_measured_no_gguf"]
    assert all(metrics["samples"] == 5 for metrics in report["cases"].values())
    assert all(metrics["p95_ms"] is not None for metrics in report["cases"].values())


@pytest.mark.parametrize(
    "args",
    [
        ["--rows", "999"],
        ["--rows", "1000", "1000"],
        ["--samples", "4"],
        ["--output", "C:\\outside-production.json"],
    ],
)
def test_cli_rejects_unsafe_or_invalid_benchmark_parameters(tmp_path, args):
    script = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_e71_scale.py"
    proc = subprocess.run(
        [sys.executable, str(script), *args],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert proc.returncode != 0
