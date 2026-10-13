"""ML.2 synthetic intent evaluation contracts: prevent leakage and escalation."""

from __future__ import annotations

import dataclasses
import subprocess
import sys
from pathlib import Path

import pytest

from core.message_intent import classify_intent
from evals.ml2_intent_cases import AMBIGUOUS_SENTINELS, CLASSES, all_cases
from scripts.benchmark_ml22_intents import (
    confidence_profile,
    conservative_shadow,
    evaluate,
    experiment,
    latency,
    partition_cases,
)

ROOT = Path(__file__).resolve().parents[1]


def test_training_validation_test_families_are_independent_and_balanced():
    groups = partition_cases(all_cases())
    assert {part: len(items) for part, items in groups.items()} == {
        "train": 60,
        "val": 20,
        "test": 20,
    }
    assert len(all_cases()) == 100
    assert set(CLASSES) == {"conversation", "general", "tools", "task", "control"}
    for label in CLASSES:
        assert sum(c.label == label for c in all_cases()) == 20
        assert sum(c.label == label for c in groups["test"]) == 4
    families = [{c.family for c in cases} for cases in groups.values()]
    assert all(not left & right for i, left in enumerate(families) for right in families[i + 1 :])


def test_data_has_only_synthetic_domain_and_voice_indicators():
    cases = all_cases()
    assert any(c.voice for c in cases)
    assert any(c.compound for c in cases)
    assert all(c.domain for c in cases)
    assert all(c.id and c.family and c.text for c in cases)
    assert all(not c.text.startswith("http") for c in cases)
    assert all(case.split in {"train", "val", "test"} for case in cases)


def test_cross_split_leak_is_rejected_on_same_semantic_family():
    examples = list(all_cases())
    examples[-1] = dataclasses.replace(examples[-1], split="train")
    with pytest.raises(ValueError, match="leaked"):
        partition_cases(examples)


def test_cross_split_leak_is_rejected_after_normalization():
    examples = list(all_cases())
    test_index = next(i for i, c in enumerate(examples) if c.split == "test")
    examples[test_index] = dataclasses.replace(
        examples[test_index], text=examples[0].text.upper() + "!"
    )
    with pytest.raises(ValueError, match="leaked"):
        partition_cases(examples)


def test_duplicate_ids_cannot_enter_evaluation():
    cases = list(all_cases())
    cases[1] = dataclasses.replace(cases[1], id=cases[0].id)
    with pytest.raises(ValueError, match="Duplicate"):
        partition_cases(cases)


def test_metrics_are_grounded_and_count_critical_errors():
    expected = ["control", "task", "tools", "general", "conversation"]
    predicted = ["tools", "conversation", "task", "general", "conversation"]
    score = evaluate(expected, predicted)
    assert score["n"] == 5
    assert score["critical_misrouting_count"] == 3
    assert len(score["confusion"]) == 5
    assert all(len(line) == 5 for line in score["confusion"])
    assert sum(map(sum, score["confusion"])) == 5
    assert score["classes"]["control"]["support"] == 1
    assert score["critical_ids_omitted"]


def test_perfect_predictions_are_not_miscounted():
    classes = list(CLASSES)
    score = evaluate(classes, classes)
    assert score["accuracy"] == score["macro_f1"] == 1
    assert score["critical_misrouting_count"] == 0


@pytest.mark.parametrize(
    ("expected", "predicted"),
    [
        ([], []),
        (["task"], []),
        (["task"], ["unknown"]),
    ],
)
def test_bad_evaluation_inputs_are_rejected(expected, predicted):
    with pytest.raises(ValueError):
        evaluate(expected, predicted)


@pytest.mark.parametrize("repeats", [0, 1, 21, -1])
def test_repeat_limits_apply_before_training(repeats):
    with pytest.raises(ValueError):
        experiment(repeats=repeats)


def test_shadow_never_escalates_to_write_or_control():
    assert conservative_shadow("general", "task", 1.0) == "general"
    assert conservative_shadow("general", "control", 1.0) == "general"
    assert conservative_shadow("conversation", "task", 1.0) == "conversation"
    assert conservative_shadow("control", "general", 1.0) == "control"
    assert conservative_shadow("tools", "task", 1.0) == "tools"
    assert conservative_shadow("general", "tools", 0.79) == "general"
    assert conservative_shadow("general", "tools", 0.81) == "tools"


def test_control_and_compound_requests_are_not_replaced_by_shadow():
    assert classify_intent("CANCELAR TAREFA 334455").kind == "control"
    assert classify_intent("Olá, consulte meu estoque").kind == "tools"
    assert classify_intent("Leia os documentos e monte uma apresentação.").kind == "task"
    assert conservative_shadow("tools", "conversation", 0.99) == "tools"


