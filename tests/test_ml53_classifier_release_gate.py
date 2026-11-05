"""ML.5.3 inert release/rollback gate contracts using only synthetic manifests."""

from copy import deepcopy

import pytest

from core.ml_classifier_release_gate import (
    audit_ml53_release_candidate,
    plan_ml53_rollback,
)
from core.ml_training_example_contract import LABELS


@pytest.fixture
def manifests():
    labels = sorted(LABELS)
    baseline = {
        "version": "baseline-v1",
        "artifact_sha256": "a" * 64,
        "train_sha256": "b" * 64,
        "validation_sha256": "c" * 64,
        "test_sha256": "d" * 64,
        "trainer_version": "offline-demo-v1",
        "seed": 1234,
        "license_id": "synthetic-only",
        "metrics": {
            "n": 200,
            "macro_f1": 0.70,
            "critical_errors": 0,
            "recall": dict.fromkeys(labels, 0.75),
            "support": dict.fromkeys(labels, 40),
        },
    }
    candidate = deepcopy(baseline)
    candidate["version"] = "candidate-v2"
    candidate["artifact_sha256"] = "e" * 64
    candidate["metrics"]["macro_f1"] = 0.80
    candidate["metrics"]["recall"] = dict.fromkeys(labels, 0.85)
    return baseline, candidate


def test_synthetic_improvement_is_never_an_approval_or_model_load(manifests):
    baseline, candidate = manifests
    originals = deepcopy(manifests)
    report = audit_ml53_release_candidate(candidate=candidate, baseline=baseline)
    assert report["status"] == "metadata_candidate_for_external_review"
    assert report["reason_codes"] == []
    assert report["metadata_quality_floor_met"] is True
    assert report["independent_holdout_verified"] is False
    assert report["provenance_authenticated"] is False
    assert report["rollback_integrity_verified"] is False
    assert report["candidate_promotion_permitted"] is False
    assert report["model_loaded"] is False
    assert report["model_trained"] is False
    assert report["files_written"] is False
    assert manifests == originals


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("same_version", "candidate_not_distinct_from_baseline"),
        ("same_artifact", "candidate_not_distinct_from_baseline"),
        ("changed_holdout", "comparison_holdout_not_identical"),
        ("few_support", "insufficient_per_class_test_support"),
        ("critical", "critical_misrouting_detected"),
        ("bad_f1", "no_macro_f1_improvement"),
        ("bad_recall", "per_class_recall_regression"),
        ("different_population", "different_evaluation_population"),
    ],
)
def test_quality_gate_blocks_regressions(manifests, mutation, expected):
    baseline, candidate = manifests
    label = sorted(LABELS)[0]
    if mutation == "same_version":
        candidate["version"] = baseline["version"]
    elif mutation == "same_artifact":
        candidate["artifact_sha256"] = baseline["artifact_sha256"]
    elif mutation == "changed_holdout":
        candidate["test_sha256"] = "f" * 64
    elif mutation == "few_support":
        candidate["metrics"]["support"][label] = 2
        candidate["metrics"]["n"] -= 38
        baseline["metrics"]["support"][label] = 2
        baseline["metrics"]["n"] -= 38
    elif mutation == "critical":
        candidate["metrics"]["critical_errors"] = 1
    elif mutation == "bad_f1":
        candidate["metrics"]["macro_f1"] = 0.69
    elif mutation == "bad_recall":
        candidate["metrics"]["recall"][label] = 0.70
    elif mutation == "different_population":
        candidate["metrics"]["support"][label] = 39
        candidate["metrics"]["n"] -= 1
    result = audit_ml53_release_candidate(candidate=candidate, baseline=baseline)
    assert result["status"] == "blocked"
    assert expected in result["reason_codes"]
    assert result["candidate_promotion_permitted"] is False


@pytest.mark.parametrize(
    "mutation",
    [
        "nan_f1",
        "inf_f1",
        "boolean_f1",
        "boolean_n",
        "negative_critical",
        "extra_field",
        "raw_content",
        "invalid_sha",
        "duplicate_split_sha",
        "missing_class",
        "invalid_seed",
        "float_support",
        "string_recall",
    ],
)
def test_malformed_metrics_and_manifests_fail_closed(manifests, mutation):
    baseline, candidate = manifests
    label = sorted(LABELS)[0]
    if mutation == "nan_f1":
        candidate["metrics"]["macro_f1"] = float("nan")
    elif mutation == "inf_f1":
        candidate["metrics"]["macro_f1"] = float("inf")
    elif mutation == "boolean_f1":
        candidate["metrics"]["macro_f1"] = True
    elif mutation == "boolean_n":
        candidate["metrics"]["n"] = True
    elif mutation == "negative_critical":
        candidate["metrics"]["critical_errors"] = -1
    elif mutation == "extra_field":
        candidate["auth_token"] = "SECRET_TO_NOT_EMIT"
    elif mutation == "raw_content":
        candidate["prompt"] = "FAKE_CUSTOMER_PRIVATE_TEXT"
    elif mutation == "invalid_sha":
        candidate["artifact_sha256"] = "../../models/private"
    elif mutation == "duplicate_split_sha":
        candidate["train_sha256"] = candidate["test_sha256"]
    elif mutation == "missing_class":
        del candidate["metrics"]["support"][label]
    elif mutation == "invalid_seed":
        candidate["seed"] = True
    elif mutation == "float_support":
        candidate["metrics"]["support"][label] = 40.0
    elif mutation == "string_recall":
        candidate["metrics"]["recall"][label] = "0.85"
    result = audit_ml53_release_candidate(candidate=candidate, baseline=baseline)
    assert result["status"] == "blocked"
    assert result["reason_codes"] == ["invalid_release_metadata"]
    assert result["candidate_promotion_permitted"] is False
    assert "FAKE_CUSTOMER_PRIVATE_TEXT" not in str(result)
    assert "SECRET_TO_NOT_EMIT" not in str(result)


