"""ML.2.1–2.2: opt-in, CPU-only offline *shadow* intent experiment.

Comparisons do not modify production routing, requests, model settings,
permissions or tool execution. No user data, weights, pickle or prompts saved.
Dataset is small/synthetic, manually labeled, and split by semantic families.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.message_intent import classify_intent, normalize_text  # noqa: E402
from evals.ml2_intent_cases import (  # noqa: E402
    AMBIGUOUS_SENTINELS,
    CLASSES,
    all_cases,
)
from evals.ml23_stress_cases import ambiguous_sentinels, stress_cases  # noqa: E402

_SAFETY_THRESHOLD = 0.80  # hypothesis, NOT calibrated from this small validation set


def partition_cases(cases):
    cases = tuple(cases)
    groups: dict[str, str] = {}
    ids = set()
    for case in cases:
        if case.id in ids:
            raise ValueError("Duplicate case ID")
        ids.add(case.id)
        if case.label not in CLASSES or case.split not in {"train", "val", "test"}:
            raise ValueError("Invalid label or split")
        previous = groups.setdefault(case.family, case.split)
        if previous != case.split:
            raise ValueError("Semantic family leaked across splits")
    result = {split: [c for c in cases if c.split == split] for split in ("train", "val", "test")}
    if any({c.label for c in items} != set(CLASSES) for items in result.values()):
        raise ValueError("Each split must contain all labels")
    normalized_train = {normalize_text(c.text) for c in result["train"]}
    normalized_val = {normalize_text(c.text) for c in result["val"]}
    normalized_test = {normalize_text(c.text) for c in result["test"]}
    if (
        normalized_train & normalized_test
        or normalized_train & normalized_val
        or normalized_val & normalized_test
    ):
        raise ValueError("Normalized utterance leaked across splits")
    return result


def latency(numbers: list[float]) -> dict:
    values = sorted(numbers)
    if not values:
        return {"samples": 0, "p50_ms": None, "p95_ms": None}
    return {
        "samples": len(values),
        "p50_ms": round(statistics.median(values), 4),
        "p95_ms": round(values[math.ceil(len(values) * 0.95) - 1], 4),
    }


def evaluate(expected: list[str], predicted: list[str]) -> dict:
    from sklearn.metrics import (
        accuracy_score,
        confusion_matrix,
        f1_score,
        precision_recall_fscore_support,
    )

    if len(expected) != len(predicted) or not expected:
        raise ValueError("Need aligned, nonempty labels")
    if not set(expected + predicted).issubset(set(CLASSES)):
        raise ValueError("Unknown class")
    p, r, f, n = precision_recall_fscore_support(
        expected,
        predicted,
        labels=CLASSES,
        zero_division=0,
    )
    critical = [
        i
        for i, (gold, guess) in enumerate(zip(expected, predicted, strict=True))
        if (guess == "task" and gold != "task")
        or (gold == "task" and guess in {"general", "conversation"})
        or (gold == "control" and guess != "control")
    ]
    return {
        "n": len(expected),
        "accuracy": round(float(accuracy_score(expected, predicted)), 4),
        "macro_f1": round(
            float(f1_score(expected, predicted, labels=CLASSES, average="macro", zero_division=0)),
            4,
        ),
        "classes": {
            name: {
                "precision": round(float(p[i]), 4),
                "recall": round(float(r[i]), 4),
                "f1": round(float(f[i]), 4),
                "support": int(n[i]),
            }
            for i, name in enumerate(CLASSES)
        },
        "confusion_labels": list(CLASSES),
        "confusion": confusion_matrix(expected, predicted, labels=CLASSES).tolist(),
        "critical_misrouting_count": len(critical),
        "critical_ids_omitted": True,
    }


def confidence_profile(
    expected: list[str],
    predicted: list[str],
    confidence: list[float],
    *,
    thresholds: tuple[float, ...] = (0.50, 0.65, 0.80),
) -> dict:
    """Validation-only abstention audit; scores are NOT calibrated probabilities."""
    if not expected or len(expected) != len(predicted) or len(predicted) != len(confidence):
        raise ValueError("Confidence/labels must be nonempty and aligned")
    if any(not math.isfinite(p) or not 0.0 <= p <= 1.0 for p in confidence):
        raise ValueError("Invalid confidence estimate")
    results = {}
    for threshold in thresholds:
        if not 0.0 <= threshold <= 1.0:
            raise ValueError("Invalid confidence threshold")
        selected = [i for i, p in enumerate(confidence) if p >= threshold]
        mistakes = sum(expected[i] != predicted[i] for i in selected)
        critical = (
            evaluate([expected[i] for i in selected], [predicted[i] for i in selected])[
                "critical_misrouting_count"
            ]
            if selected
            else 0
        )
        results[str(threshold)] = {
            "accepted": len(selected),
            "abstained": len(expected) - len(selected),
            "accepted_accuracy": (round(1 - mistakes / len(selected), 4) if selected else None),
            "critical_accepted": critical,
        }
    return {"validation_only": True, "not_calibrated_probabilities": True, "thresholds": results}


def challenge_breakdown(cases, predicted: list[str]) -> dict[str, dict]:
    if len(cases) != len(predicted):
        raise ValueError("Stress case/prediction size mismatch")
    result = {}
    for challenge in sorted({c.challenge for c in cases}):
        indices = [i for i, case in enumerate(cases) if case.challenge == challenge]
        scores = evaluate(
            [cases[i].label for i in indices],
            [predicted[i] for i in indices],
        )
        result[challenge] = {
            "n": len(indices),
            "accuracy": scores["accuracy"],
            "critical_misrouting_count": scores["critical_misrouting_count"],
        }
    return result


def create_models():
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import FeatureUnion, Pipeline

    def linear():
        return LogisticRegression(max_iter=250, class_weight="balanced", random_state=42)

    return {
        "word_tfidf_logreg": Pipeline(
            [
                ("vector", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                ("classifier", linear()),
            ]
        ),
        "word_char_tfidf_logreg": Pipeline(
            [
                (
                    "vector",
                    FeatureUnion(
                        [
                            ("words", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                            (
                                "chars",
                                TfidfVectorizer(
                                    analyzer="char_wb",
                                    ngram_range=(3, 5),
                                    min_df=1,
                                    max_features=5000,
                                ),
                            ),
                        ]
                    ),
                ),
                ("classifier", linear()),
            ]
        ),
    }


def conservative_shadow(rule: str, suggestion: str, confidence: float) -> str:
    """Suggestion only: no write/control escalation and no use in production."""
    if rule != "general":
        return rule
    if suggestion == "tools" and confidence >= _SAFETY_THRESHOLD:
        return "tools"
    return rule


def _predict_timed(function, texts: list[str], *, repeats: int = 8):
    timings = []
    predictions = []
    for iteration in range(repeats):
        observed = []
        for sample in texts:
            started = time.perf_counter_ns()
            answer = function(sample)
            timings.append((time.perf_counter_ns() - started) / 1e6)
            observed.append(answer)
        if iteration == 0:
            predictions = observed
        elif observed != predictions:
            raise ValueError("Nondeterministic prediction")
    return predictions, latency(timings)


def experiment(*, repeats: int = 8) -> dict[str, Any]:
    if repeats < 2 or repeats > 20:
        raise ValueError("repeats must be 2..20")
    import psutil

    splits = partition_cases(all_cases())
    train_x = [normalize_text(c.text) for c in splits["train"]]
    train_y = [c.label for c in splits["train"]]
    val_x = [normalize_text(c.text) for c in splits["val"]]
    val_y = [c.label for c in splits["val"]]
    test_x = [normalize_text(c.text) for c in splits["test"]]
    test_y = [c.label for c in splits["test"]]
    challenge_cases = stress_cases()
    challenge_x = [normalize_text(c.text) for c in challenge_cases]
    challenge_y = [c.label for c in challenge_cases]
    prior = {normalize_text(c.text) for cases in splits.values() for c in cases}
    if len(set(challenge_x)) != len(challenge_x) or prior.intersection(challenge_x):
        raise ValueError("Stress evaluation leaks or duplicates a training/evaluation utterance")
    if {c.label for c in challenge_cases} != set(CLASSES):
        raise ValueError("Stress evaluation lacks a required class")

    process = psutil.Process()
    rss_before = process.memory_info().rss
    baseline, base_latency = _predict_timed(
        lambda text: classify_intent(text).kind,
        [c.text for c in splits["test"]],
        repeats=repeats,
    )
    stress_rules, stress_rule_latency = _predict_timed(
        lambda text: classify_intent(text).kind,
        [c.text for c in challenge_cases],
        repeats=repeats,
    )
    models = create_models()
    report = {
        "status": "offline_shadow_only",
        "dataset": {
            "source": "reviewable_handwritten_synthetic",
            "train_count": len(train_y),
            "val_count": len(val_y),
            "test_count": len(test_y),
            "train_families": len({c.family for c in splits["train"]}),
            "val_families": len({c.family for c in splits["val"]}),
            "test_families": len({c.family for c in splits["test"]}),
            "group_disjoint": True,
            "text_in_report": False,
        },
        "stress_dataset": {
            "source": "independent_handwritten_synthetic_adversarial",
            "count": len(challenge_cases),
            "distinct_from_train_val_test": True,
            "semantic_family_independence_not_proven": True,
            "classes": list(CLASSES),
            "unresolved_not_force_labeled": len(ambiguous_sentinels()),
        },
        "methods": {
            "rules": {
                "test": evaluate(test_y, baseline),
                "test_latency": base_latency,
                "stress": evaluate(challenge_y, stress_rules),
                "stress_breakdown": challenge_breakdown(challenge_cases, stress_rules),
                "stress_latency": stress_rule_latency,
            }
        },
        "threshold": {
            "read_only_suggestion": _SAFETY_THRESHOLD,
            "calibrated": False,
            "permission_changes": False,
        },
        "ambiguous_sentinel_count": len(AMBIGUOUS_SENTINELS),
    }
    for name, model in models.items():
        started = time.perf_counter()
        model.fit(train_x, train_y)
        fit_ms = round((time.perf_counter() - started) * 1000, 3)
        validation, validation_latency = _predict_timed(
            lambda text, current=model: str(current.predict([text])[0]),
            val_x,
            repeats=repeats,
        )

        def guess(text, current=model):
            return str(current.predict([text])[0])

        predictions, test_latency = _predict_timed(guess, test_x, repeats=repeats)
        probabilities = model.predict_proba(test_x)
        class_order = list(model.classes_)
        validation_probabilities = model.predict_proba(val_x)
        validation_confidences = [
            float(row[class_order.index(label)])
            for row, label in zip(validation_probabilities, validation, strict=True)
        ]
        confidences = [
            float(row[class_order.index(pred)])
            for row, pred in zip(probabilities, predictions, strict=True)
        ]
        hybrid = [
            conservative_shadow(rule, proposed, score)
            for rule, proposed, score in zip(baseline, predictions, confidences, strict=True)
        ]
        stress_pred, stress_latency = _predict_timed(guess, challenge_x, repeats=repeats)
        stress_proba = model.predict_proba(challenge_x)
        stress_confidence = [
            float(row[class_order.index(label)])
            for row, label in zip(stress_proba, stress_pred, strict=True)
        ]
        stress_hybrid = [
            conservative_shadow(rule, proposed, score)
            for rule, proposed, score in zip(
                stress_rules, stress_pred, stress_confidence, strict=True
            )
        ]
        report["methods"][name] = {
            "fit_ms": fit_ms,
            "validation": evaluate(val_y, validation),
            "validation_confidence_profile": confidence_profile(
                val_y, validation, validation_confidences
            ),
            "validation_latency": validation_latency,
            "test": evaluate(test_y, predictions),
            "test_latency": test_latency,
            "stress": evaluate(challenge_y, stress_pred),
            "stress_breakdown": challenge_breakdown(challenge_cases, stress_pred),
            "stress_latency": stress_latency,
            "shadow_hybrid_stress": evaluate(challenge_y, stress_hybrid),
            "shadow_hybrid_stress_overrides": sum(
                h != r for h, r in zip(stress_hybrid, stress_rules, strict=True)
            ),
            "shadow_hybrid_test": evaluate(test_y, hybrid),
            "shadow_hybrid_overrides": sum(h != r for h, r in zip(hybrid, baseline, strict=True)),
            "low_confidence_fraction_test": round(
                sum(score < _SAFETY_THRESHOLD for score in confidences) / len(confidences), 4
            ),
            "ambiguous_predictions_are_not_executed": True,
        }
    report["rss"] = {
        "process_before_bytes": rss_before,
        "process_after_bytes": process.memory_info().rss,
        "process_delta_bytes": process.memory_info().rss - rss_before,
        "not_model_only": True,
    }
    report["limits"] = [
        "Tiny handwritten synthetic corpus and very small held-out family groups",
        "Labels do not model access policy; this does not grant any read or write",
        "No representation-encoder baseline, realistic utterance distribution, or generalization claim",
        "Not trained or used for real traffic; no weights were saved",
        "Suggested hybrid threshold is fixed and uncalibrated; no safety approval",
        "Whole-process RSS and warm per-query latency are exploratory",
        "Ambiguous sentences need clarification, not forced action labels",
        "Adversarial stress results are post-hoc exploratory; no tuning on stress data",
    ]
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-offline", action="store_true")
    parser.add_argument("--repeats", type=int, default=8)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/ML22-synthetic-intent.json",
    )
    args = parser.parse_args()
    if not args.run_offline:
        print("No ML training or evaluation was performed. Add --run-offline.")
        return 0
    if not 2 <= args.repeats <= 20:
        parser.error("repeats must be 2..20")
    target = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if target.suffix.lower() != ".json":
        parser.error("Output must be a JSON inside project .tmp")
    result = experiment(repeats=args.repeats)
    target.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(target, result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "test_count": result["dataset"]["test_count"],
                "rule_accuracy": result["methods"]["rules"]["test"]["accuracy"],
                "word_accuracy": result["methods"]["word_tfidf_logreg"]["test"]["accuracy"],
                "word_char_accuracy": result["methods"]["word_char_tfidf_logreg"]["test"][
                    "accuracy"
                ],
                "output": str(target),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
