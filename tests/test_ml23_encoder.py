"""Safeguards for the opt-in ML.2.3 local embedding benchmark."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import numpy as np

from scripts.benchmark_ml23_encoder import (
    MIN_AVAILABLE_BYTES,
    model_cache_config_available,
    run_offline_embedding_baseline,
)

ROOT = Path(__file__).resolve().parents[1]


class FakeLocalEncoder:
    max_seq_length = 256

    def encode(self, texts, **kwargs):
        assert kwargs["batch_size"] == 4
        assert kwargs["normalize_embeddings"] is True
        assert self.max_seq_length <= 128
        # Deliberate deterministic stand-in, NOT a semantic quality estimate.
        vectors = []
        for text in texts:
            token = sum(ord(ch) for ch in text)
            vectors.append([(token % (11 + i)) + 1 for i in range(16)])
        return np.asarray(vectors, dtype=np.float32)


def test_no_opt_in_does_not_load_or_evaluate():
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/benchmark_ml23_encoder.py")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0
    assert "No model loaded" in result.stdout


def test_encoder_requires_free_ram_without_constructing_model():
    factory = Mock(side_effect=AssertionError("Must not load model"))
    result = run_offline_embedding_baseline(
        encoder_factory=factory,
        ram_available_bytes=MIN_AVAILABLE_BYTES - 1,
    )
    assert result["status"] == "skipped_insufficient_free_ram"
    factory.assert_not_called()


def test_fake_encoder_keeps_splits_isolated_and_reports_only_aggregates():
    result = run_offline_embedding_baseline(
        encoder_factory=FakeLocalEncoder,
        ram_available_bytes=MIN_AVAILABLE_BYTES,
    )
    assert result["status"] == "completed_offline_shadow_only"
    assert result["device"] == "cpu"
    assert result["production_routing_modified"] is False
    assert result["dataset_counts"] == {
        "train": 60,
        "val": 20,
        "test": 20,
        "stress": 60,
    }
    assert result["embeddings"]["dimension"] == 16
    assert result["test"]["n"] == 20
    assert result["stress"]["n"] == 60
    assert sum(x["n"] for x in result["stress_breakdown"].values()) == 60
    assert result["rss_not_model_only"]
    assert result["model_license_verified"] is False
    assert result["saved_model_weights"] is False
    assert result["validation_confidence_profile"]["not_calibrated_probabilities"]
    assert result["embeddings"]["batch_not_interactive_latency"] is True

    from evals.ml2_intent_cases import all_cases
    from evals.ml23_stress_cases import ambiguous_sentinels, stress_cases

    exported = str(result)
    assert not any(c.text in exported for c in all_cases())
    assert not any(c.text in exported for c in stress_cases())
    assert not any(c in exported for c in ambiguous_sentinels())


def test_model_not_present_never_attempts_download(monkeypatch):
    monkeypatch.setattr("huggingface_hub.try_to_load_from_cache", lambda *a: None)
    assert not model_cache_config_available()


def test_encoder_load_failure_is_redacted():
    factory = Mock(side_effect=OSError("private/user/path"))
    result = run_offline_embedding_baseline(
        encoder_factory=factory,
        ram_available_bytes=MIN_AVAILABLE_BYTES,
    )
    assert result["status"] == "skipped_encoder_unavailable"
    assert result["unavailable_exception_type"] == "OSError"
    assert "private/user/path" not in str(result)


def test_cli_blocks_output_path_outside_private_project_tmp(tmp_path):
    invalid = tmp_path / "model-output.json"
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/benchmark_ml23_encoder.py"),
            "--offline-local-encoder",
            "--output",
            str(invalid),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode != 0
    assert not invalid.exists()
