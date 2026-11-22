"""ML.5.2 metadata-only group leakage checks on synthetic examples."""

import hashlib
import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path

import pytest

from core.ml_dataset_partition_audit import SPLITS, audit_synthetic_splits
from core.ml_training_example_contract import LABELS
from scripts.benchmark_ml52_split_audit import (
    observed_ml2_synthetic_metadata,
    run_offline,
)


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@pytest.fixture
def synthetic():
    rows = []
    for split in SPLITS:
        for label in sorted(LABELS):
            key = f"{split}-{label}"
            rows.append(
                {
                    "id": key,
                    "origin": "synthetic",
                    "label": label,
                    "split": split,
                    "family_id": digest("family" + key),
                    "template_id": digest("template" + key),
                    "conversation_id": digest("conversation" + key),
                    "subject_id": digest("subject" + key),
                    "text_sha256": digest("text" + key),
                }
            )
    return rows


def test_valid_synthetic_groups_only_pass_as_unapproved_diagnostic(synthetic):
    before = deepcopy(synthetic)
    report = audit_synthetic_splits(synthetic)
    assert report["synthetic_examples"] == 15
    assert report["split_counts"] == {"train": 5, "val": 5, "test": 5}
    assert report["distinct_group_counts"]["subject_id"] == 15
    assert report["leakage_detected_with_declared_metadata"] is False
    assert report["near_paraphrase_leakage_excluded"] is False
    assert report["trusted_group_provenance_verified"] is False
    assert report["independent_holdout_approved"] is False
    assert report["human_review_verified"] is False
    assert report["training_permitted"] is False
    assert report["model_trained"] is False
    assert report["data_written"] is False
    assert synthetic == before


@pytest.mark.parametrize(
    "key", ["family_id", "template_id", "conversation_id", "subject_id", "text_sha256"]
)
def test_cross_split_same_group_or_text_hash_fails_closed(synthetic, key):
    # Same group/text in a different split, despite unique example IDs.
    synthetic[5][key] = synthetic[0][key]
    with pytest.raises(ValueError, match="leakage"):
        audit_synthetic_splits(synthetic)


def test_shared_group_within_one_split_is_allowed(synthetic):
    synthetic[1]["family_id"] = synthetic[0]["family_id"]
    synthetic[1]["conversation_id"] = synthetic[0]["conversation_id"]
    synthetic[1]["text_sha256"] = synthetic[0]["text_sha256"]
    result = audit_synthetic_splits(synthetic)
    assert result["synthetic_examples"] == 15


def test_leakage_detected_when_content_fingerprint_matches_but_family_differs(synthetic):
    synthetic[10]["text_sha256"] = synthetic[0]["text_sha256"]
    assert synthetic[10]["family_id"] != synthetic[0]["family_id"]
    with pytest.raises(ValueError, match="normalized_utterance"):
        audit_synthetic_splits(synthetic)


@pytest.mark.parametrize("bad", [None, [], "bad", {}, [1], [None]])
def test_invalid_or_empty_sets_fail_closed(bad):
    with pytest.raises(ValueError):
        audit_synthetic_splits(bad)


@pytest.mark.parametrize(
    "field,bad",
    [
        ("origin", "consented"),
        ("origin", "real_customer_conversation"),
        ("label", "approved"),
        ("split", "production"),
        ("family_id", None),
        ("template_id", "not_an_opaque_hash"),
        ("subject_id", 123),
        ("text_sha256", "not_a_sha256"),
        ("id", "customer@example.com"),
    ],
)
def test_untrusted_or_invalid_metadata_rejected(synthetic, field, bad):
    synthetic[0][field] = bad
    with pytest.raises(ValueError):
        audit_synthetic_splits(synthetic)


def test_no_raw_text_or_secret_fields_allowed(synthetic):
    synthetic[0]["raw_text"] = "PRIVATE_FAKE_EXAMPLE_DO_NOT_REPORT"
    with pytest.raises(ValueError, match="metadata"):
        audit_synthetic_splits(synthetic)


def test_missing_provenance_field_fails_closed(synthetic):
    del synthetic[0]["conversation_id"]
    with pytest.raises(ValueError, match="metadata"):
        audit_synthetic_splits(synthetic)


def test_duplicate_ids_even_in_different_splits_fail_closed(synthetic):
    synthetic[10]["id"] = synthetic[0]["id"]
    with pytest.raises(ValueError, match="Duplicate"):
        audit_synthetic_splits(synthetic)


def test_missing_split_or_label_fails_closed(synthetic):
    rows_without_test = [row for row in synthetic if row["split"] != "test"]
    with pytest.raises(ValueError, match="Empty split"):
        audit_synthetic_splits(rows_without_test)
    rows_without_control = [row for row in synthetic if row["label"] != "control"]
    with pytest.raises(ValueError, match="Missing intent class"):
        audit_synthetic_splits(rows_without_control)


def test_real_ml2_observed_synthetic_metadata_has_no_declared_cross_split_leakage():
    items = observed_ml2_synthetic_metadata()
    report = run_offline()
    assert len(items) == report["synthetic_examples"]
    assert len(items) == 100
    assert set(report["split_counts"]) == set(SPLITS)
    assert all(report["split_counts"][split] > 0 for split in SPLITS)
    assert report["new_holdout_created"] is False
    assert report["synthetic_virtual_group_ids_only"] is True
    assert report["independent_holdout_approved"] is False
    assert report["human_review_verified"] is False
    assert not any(k in report for k in ("text", "prompts", "examples"))


def test_executable_defaults_to_safe_noop_and_outputs_aggregates_only():
    root = Path(__file__).resolve().parents[1]
    script = root / "scripts/benchmark_ml52_split_audit.py"
    base = [sys.executable, str(script)]
    noop = subprocess.run(base, cwd=root, capture_output=True, text=True, timeout=15)
    assert noop.returncode == 0, noop.stderr
    assert "did not run" in noop.stdout
    actual = subprocess.run(
        base + ["--run-offline"], cwd=root, capture_output=True, text=True, timeout=15
    )
    assert actual.returncode == 0, actual.stderr
    report = json.loads(actual.stdout)
    assert report["synthetic_examples"] == 100
    assert report["data_written"] is False
    assert report["model_trained"] is False
    assert report["training_permitted"] is False
    assert "Oi Celsius!" not in actual.stdout


@pytest.mark.parametrize("bad_label", [[], {}, {"secret": "fake"}, None])
def test_malformed_unhashable_label_fails_closed_without_unhandled_exception(synthetic, bad_label):
    synthetic[0]["label"] = bad_label
    with pytest.raises(ValueError, match="Invalid split or label"):
        audit_synthetic_splits(synthetic)
