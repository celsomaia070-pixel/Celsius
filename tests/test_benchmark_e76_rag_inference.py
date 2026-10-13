"""E7.6 reproducible measurement gates without loading real GGUF in CI."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from scripts.benchmark_e76_inference import run as measure_real
from scripts.benchmark_e76_inference import summarize
from scripts.benchmark_e76_rag import (
    SyntheticEncoder,
    SyntheticReranker,
    percentiles,
    run,
)

ROOT = Path(__file__).resolve().parents[1]


def test_synthetic_embeddings_are_stable_distinct_and_dont_load_models():
    encoder = SyntheticEncoder()
    first = encoder.encode(["celsiotag0001", "celsiotag0127", "celsiotag0511"])
    second = encoder.encode(["celsiotag0001", "celsiotag0127", "celsiotag0511"])
    assert first.shape == (3, 1024)
    np.testing.assert_array_equal(first, second)
    assert all(np.linalg.norm(v) == 1 for v in first)
    assert not np.array_equal(first[0], first[1])
    assert not np.array_equal(first[1], first[2])


def test_synthetic_reranker_only_scores_matching_marker():
    scores = SyntheticReranker().predict(
        [
            ("celsiotag0003", "registro celsiotag0003"),
            ("celsiotag0003", "registro celsiotag0030"),
        ]
    )
    assert scores.tolist() == [5.0, -5.0]


def test_percentiles_and_empty_samples_are_explicit():
    assert percentiles([5, 1, 2, 3, 4]) == {
        "p50_ms": 3,
        "p95_ms": 5,
        "max_ms": 5,
        "samples": 5,
    }
    with pytest.raises(ValueError):
        percentiles([])
    assert summarize([]) == {"samples": 0, "p50_ms": None, "p95_ms": None}


@pytest.mark.parametrize(
    ("rows", "samples"),
    [(31, 5), (64, 5), (513, 5), (32, 4), (32, 21)],
)
def test_rag_rejects_unbounded_sizes_before_importing_ml(tmp_path, rows, samples):
    with pytest.raises(ValueError):
        run(tmp_path / "forbidden", rows=rows, samples=samples)
    assert not (tmp_path / "forbidden").exists()


def test_real_model_requires_valid_explicit_mode_and_small_budget():
    for options in (
        {"mode": "invalid"},
        {"mode": "cpu", "samples": 0},
        {"mode": "cpu", "samples": 4},
        {"mode": "gpu", "max_tokens": 128},
        {"mode": "cpu", "context": 8192},
    ):
        with pytest.raises(ValueError):
            measure_real(**options)


def test_real_model_cli_defaults_to_no_load():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "benchmark_e76_inference.py")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0
    assert "No model loaded" in result.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["--real-model"],
        ["--real-model", "--mode", "cpu", "--samples", "10"],
        ["--real-model", "--mode", "gpu", "--context", "8192"],
        ["--real-model", "--mode", "cpu", "--output", "C:\\outside.json"],
    ],
)
def test_model_cli_rejects_unsafe_options_without_loading_model(args):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "benchmark_e76_inference.py"), *args],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0


def test_rag_real_pipeline_with_fake_networks_stays_isolated(tmp_path):
    with (
        patch(
            "ai.rag.create_sentence_transformer",
            side_effect=AssertionError("network/embedding model forbidden"),
        ),
        patch(
            "ai.rag.CrossEncoder",
            side_effect=AssertionError("reranker model forbidden"),
        ),
    ):
        report = run(tmp_path / "rag", rows=32, samples=5)
    assert report["scope"] == "real_rag_pipeline_synthetic_embeddings_and_reranker"
    assert report["indexed_chunks"] == 32
    assert report["documents_from_user"] is False
    assert report["external_network"] is False
    assert report["real_embedding_quality"] == "not_measured"
    assert report["real_reranker_quality"] == "not_measured"
    assert len(report["results"]) == 3
    assert all(
        data["source_recall_at_3"] == 1.0 and data["queries"] == 30
        for data in report["results"].values()
    )
    assert report["vector_sqlite_bytes"] > 0


@pytest.mark.parametrize(
    "args",
    [
        ["--rows", "2048"],
        ["--samples", "100"],
        ["--output", "C:\\outside.json"],
    ],
)
def test_rag_cli_rejects_unsafe_options(args):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "benchmark_e76_rag.py"), *args],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
