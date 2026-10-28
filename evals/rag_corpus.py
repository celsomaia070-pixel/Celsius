"""Validate a reviewed retrieval corpus structurally; never certify its truth."""

from __future__ import annotations

import hashlib
import json
from collections import Counter

from core.message_intent import normalize_text


def _text(value, field, *, limit=100_000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Invalid {field}.")
    return value


def validate_corpus(payload):
    if not isinstance(payload, dict) or type(payload.get("schema_version")) is not int:
        raise ValueError("Integer schema_version required.")
    if payload["schema_version"] != 1:
        raise ValueError("Unsupported corpus schema.")
    _text(payload.get("dataset_id"), "dataset_id", limit=128)
    if payload.get("review_state") not in {"draft", "reviewed"}:
        raise ValueError("Explicit review_state required.")
    if payload.get("origin") not in {"synthetic", "authorized_redacted"}:
        raise ValueError("Explicit data origin required.")
    reviewers = payload.get("reviewers")
    if not isinstance(reviewers, list) or any(
        not isinstance(x, str) or not x.strip() for x in reviewers
    ):
        raise ValueError("Reviewer identifiers must be explicit.")
    if payload["review_state"] == "reviewed" and not reviewers:
        raise ValueError("Reviewed corpus requires reviewer identifiers.")
    documents, cases = payload.get("documents"), payload.get("cases")
    if not isinstance(documents, list) or not 1 <= len(documents) <= 1000:
        raise ValueError("Expected 1..1000 documents.")
    if not isinstance(cases, list) or not 4 <= len(cases) <= 5000:
        raise ValueError("Expected 4..5000 cases.")
    by_id = {}
    for doc in documents:
        if not isinstance(doc, dict):
            raise ValueError("Invalid document record.")
        name = _text(doc.get("id"), "document id", limit=128)
        _text(doc.get("owner_id"), "document owner", limit=128)
        _text(doc.get("text"), "document text")
        if name in by_id:
            raise ValueError("Duplicate document id.")
        by_id[name] = doc
    ids, questions, families = set(), set(), {}
    counts = Counter()
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError("Invalid case record.")
        item_id = _text(case.get("id"), "case id", limit=128)
        question = _text(case.get("question"), "question", limit=10_000)
        normalized = normalize_text(question)
        if not normalized or item_id in ids or normalized in questions:
            raise ValueError("Duplicate case or normalized question.")
        ids.add(item_id)
        questions.add(normalized)
        split = case.get("split")
        if split not in {"calibration", "test"}:
            raise ValueError("Invalid split.")
        family = _text(case.get("family"), "family", limit=128)
        if families.setdefault(family, split) != split:
            raise ValueError("Semantic family crosses splits.")
        owner = _text(case.get("owner_id"), "case owner", limit=128)
        _text(case.get("rationale"), "rationale", limit=10_000)
        answerable = case.get("answerable")
        expected, evidence = case.get("expected_document_ids"), case.get("evidence")
        if (
            type(answerable) is not bool
            or not isinstance(expected, list)
            or not isinstance(evidence, list)
        ):
            raise ValueError("Explicit labels and evidence required.")
        if any(not isinstance(x, str) for x in expected) or len(set(expected)) != len(expected):
            raise ValueError("Invalid expected document IDs.")
        if answerable != bool(expected):
            raise ValueError("Answerability conflicts with expected sources.")
        for name in expected:
            if name not in by_id or by_id[name]["owner_id"] != owner:
                raise ValueError("Expected source missing or belongs to another account.")
        supported = set()
        for item in evidence:
            if not isinstance(item, dict):
                raise ValueError("Invalid evidence.")
            name = item.get("document_id")
            quote = _text(item.get("quote"), "evidence quote")
            if (
                not isinstance(name, str)
                or name not in expected
                or quote not in by_id[name]["text"]
            ):
                raise ValueError("Evidence must quote an expected source verbatim.")
            supported.add(name)
        if supported != set(expected):
            raise ValueError("Every expected source requires a supporting passage.")
        if not answerable and case.get("negative_kind") not in {
            "missing_fact",
            "foreign_only",
            "no_source",
            "contradiction",
        }:
            raise ValueError("Negative case requires a category.")
        counts[f"{split}:{'answerable' if answerable else 'unanswerable'}"] += 1
    if any(
        counts[f"{split}:{label}"] == 0
        for split in ("calibration", "test")
        for label in ("answerable", "unanswerable")
    ):
        raise ValueError("Each split requires answerable and unanswerable cases.")
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "schema_version": 1,
        "dataset_id": payload["dataset_id"],
        "sha256": digest,
        "documents": len(documents),
        "cases": len(cases),
        "counts": dict(counts),
        "structure_valid": True,
        "review_state_declared": payload["review_state"],
        "review_attestation_independently_verified": False,
        "semantic_evidence_sufficiency_verified": False,
        "quality_gate_approved": False,
    }
