import numpy as np
import pytest

from scripts.benchmark_ml326_abstention import CALIBRATION, DOCUMENTS, EVALUATION
from scripts.benchmark_ml328_retrieval_comparison import (
    FROZEN_DENSE_THRESHOLD,
    compare_vectors,
    minmax,
    run,
)


def fixtures():
    names = list(DOCUMENTS)
    vectors = list(np.eye(len(names)))
    # Even unanswerable queries have a perfect topic match. Retrieval must not
    # mistake this constructed case for a successful sufficiency detector.
    for _, _, expected in CALIBRATION + EVALUATION:
        vectors.append(np.eye(len(names))[names.index(expected) if expected else 0])
    return np.asarray(vectors)


def test_perfect_topic_similarity_does_not_prove_sufficiency():
    report = compare_vectors(fixtures())
    method = report["methods"]["dense_cosine"]
    assert method["ranking_answerable_only"]["macro_recall_at_k"] == 1
    assert method["evaluation"]["false_accepts"] == 8
    assert not method["numeric_gate_pass"]
    assert not report["quality_gate_approved"]
    assert method["threshold"] == FROZEN_DENSE_THRESHOLD
    assert set(report["methods"]) == {"dense_cosine", "bm25_raw", "hybrid_minmax_70_30"}


def test_flat_query_normalization_is_not_a_confidence_probability():
    assert list(minmax([0, 0, 0])) == [1, 1, 1]
    assert list(minmax([0.01, 0.02])) == [0, 1]


@pytest.mark.parametrize("bad", [0, float("nan"), float("inf")])
def test_invalid_vectors_rejected(bad):
    vectors = fixtures()
    vectors[0] = bad
    with pytest.raises(ValueError):
        compare_vectors(vectors)


def test_low_ram_preserves_safe_skip_and_stage():
    result = run(available_ram=0, encoder_factory=lambda: pytest.fail("loaded"))
    assert result["stage"] == "ML.3.28"
    assert result["status"] == "skipped_low_or_unknown_free_ram"
    assert not result["installed_flags_changed"]
