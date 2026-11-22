"""ML.5.1 offline metadata and revocation tests; never use customer content."""

from copy import deepcopy

import pytest

from core.ml_training_example_contract import (
    LABELS,
    assess_training_example_metadata,
    plan_revocation_impact,
)


@pytest.fixture
def synthetic():
    return {
        "example_id": "a" * 32,
        "family_id": "b" * 32,
        "source_id": "c" * 32,
        "source_version": "source-v1",
        "origin": "synthetic",
        "scope_type": "synthetic",
        "scope_id": "d" * 32,
        "original_label": "general",
        "corrected_label": "tools",
        "correction_event_id": "e" * 32,
        "outcome_evidence_id": "f" * 32,
        "consent_state": "not_applicable",
        "consent_receipt_id": None,
        "classifier_version": "classifier-v1",
        "raw_content_stored": False,
    }


def test_labels_align_with_existing_ml2_intent_contract():
    from evals.ml2_intent_cases import CLASSES

    assert frozenset(CLASSES) == LABELS


def test_synthetic_candidate_requires_separate_review(synthetic):
    before = deepcopy(synthetic)
    report = assess_training_example_metadata(synthetic)
    assert report["status"] == "synthetic_metadata_for_review_only"
    assert report["metadata_structure_valid"] is True
    assert report["ready_for_training"] is False
    assert report["training_permitted"] is False
    assert report["data_written"] is False
    assert report["model_updated"] is False
    assert report["consent_independently_verified"] is False
    assert report["correction_independently_verified"] is False
    assert report["outcome_independently_verified"] is False
    assert synthetic == before


def test_consent_receipt_reference_cannot_be_treated_as_verified_consent(synthetic):
    case = dict(synthetic)
    case.update(
        origin="consented",
        scope_type="account",
        consent_state="explicit_reported",
        consent_receipt_id="1" * 32,
    )
    report = assess_training_example_metadata(case)
    assert report["status"] == "consent_metadata_pending_trusted_review"
    assert report["metadata_structure_valid"]
    assert report["consent_independently_verified"] is False
    assert report["training_permitted"] is False
    assert report["ready_for_training"] is False


@pytest.mark.parametrize(
    "field,bad_value,reason",
    [
        ("source_id", "customer@example.com", "invalid_opaque_reference"),
        ("scope_id", "tenant-alice", "invalid_opaque_reference"),
        ("family_id", "123", "invalid_opaque_reference"),
        ("correction_event_id", "", "invalid_opaque_reference"),
        ("outcome_evidence_id", None, "invalid_opaque_reference"),
        ("source_version", "../../secret", "invalid_version"),
        ("classifier_version", "qwen\ntraining", "invalid_version"),
        ("original_label", "inventory", "missing_explicit_label_correction"),
        ("corrected_label", "general", "missing_explicit_label_correction"),
        ("original_label", 1, "invalid_label"),
        ("origin", "customer_chat", "unapproved_origin"),
        ("raw_content_stored", True, "raw_content_forbidden"),
        ("consent_receipt_id", "1" * 32, "synthetic_scope_or_consent_mismatch"),
        ("consent_state", "explicit_reported", "synthetic_scope_or_consent_mismatch"),
        ("scope_type", "account", "synthetic_scope_or_consent_mismatch"),
    ],
)
def test_invalid_metadata_is_not_promoted(synthetic, field, bad_value, reason):
    case = dict(synthetic)
    case[field] = bad_value
    report = assess_training_example_metadata(case)
    assert report["status"] == "blocked"
    assert report["reason_code"] == reason
    assert report["training_permitted"] is False


@pytest.mark.parametrize(
    "extra,value",
    [
        ("prompt", "O conteudo original nao pode ser guardado"),
        ("raw_answer", "Resposta com dados de empresa"),
        ("email", "pessoa@example.com"),
        ("access_token", "token"),
        ("user_message", "texto de usuario"),
    ],
)
def test_unexpected_content_fields_fail_closed_and_are_not_echoed(synthetic, extra, value):
    case = dict(synthetic)
    case[extra] = value
    report = assess_training_example_metadata(case)
    assert report["reason_code"] == "unexpected_or_missing_fields"
    assert value not in str(report)
    assert report["data_written"] is False


