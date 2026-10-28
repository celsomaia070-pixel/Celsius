"""Abstention must measure false accepts and loss of useful answers separately."""

import numpy as np
import pytest

from scripts.benchmark_ml326_abstention import (
    CALIBRATION,
    DOCUMENTS,
    EVALUATION,
    calibrate,
    decision_metrics,
    run,
    score_vectors,
)


def record(name, score, expected="ferias", top="ferias"):
    return {"id": name, "score": score, "expected": expected, "top_document": top}


def test_calibration_rejects_negatives_without_erasing_useful_answers():
    threshold, metrics = calibrate([record("p", 0.8), record("n", 0.7, None)])
    assert threshold == 0.8
    assert metrics["false_accepts"] == 0
    assert metrics["correct_answerable_recall"] == 1
    # A hard evaluation negative is counted without tuning the threshold again.
    evaluated = decision_metrics([record("p2", 0.9), record("n2", 0.85, None)], threshold)
    assert evaluated["false_accepts"] == 1
    assert evaluated["false_accept_ids"] == ["n2"]


def test_reject_everything_reports_zero_recall():
    threshold, metrics = calibrate([record("p", 0.4), record("n", 0.9, None)])
    assert threshold > 0.9
    assert metrics["false_accepts"] == 0
    assert metrics["correct_answerable_recall"] == 0


def test_wrong_source_is_not_success_even_when_accepted():
    metrics = decision_metrics([record("p", 0.8, top="backup"), record("n", 0.2, None)], 0.5)
    assert metrics["answerable_recall"] == 1
    assert metrics["correct_answerable_recall"] == 0


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_nonfinite_score_rejected(value):
    with pytest.raises(ValueError):
        calibrate([record("p", value), record("n", 0.2, None)])


def test_distinct_document_families_and_explicit_negative_counts():
    assert not {x[2] for x in CALIBRATION if x[2]} & {x[2] for x in EVALUATION if x[2]}
    assert sum(x[2] is None for x in CALIBRATION) == 6
    assert sum(x[2] is None for x in EVALUATION) == 8


def test_zero_norm_embeddings_fail_closed():
    with pytest.raises(ValueError, match="zero-norm"):
        score_vectors(np.zeros((len(DOCUMENTS) + len(CALIBRATION) + len(EVALUATION), 2)))


def test_low_memory_never_loads_encoder():
    report = run(available_ram=0, encoder_factory=lambda: pytest.fail("encoder loaded"))
    assert report["status"] == "skipped_low_or_unknown_free_ram"
    assert not report["installed_flags_changed"]
    assert not report["quality_gate_approved"]
