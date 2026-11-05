"""ML.5.1 metadata contract for training example *candidates*, never training data.

Pure, side-effect-free validation.  Input is NOT trusted proof of consent,
correction, verified outcome, or ownership.  Caller must independently check
the original trusted records before future promotion.  Raw content is forbidden.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

LABELS = frozenset({"conversation", "general", "tools", "task", "control"})
OPAQUE_ID = re.compile(r"[0-9a-f]{32}\Z")
VERSION = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
FIELDS = frozenset(
    {
        "example_id",
        "family_id",
        "source_id",
        "source_version",
        "origin",
        "scope_type",
        "scope_id",
        "original_label",
        "corrected_label",
        "correction_event_id",
        "outcome_evidence_id",
        "consent_state",
        "consent_receipt_id",
        "classifier_version",
        "raw_content_stored",
    }
)


def _opaque(value: object) -> bool:
    return isinstance(value, str) and OPAQUE_ID.fullmatch(value) is not None


def _version(value: object) -> bool:
    return isinstance(value, str) and VERSION.fullmatch(value) is not None


def assess_training_example_metadata(
    candidate: object,
    *,
    revoked_sources: frozenset[str] = frozenset(),
    revoked_example_ids: frozenset[str] = frozenset(),
    revoked_consent_receipts: frozenset[str] = frozenset(),
    retired_classifier_versions: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Reject raw data and revoked lineage, never authorize storage/training.

    Only the *shape* of references is checked. A supplied receipt identifier
    cannot authenticate actual consent or the author of a correction.
    """
    result: dict[str, Any] = {
        "status": "blocked",
        "reason_code": "invalid_metadata",
        "metadata_structure_valid": False,
        "consent_independently_verified": False,
        "correction_independently_verified": False,
        "outcome_independently_verified": False,
        "training_permitted": False,
        "raw_content_retained": False,
        "data_written": False,
        "model_updated": False,
        "ready_for_training": False,
    }

    def reject(reason: str) -> dict[str, Any]:
        return result | {"reason_code": reason}

    if type(candidate) is not dict or not all(type(k) is str for k in candidate):
        return reject("invalid_metadata")
    if set(candidate) != FIELDS:
        return reject("unexpected_or_missing_fields")
    if candidate["raw_content_stored"] is not False:
        return reject("raw_content_forbidden")
    for name in (
        "example_id",
        "family_id",
        "source_id",
        "scope_id",
        "correction_event_id",
        "outcome_evidence_id",
    ):
        if not _opaque(candidate[name]):
            return reject("invalid_opaque_reference")
    for name in ("source_version", "classifier_version"):
        if not _version(candidate[name]):
            return reject("invalid_version")
    original = candidate["original_label"]
    corrected = candidate["corrected_label"]
    if not isinstance(original, str) or not isinstance(corrected, str):
        return reject("invalid_label")
    if original not in LABELS or corrected not in LABELS or original == corrected:
        return reject("missing_explicit_label_correction")
    origin = candidate["origin"]
    if origin == "synthetic":
        if (
            candidate["scope_type"] != "synthetic"
            or candidate["consent_state"] != "not_applicable"
            or candidate["consent_receipt_id"] is not None
        ):
            return reject("synthetic_scope_or_consent_mismatch")
    elif origin == "consented":
        if (
            candidate["scope_type"] != "account"
            or candidate["consent_state"] != "explicit_reported"
            or not _opaque(candidate["consent_receipt_id"])
        ):
            return reject("unverified_consent_metadata")
    else:
        return reject("unapproved_origin")
    if (
        candidate["source_id"] in revoked_sources
        or candidate["example_id"] in revoked_example_ids
        or candidate["consent_receipt_id"] in revoked_consent_receipts
        or candidate["classifier_version"] in retired_classifier_versions
    ):
        return reject("revoked_or_retired_lineage")
    return result | {
        "status": (
            "synthetic_metadata_for_review_only"
            if origin == "synthetic"
            else "consent_metadata_pending_trusted_review"
        ),
        "reason_code": "trusted_verification_and_training_gates_pending",
        "metadata_structure_valid": True,
    }


def plan_revocation_impact(
    example_to_model_versions: object,
    *,
    revoked_example_ids: frozenset[str],
) -> dict[str, Any]:
    """Calculate a conservative quarantine plan; never change model files.

    The lineage mapping must be supplied by a trusted local version manifest,
    never by an LLM. Even removing data does not untrain an existing model.
    """
    if (
        not isinstance(example_to_model_versions, Mapping)
        or not isinstance(revoked_example_ids, frozenset)
        or not all(_opaque(key) for key in revoked_example_ids)
    ):
        raise ValueError("Invalid lineage reference set.")
    models: set[str] = set()
    for example_id, versions in example_to_model_versions.items():
        if not _opaque(example_id) or not isinstance(versions, (tuple, list, frozenset)):
            raise ValueError("Malformed lineage mapping.")
        if not all(_version(model) for model in versions):
            raise ValueError("Invalid derived model version.")
        if example_id in revoked_example_ids:
            models.update(versions)
    missing = revoked_example_ids - example_to_model_versions.keys()
    return {
        "status": "quarantine_plan_only",
        "revoked_example_count": len(revoked_example_ids),
        "lineage_complete": not missing,
        "unknown_revoked_example_count": len(missing),
        "requires_manual_lineage_reconciliation": bool(missing),
        "model_versions_requiring_quarantine": sorted(models),
        "model_versions_requiring_quarantine_count": len(models),
        "requires_retraining_or_verified_rollback": bool(models or missing),
        "files_changed": False,
        "models_loaded": False,
        "models_updated": False,
        "training_permitted": False,
    }
