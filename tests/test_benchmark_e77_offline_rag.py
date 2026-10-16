"""E7.7 offline real-embedding benchmark contracts; CI never loads any ML weights."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts.benchmark_e77_offline_rag import (
    CORPUS,
    QUESTIONS,
    extract_source_ids,
    local_cache_available,
    metrics,
    retrieval_score,
    run,
)

ROOT = Path(__file__).resolve().parents[1]


def test_ground_truth_has_unique_sources_and_nonidentical_queries():
    names = [name for name, _ in CORPUS]
    assert len(CORPUS) == len(QUESTIONS) == 12
    assert set(names) == {name for name, _ in QUESTIONS}
    assert len(names) == len(set(names))
    assert all(len(body) > 20 for _, body in CORPUS)
    assert all(question.strip() for _, question in QUESTIONS)


def test_source_extraction_only_accepts_exact_rag_marker():
    results = [
        "[Fonte: e77_inventory, trecho 0]\nItem",
        "[Fonte: e77_privacy, trecho 2]\nResposta",
        "[Fonte: another, trecho 0]\nWrong",
        "malicious e77_support omitted marker",
        "[Fonte: e77_support, trecho 0] valid only at beginning",
    ]
    assert extract_source_ids(results) == ["inventory", "privacy", "support"]


@pytest.mark.parametrize(
    ("expected", "returned", "top1", "top3", "mrr"),
    [
        ("a", ["a", "b", "c"], 1, 1, 1.0),
        ("b", ["a", "b", "c"], 0, 1, 0.5),
        ("c", ["a", "b", "c"], 0, 1, 0.3333),
        ("d", ["a", "b", "c"], 0, 0, 0.0),
        ("a", [], 0, 0, 0.0),
    ],
)
def test_measured_recall_scores(expected, returned, top1, top3, mrr):
    score = retrieval_score(expected, returned)
    assert (score["hit_at_1"], score["hit_at_3"], score["reciprocal_rank"]) == (top1, top3, mrr)


def test_metrics_uses_nearest_rank_for_small_samples():
    assert metrics([4, 2, 3, 5, 1]) == {"p50_ms": 3, "p95_ms": 5, "samples": 5}
    assert metrics([]) == {"p50_ms": None, "p95_ms": None, "samples": 0}


def test_model_cache_checker_does_not_trigger_download(tmp_path):
    cache = tmp_path / "config.json"
    cache.write_text("{}", encoding="utf-8")
    with patch("huggingface_hub.try_to_load_from_cache", return_value=str(cache)) as checker:
        assert local_cache_available("company/local-model")
    checker.assert_called_once_with("company/local-model", "config.json")
    with patch("huggingface_hub.try_to_load_from_cache", return_value=None):
        assert not local_cache_available("company/missing")


@pytest.mark.parametrize("samples", [0, 4, -1, 10])
def test_run_validates_bounds_before_loading_model(tmp_path, samples):
    with pytest.raises(ValueError):
        run(tmp_path / "should-not-exist", samples=samples)
    assert not (tmp_path / "should-not-exist").exists()


def test_missing_local_embedding_returns_honest_skip(tmp_path):
    with patch("scripts.benchmark_e77_offline_rag.local_cache_available", return_value=False):
        report = run(tmp_path / "isolated", samples=1)
    assert report["status"] == "skipped"
    assert report["reason"] == "embedding_not_cached_offline"
    assert report["documents_from_user"] is False
    assert "retrieval" not in report
    assert not (tmp_path / "isolated").exists()


def test_default_cli_does_not_load_ml():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/benchmark_e77_offline_rag.py")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0
    assert "No ML models loaded" in result.stdout


@pytest.mark.parametrize(
    "args",
    [
        ["--samples", "4"],
        ["--real-embedding", "--samples", "0"],
        ["--real-embedding", "--output", "C:\\external.json"],
        ["--real-embedding", "--output", str(ROOT / ".tmp/outside.csv")],
    ],
)
def test_cli_rejects_unsafe_args_before_loading_model(args):
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/benchmark_e77_offline_rag.py"), *args],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
