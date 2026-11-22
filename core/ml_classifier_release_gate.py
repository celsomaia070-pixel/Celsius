"""ML.5.3 offline release-candidate audit; never activates or loads classifiers.

Evaluates *claimed* synthetic evaluation metadata against a fixed no-regression
floor. It does not authenticate provenance, independent labels, user consent,
model file integrity, or a tested rollback. No output permits promotion.
"""

from __future__ import annotations

import math
import re

from core.ml_training_example_contract import LABELS

_SHA = re.compile(r"[0-9a-f]{64}\Z")
_VERSION = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}\Z")
_MODEL_FIELDS = frozenset(
    {
        "version",
        "artifact_sha256",
        "train_sha256",
        "validation_sha256",
        "test_sha256",
        "trainer_version",
        "seed",
        "license_id",
        "metrics",
    }
)
_METRIC_FIELDS = frozenset({"n", "macro_f1", "critical_errors", "recall", "support"})


def _valid_metrics(value: object) -> bool:
    if not isinstance(value, dict) or set(value) != _METRIC_FIELDS:
        return False
    if (
        type(value["n"]) is not int
        or value["n"] <= 0
        or type(value["critical_errors"]) is not int
        or value["critical_errors"] < 0
        or value["critical_errors"] > value["n"]
        or type(value["macro_f1"]) not in (float, int)
        or not math.isfinite(value["macro_f1"])
        or not 0 <= value["macro_f1"] <= 1
    ):
        return False
    if not isinstance(value["recall"], dict) or set(value["recall"]) != LABELS:
        return False
    if not isinstance(value["support"], dict) or set(value["support"]) != LABELS:
        return False
    if any(
        type(value["recall"][label]) not in (float, int)
        or not math.isfinite(value["recall"][label])
        or not 0 <= value["recall"][label] <= 1
        or type(value["support"][label]) is not int
        or value["support"][label] < 1
        for label in LABELS
    ):
        return False
    return sum(value["support"].values()) == value["n"]


def _valid_model(value: object) -> bool:
    if not isinstance(value, dict) or set(value) != _MODEL_FIELDS:
        return False
    if not all(
        isinstance(value[field], str) and _SHA.fullmatch(value[field])
        for field in ("artifact_sha256", "train_sha256", "validation_sha256", "test_sha256")
    ):
        return False
    if not all(
        isinstance(value[field], str) and _VERSION.fullmatch(value[field])
        for field in ("version", "trainer_version", "license_id")
    ):
        return False
    if type(value["seed"]) is not int or not 0 <= value["seed"] < 2**32:
        return False
    if len({value["train_sha256"], value["validation_sha256"], value["test_sha256"]}) != 3:
        return False
    return _valid_metrics(value["metrics"])


def audit_ml53_release_candidate(
    *,
    candidate: object,
    baseline: object,
    revoked_dataset_hashes: frozenset[str] = frozenset(),
    quarantined_artifact_hashes: frozenset[str] = frozenset(),
    minimum_test_support_per_class: int = 20,
) -> dict:
    """Compute an untrusted-metadata preflight; never a release decision.

    Returns aggregate reason codes only. Even a clean comparison is not a
    verifiable approval or signed capability. Runtime checks, provenance,
    independent holdout and an actually rehearsed rollback remain mandatory.
    """
    result = {
        "status": "blocked",
        "reason_codes": [],
        "metadata_quality_floor_met": False,
        "provenance_authenticated": False,
        "independent_holdout_verified": False,
        "rollback_performed": False,
        "rollback_integrity_verified": False,
        "candidate_promotion_permitted": False,
        "production_routing_changed": False,
        "model_loaded": False,
        "model_trained": False,
        "files_written": False,
    }
    if (
        not _valid_model(candidate)
        or not _valid_model(baseline)
        or type(minimum_test_support_per_class) is not int
        or minimum_test_support_per_class < 1
        or type(revoked_dataset_hashes) is not frozenset
        or type(quarantined_artifact_hashes) is not frozenset
        or not all(
            isinstance(v, str) and _SHA.fullmatch(v)
            for v in revoked_dataset_hashes | quarantined_artifact_hashes
        )
    ):
        return result | {"reason_codes": ["invalid_release_metadata"]}

    reasons = []
    if (
        candidate["version"] == baseline["version"]
        or candidate["artifact_sha256"] == baseline["artifact_sha256"]
    ):
        reasons.append("candidate_not_distinct_from_baseline")
    if candidate["test_sha256"] != baseline["test_sha256"]:
        reasons.append("comparison_holdout_not_identical")
    if (
        {candidate["train_sha256"], candidate["validation_sha256"], candidate["test_sha256"]}
        & revoked_dataset_hashes
        or candidate["artifact_sha256"] in quarantined_artifact_hashes
        or baseline["artifact_sha256"] in quarantined_artifact_hashes
    ):
        reasons.append("revoked_or_quarantined_lineage")
    current = candidate["metrics"]
    prior = baseline["metrics"]
    if current["n"] != prior["n"] or current["support"] != prior["support"]:
        reasons.append("different_evaluation_population")
    if min(current["support"].values()) < minimum_test_support_per_class:
        reasons.append("insufficient_per_class_test_support")
    if current["critical_errors"] != 0:
        reasons.append("critical_misrouting_detected")
    if current["macro_f1"] <= prior["macro_f1"]:
        reasons.append("no_macro_f1_improvement")
    if any(current["recall"][label] < prior["recall"][label] for label in LABELS):
        reasons.append("per_class_recall_regression")

    return result | {
        "status": "metadata_candidate_for_external_review" if not reasons else "blocked",
        "reason_codes": sorted(reasons),
        "metadata_quality_floor_met": not bool(reasons),
        # Baseline is only a *claimed* artifact reference, not a proven
        # available or integrity-checked rollback checkpoint.
        "rollback_baseline_version": baseline["version"],
        "rollback_baseline_sha256": baseline["artifact_sha256"],
    }


def plan_ml53_rollback(
    *,
    current_version: str,
    target_version: str,
    last_verified_baseline: object,
    quarantined_artifact_hashes: frozenset[str] = frozenset(),
) -> dict:
    """Return only a conservative rollback *plan*; never perform any writes."""
    blocked = {
        "status": "blocked",
        "rollback_performed": False,
        "pointer_changed": False,
        "model_loaded": False,
        "activation_permitted": False,
    }
    if (
        not _valid_model(last_verified_baseline)
        or not isinstance(current_version, str)
        or not _VERSION.fullmatch(current_version)
        or not isinstance(target_version, str)
        or not _VERSION.fullmatch(target_version)
        or not isinstance(quarantined_artifact_hashes, frozenset)
        or not all(isinstance(v, str) and _SHA.fullmatch(v) for v in quarantined_artifact_hashes)
    ):
        return blocked | {"reason_code": "invalid_rollback_metadata"}
    if current_version == target_version or target_version != last_verified_baseline["version"]:
        return blocked | {"reason_code": "target_not_pinned_to_baseline"}
    if last_verified_baseline["artifact_sha256"] in quarantined_artifact_hashes:
        return blocked | {"reason_code": "baseline_quarantined"}
    return blocked | {
        "status": "manual_rollback_preflight_required",
        "reason_code": "must_verify_artifact_and_runtime_permissions",
        "target_baseline_version": target_version,
        "target_baseline_sha256": last_verified_baseline["artifact_sha256"],
    }