def test_retired_lineage_and_quarantined_rollback_baseline_block(manifests):
    baseline, candidate = manifests
    report = audit_ml53_release_candidate(
        candidate=candidate,
        baseline=baseline,
        revoked_dataset_hashes=frozenset({candidate["train_sha256"]}),
    )
    assert "revoked_or_quarantined_lineage" in report["reason_codes"]
    report = audit_ml53_release_candidate(
        candidate=candidate,
        baseline=baseline,
        quarantined_artifact_hashes=frozenset({baseline["artifact_sha256"]}),
    )
    assert "revoked_or_quarantined_lineage" in report["reason_codes"]


def test_invalid_revocation_input_rejected(manifests):
    baseline, candidate = manifests
    report = audit_ml53_release_candidate(
        candidate=candidate,
        baseline=baseline,
        revoked_dataset_hashes={"not-a-frozenset"},
    )
    assert report["reason_codes"] == ["invalid_release_metadata"]


def test_rollback_plan_is_never_an_actual_rollback(manifests):
    baseline, candidate = manifests
    result = plan_ml53_rollback(
        current_version=candidate["version"],
        target_version=baseline["version"],
        last_verified_baseline=baseline,
    )
    assert result["status"] == "manual_rollback_preflight_required"
    assert result["target_baseline_sha256"] == baseline["artifact_sha256"]
    assert result["rollback_performed"] is False
    assert result["pointer_changed"] is False
    assert result["activation_permitted"] is False
    assert result["model_loaded"] is False


@pytest.mark.parametrize("case", ["same", "wrong", "quarantine", "invalid"])
def test_rollback_cannot_target_unknown_or_quarantined_version(manifests, case):
    baseline, candidate = manifests
    target = baseline["version"]
    quarantined = frozenset()
    if case == "same":
        target = candidate["version"]
    elif case == "wrong":
        target = "unrelated-v99"
    elif case == "quarantine":
        quarantined = frozenset({baseline["artifact_sha256"]})
    elif case == "invalid":
        target = "../../secret.bin"
    result = plan_ml53_rollback(
        current_version=candidate["version"],
        target_version=target,
        last_verified_baseline=baseline,
        quarantined_artifact_hashes=quarantined,
    )
    assert result["status"] == "blocked"
    assert result["pointer_changed"] is False
    assert result["activation_permitted"] is False


def test_missing_baseline_model_metadata_never_crashes(manifests):
    _, candidate = manifests
    for bad in (None, {}, [], "not-a-manifest", {"version": "b"}):
        report = audit_ml53_release_candidate(candidate=candidate, baseline=bad)
        assert report["status"] == "blocked"
        assert report["model_trained"] is False


def test_offline_replay_is_only_aggregate_and_never_promotes():
    from scripts.benchmark_ml53_release_gate import replay_synthetic_release_gate

    report = replay_synthetic_release_gate()
    assert report["synthetic_cases"] == 3
    assert report["screening_status_counts"] == {
        "blocked": 2,
        "metadata_candidate_for_external_review": 1,
    }
    assert report["screening_reason_counts"] == {
        "critical_misrouting_detected": 1,
        "revoked_or_quarantined_lineage": 1,
    }
    assert report["rollback_preflight_status"] == "manual_rollback_preflight_required"
    assert report["promotions_permitted"] == 0
    assert report["rollback_performed"] is False
    assert report["model_trained"] is False
    assert report["model_loaded"] is False
    assert report["data_written"] is False


def test_offline_cli_noop_by_default_and_json_without_sensitive_inputs():
    import json
    import subprocess
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    script = root / "scripts" / "benchmark_ml53_release_gate.py"
    cmd = [sys.executable, str(script)]
    idle = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=20)
    assert idle.returncode == 0, idle.stderr
    assert "did not run" in idle.stdout
    actual = subprocess.run(
        cmd + ["--run-offline"], cwd=root, capture_output=True, text=True, timeout=20
    )
    assert actual.returncode == 0, actual.stderr
    payload = json.loads(actual.stdout)
    assert payload["synthetic_cases"] == 3
    assert payload["promotions_permitted"] == 0
    assert "artifact_sha256" not in actual.stdout
    assert "prompt" not in actual.stdout
