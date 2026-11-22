"""Retrospective offline comparison; ranking quality never proves answerability."""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi

from scripts.benchmark_ml325_semantic_relevance import DOCUMENTS, quality_metrics
from scripts.benchmark_ml326_abstention import (
    CALIBRATION,
    EVALUATION,
    calibrate,
    decision_metrics,
)

# Frozen from ML.3.26. Evaluation is already observed and is not fresh holdout.
FROZEN_DENSE_THRESHOLD = 0.535302988067357


def minmax(values):
    values = np.asarray(values, dtype=np.float64)
    width = float(values.max() - values.min())
    return (values - values.min()) / width if width > 0 else np.ones_like(values)


def compare_vectors(vectors):
    names = list(DOCUMENTS)
    cases = CALIBRATION + EVALUATION
    matrix = np.asarray(vectors, dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[0] != len(names) + len(cases):
        raise ValueError("Unexpected embedding shape.")
    norms = np.linalg.norm(matrix, axis=1)
    if not np.isfinite(matrix).all() or not np.isfinite(norms).all() or np.any(norms == 0):
        raise ValueError("Invalid embeddings.")
    matrix = matrix / norms[:, None]
    dense = matrix[len(names) :] @ matrix[: len(names)].T
    # Same lower-case / whitespace tokenization as ai.rag. Full corpus scores;
    # this is not a parity claim with the production candidate-window pipeline.
    bm25 = BM25Okapi([text.lower().split() for text in DOCUMENTS.values()])
    lexical = np.asarray([bm25.get_scores(query.lower().split()) for _, query, _ in cases])
    hybrid = np.asarray(
        [0.7 * minmax(d) + 0.3 * minmax(b) for d, b in zip(dense, lexical, strict=True)]
    )
    result = {}
    for method, scores in {
        "dense_cosine": dense,
        "bm25_raw": lexical,
        "hybrid_minmax_70_30": hybrid,
    }.items():
        if not np.isfinite(scores).all():
            raise ValueError("Nonfinite retrieval scores.")
        records, rankings = [], []
        for (item_id, _, expected), row in zip(cases, scores, strict=True):
            order = np.argsort(-row, kind="stable")
            rankings.append([names[i] for i in order[:3]])
            records.append(
                {
                    "id": item_id,
                    "expected": expected,
                    "top_document": names[order[0]],
                    "score": float(row[order[0]]),
                }
            )
        calibration = records[: len(CALIBRATION)]
        evaluation = records[len(CALIBRATION) :]
        if method == "dense_cosine":
            threshold = FROZEN_DENSE_THRESHOLD
            threshold_origin = "frozen_ml326_not_retuned"
        else:
            threshold, _ = calibrate(calibration)
            threshold_origin = "calibration_only_retrospective_comparison"
        cal_metrics = decision_metrics(calibration, threshold)
        eval_metrics = decision_metrics(evaluation, threshold)
        numeric = (
            cal_metrics["correct_answerable_recall"] >= 0.9
            and eval_metrics["correct_answerable_recall"] >= 0.9
            and cal_metrics["false_accepts"] == 0
            and eval_metrics["false_accepts"] == 0
        )
        positive_indices = [i for i, case in enumerate(cases) if case[2] is not None]
        result[method] = {
            "threshold": threshold,
            "threshold_origin": threshold_origin,
            "calibration": cal_metrics,
            "evaluation": eval_metrics,
            "ranking_answerable_only": quality_metrics(
                [rankings[i] for i in positive_indices], [(cases[i][2],) for i in positive_indices]
            ),
            "numeric_gate_pass": numeric,
            "decisions": [
                {**r, "accepted": r["score"] >= threshold, "top3": rankings[i]}
                for i, r in enumerate(records)
            ],
        }
    return {
        "methods": result,
        "status": "retrospective_comparison_measured",
        "test_reused": True,
        "quality_gate_approved": False,
        "formula_scope": "full_pool_70pct_dense_30pct_bm25_query_minmax_no_reranker",
        "production_rag_parity_claimed": False,
        "next": "independent_reviewed_corpus_and_evidence_sufficiency",
    }


def run(*, encoder_factory=None, available_ram=None):
    from scripts.benchmark_ml326_abstention import run as offline_run

    report = offline_run(
        encoder_factory=encoder_factory, available_ram=available_ram, score_fn=compare_vectors
    )
    return report | {
        "stage": "ML.3.28",
        "scope": "retrieval_score_comparison_not_authorization_or_answer_verification",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml328/comparison.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    destination = validate_managed_path(root / args.output, data_root=root / ".tmp/ml328")
    report = run()
    atomic_write_json(destination, report)
    print(
        {
            "stage": report["stage"],
            "status": report["status"],
            "methods": {
                k: {
                    "false_accepts": v["evaluation"]["false_accepts"],
                    "correct_recall": v["evaluation"]["correct_answerable_recall"],
                }
                for k, v in report.get("methods", {}).items()
            },
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
