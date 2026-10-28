"""Metric denominators and isolated integration; no real encoder in unit tests."""

import numpy as np
import pytest

from scripts.benchmark_ml325_semantic_relevance import CASES, DOCUMENTS, quality_metrics, run


def test_multilabel_metrics_penalize_missing_second_source():
    result = quality_metrics(
        [["a", "b", "x"], ["a", "x", "y"], ["x", "y", "z"]],
        [("a", "b"), ("a", "b"), ("a",)],
    )
    assert result["macro_recall_at_k"] == pytest.approx(0.5)
    assert result["macro_precision_at_k"] == pytest.approx(1 / 3)
    assert result["mrr_at_k"] == pytest.approx(2 / 3)
    assert result["queries_with_missing_relevant_documents"] == 2


@pytest.mark.parametrize("rankings,labels", [([], []), ([["a"]], []), ([["a"]], [()])])
def test_invalid_evaluation_is_rejected(rankings, labels):
    with pytest.raises(ValueError):
        quality_metrics(rankings, labels)


def test_low_ram_does_not_initialize_encoder(tmp_path):
    result = run(tmp_path, available_ram=0, encoder_factory=lambda: pytest.fail("load"))
    assert result["status"] == "skipped_low_or_unknown_free_ram"
    assert not result["quality_gate_approved"]


def test_synthetic_encoder_integration_keeps_foreign_twins_out(tmp_path):
    class Encoder:
        def encode(self, texts, **kwargs):
            names = list(DOCUMENTS)
            matrix = {text: np.eye(len(names))[i] for i, text in enumerate(DOCUMENTS.values())}
            for query, expected in CASES:
                matrix[query] = sum(np.eye(len(names))[names.index(name)] for name in expected)
            return np.asarray([matrix[text] for text in texts])

    result = run(tmp_path, available_ram=8 * 1024**3, encoder_factory=Encoder)
    assert result["status"] == "pilot_measured"
    assert result["foreign_results_delivered"] == 0
    assert result["dense"]["macro_recall_at_k"] == 1
    assert result["multilabel_queries"] == 4
    assert not result["real_encoder"]
    assert not result["quality_gate_approved"]
    assert not result["installed_flags_changed"]