def test_missing_correction_and_outcome_reference_rejected(synthetic):
    case = dict(synthetic)
    del case["outcome_evidence_id"]
    assert assess_training_example_metadata(case)["status"] == "blocked"


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"origin": "consented"}, "unverified_consent_metadata"),
        (
            {"origin": "consented", "scope_type": "account"},
            "unverified_consent_metadata",
        ),
        (
            {
                "origin": "consented",
                "scope_type": "account",
                "consent_state": "explicit_reported",
            },
            "unverified_consent_metadata",
        ),
    ],
)
def test_no_implicit_consent_from_source_label(synthetic, change, expected):
    report = assess_training_example_metadata(synthetic | change)
    assert report["reason_code"] == expected
    assert report["training_permitted"] is False


def test_source_or_consent_revocation_fails_closed(synthetic):
    revoked_source = assess_training_example_metadata(
        synthetic, revoked_sources=frozenset({"c" * 32})
    )
    assert revoked_source["reason_code"] == "revoked_or_retired_lineage"
    consented = synthetic | {
        "origin": "consented",
        "scope_type": "account",
        "consent_state": "explicit_reported",
        "consent_receipt_id": "1" * 32,
    }
    revoked_consent = assess_training_example_metadata(
        consented, revoked_consent_receipts=frozenset({"1" * 32})
    )
    assert revoked_consent["reason_code"] == "revoked_or_retired_lineage"
    assert not revoked_consent["training_permitted"]


def test_retired_classifier_version_blocks_candidate(synthetic):
    result = assess_training_example_metadata(
        synthetic, retired_classifier_versions=frozenset({"classifier-v1"})
    )
    assert result["reason_code"] == "revoked_or_retired_lineage"


def test_invalid_top_level_types_never_crash_or_write(synthetic):
    for payload in (None, [], "text", 23, {"source": "wrong"}):
        result = assess_training_example_metadata(payload)
        assert result["status"] == "blocked"
        assert result["data_written"] is False


def test_revocation_plans_transitive_model_quarantine_without_mutation():
    examples = {
        "a" * 32: ("classifier-v3", "classifier-v4"),
        "b" * 32: ["classifier-v4", "classifier-v5"],
    }
    before = deepcopy(examples)
    report = plan_revocation_impact(examples, revoked_example_ids=frozenset({"a" * 32, "b" * 32}))
    assert report["model_versions_requiring_quarantine"] == [
        "classifier-v3",
        "classifier-v4",
        "classifier-v5",
    ]
    assert report["model_versions_requiring_quarantine_count"] == 3
    assert report["requires_retraining_or_verified_rollback"] is True
    assert report["files_changed"] is False
    assert report["models_updated"] is False
    assert examples == before


def test_revocation_without_known_lineage_does_not_claim_automatic_unlearning():
    report = plan_revocation_impact({}, revoked_example_ids=frozenset({"a" * 32}))
    assert report["model_versions_requiring_quarantine"] == []
    assert report["models_updated"] is False
    assert report["training_permitted"] is False


@pytest.mark.parametrize(
    "lineage,revoked",
    [
        ({"customer-email": ["classifier-v1"]}, frozenset({"a" * 32})),
        ({"a" * 32: ["../../model"]}, frozenset({"a" * 32})),
        ({"a" * 32: ["classifier-v1"]}, {"a" * 32}),
        ({"a" * 32: "classifier-v1"}, frozenset({"a" * 32})),
    ],
)
def test_untrusted_lineage_references_fail_closed(lineage, revoked):
    with pytest.raises(ValueError):
        plan_revocation_impact(lineage, revoked_example_ids=revoked)


def test_unknown_revoked_example_requires_lineage_reconciliation():
    report = plan_revocation_impact({}, revoked_example_ids=frozenset({"a" * 32}))
    assert report["lineage_complete"] is False
    assert report["requires_manual_lineage_reconciliation"] is True
    assert report["requires_retraining_or_verified_rollback"] is True
    assert report["models_updated"] is False


def test_revoked_example_metadata_cannot_become_eligible(synthetic):
    report = assess_training_example_metadata(synthetic, revoked_example_ids=frozenset({"a" * 32}))
    assert report["reason_code"] == "revoked_or_retired_lineage"
    assert report["training_permitted"] is False
