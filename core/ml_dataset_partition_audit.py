"""ML.5.2 offline-only split leakage audit for synthetic metadata.

No storage, model training, human review, or production use.  Group IDs are
declarations to audit, not verified provenance.  This deliberately does not
accept a user-data origin or full text.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping

from core.ml_training_example_contract import LABELS

SPLITS = ("train", "val", "test")
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_ID = re.compile(r"[a-z0-9][a-z0-9._/-]{0,95}\Z")
_FIELDS = frozenset(
    {
        "id",
        "origin",
        "label",
        "split",
        "family_id",
        "template_id",
        "conversation_id",
        "subject_id",
        "text_sha256",
    }
)
_GROUP_KEYS = ("family_id", "template_id", "conversation_id", "subject_id")


def audit_synthetic_splits(rows: object) -> dict:
    """Fail closed on declared group, normalized-text or metadata leakage.

    Checks are exact and structural only. Missing/forged group IDs, latent
    semantic equivalents, external corpora and human provenance remain unsolved.
    """
    if not isinstance(rows, (tuple, list)) or not 0 < len(rows) <= 100_000:
        raise ValueError("Need a bounded nonempty synthetic candidate set.")
    seen_ids: set[str] = set()
    splits: Counter[str] = Counter()
    labels: dict[str, Counter[str]] = {split: Counter() for split in SPLITS}
    owners: dict[str, dict[str, str]] = {key: {} for key in _GROUP_KEYS}
    text_splits: dict[str, str] = {}
    conflicts: Counter[str] = Counter()
    for row in rows:
        if not isinstance(row, Mapping) or set(row) != _FIELDS:
            raise ValueError("Invalid or incomplete synthetic split metadata.")
        if row["origin"] != "synthetic":
            raise ValueError("Customer or consented data not admitted to this auditor.")
        case_id = row["id"]
        label = row["label"]
        split = row["split"]
        if not isinstance(case_id, str) or not _ID.fullmatch(case_id):
            raise ValueError("Invalid example ID.")
        if case_id in seen_ids:
            raise ValueError("Duplicate example ID.")
        seen_ids.add(case_id)
        if (
            not isinstance(label, str)
            or label not in LABELS
            or not isinstance(split, str)
            or split not in SPLITS
        ):
            raise ValueError("Invalid split or label.")
        fingerprint = row["text_sha256"]
        if not isinstance(fingerprint, str) or not _HEX.fullmatch(fingerprint):
            raise ValueError("Invalid normalized-text fingerprint.")
        if fingerprint in text_splits and text_splits[fingerprint] != split:
            conflicts["normalized_utterance"] += 1
        text_splits.setdefault(fingerprint, split)
        for group_key in _GROUP_KEYS:
            group = row[group_key]
            if group is None:
                continue
            if not isinstance(group, str) or not _HEX.fullmatch(group):
                raise ValueError(f"Invalid opaque group reference: {group_key}.")
            owner = owners[group_key].setdefault(group, split)
            if owner != split:
                conflicts[group_key] += 1
        # A family identifier is mandatory: no ungrouped cases enter this gate.
        if row["family_id"] is None:
            raise ValueError("Missing semantic family ID.")
        splits[split] += 1
        labels[split][label] += 1

    # Group overlap creates leakage even when normalized text differs.
    if conflicts:
        raise ValueError("Synthetic split leakage detected: " + ", ".join(sorted(conflicts)))
    if any(splits[split] == 0 for split in SPLITS):
        raise ValueError("Empty split: train, val and test are all required.")
    if any(set(labels[split]) != LABELS for split in SPLITS):
        raise ValueError("Missing intent class in one or more splits.")
    return {
        "status": "synthetic_group_audit_only",
        "synthetic_examples": len(rows),
        "split_counts": {split: splits[split] for split in SPLITS},
        "class_counts_by_split": {
            split: {label: labels[split][label] for label in sorted(LABELS)} for split in SPLITS
        },
        "distinct_group_counts": {key: len(owners[key]) for key in _GROUP_KEYS},
        "leakage_detected_with_declared_metadata": False,
        "near_paraphrase_leakage_excluded": False,
        "trusted_group_provenance_verified": False,
        "independent_holdout_approved": False,
        "human_review_verified": False,
        "training_permitted": False,
        "model_trained": False,
        "data_written": False,
    }