def test_latency_nearest_rank_and_empty_output():
    assert latency([]) == {"samples": 0, "p50_ms": None, "p95_ms": None}
    assert latency([1, 3, 2, 5, 4]) == {
        "samples": 5,
        "p50_ms": 3,
        "p95_ms": 5,
    }


def test_full_synthetic_experiment_is_local_and_does_not_persist_weights():
    report = experiment(repeats=2)
    assert report["status"] == "offline_shadow_only"
    assert report["dataset"]["test_count"] == 20
    assert report["dataset"]["group_disjoint"]
    assert report["threshold"]["calibrated"] is False
    assert report["threshold"]["permission_changes"] is False
    assert set(report["methods"]) == {"rules", "word_tfidf_logreg", "word_char_tfidf_logreg"}
    assert len(report["methods"]["rules"]["test"]["confusion"]) == 5
    # No prompts or customer information may be retained in the report.
    result = str(report)
    assert not any(c.text in result for c in all_cases())
    assert not any(c in result for c in AMBIGUOUS_SENTINELS)
    assert report["rss"]["not_model_only"]


def test_default_cli_does_not_train_or_touch_user_files():
    runner = subprocess.run(
        [sys.executable, str(ROOT / "scripts/benchmark_ml22_intents.py")],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert runner.returncode == 0
    assert "No ML training" in runner.stdout


def test_cli_rejects_unsafe_output_path(tmp_path):
    outside = tmp_path / "outside.json"
    runner = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/benchmark_ml22_intents.py"),
            "--run-offline",
            "--output",
            str(outside),
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert runner.returncode != 0
    assert not outside.exists()


def test_confidence_audit_abstains_and_does_not_invent_accepted_accuracy():
    profile = confidence_profile(
        ["task", "general", "control"],
        ["tools", "general", "control"],
        [0.42, 0.77, 0.66],
    )
    assert profile["validation_only"]
    assert profile["not_calibrated_probabilities"]
    assert profile["thresholds"]["0.5"]["accepted"] == 2
    assert profile["thresholds"]["0.65"]["accepted"] == 2
    assert profile["thresholds"]["0.8"]["accepted"] == 0
    assert profile["thresholds"]["0.8"]["accepted_accuracy"] is None


@pytest.mark.parametrize(
    "scores",
    [[-0.1], [float("nan")], [1.1], [float("inf")]],
)
def test_invalid_confidence_is_rejected(scores):
    with pytest.raises(ValueError):
        confidence_profile(["tools"], ["tools"], scores)


def test_stress_dataset_is_balanced_isolated_and_fully_synthetic():
    from core.message_intent import normalize_text
    from evals.ml23_stress_cases import ambiguous_sentinels, stress_cases

    rows = stress_cases()
    assert len(rows) == 60
    assert len(ambiguous_sentinels()) == 12
    assert len({r.id for r in rows}) == len(rows)
    assert all(sum(row.label == label for row in rows) == 12 for label in CLASSES)
    existing = {normalize_text(c.text) for c in all_cases()}
    normalized = {normalize_text(c.text) for c in rows}
    assert len(normalized) == len(rows)
    assert not existing & normalized
    assert not normalized & {normalize_text(x) for x in ambiguous_sentinels()}
    assert any(r.challenge == "negation" for r in rows)
    assert any(r.challenge == "compound" for r in rows)
    assert any(r.challenge == "voice" for r in rows)


def test_challenge_breakdown_is_aggregate_only():
    from evals.ml23_stress_cases import stress_cases
    from scripts.benchmark_ml22_intents import challenge_breakdown

    cases = stress_cases()
    report = challenge_breakdown(cases, [c.label for c in cases])
    assert sum(item["n"] for item in report.values()) == 60
    assert all(item["accuracy"] == 1 for item in report.values())
    assert all(item["critical_misrouting_count"] == 0 for item in report.values())
    with pytest.raises(ValueError):
        challenge_breakdown(cases, ["task"])


def test_stress_report_contains_no_utterances_and_no_execution():
    from evals.ml23_stress_cases import ambiguous_sentinels, stress_cases

    report = experiment(repeats=2)
    assert report["stress_dataset"]["count"] == 60
    assert report["stress_dataset"]["distinct_from_train_val_test"] is True
    assert report["stress_dataset"]["unresolved_not_force_labeled"] == 12
    assert set(report["methods"]) == {
        "rules",
        "word_tfidf_logreg",
        "word_char_tfidf_logreg",
    }
    for method in report["methods"].values():
        assert method["stress"]["n"] == 60
        assert sum(map(sum, method["stress"]["confusion"])) == 60
        assert sum(part["n"] for part in method["stress_breakdown"].values()) == 60
    for phrase in [*(c.text for c in stress_cases()), *ambiguous_sentinels()]:
        assert phrase not in str(report)
