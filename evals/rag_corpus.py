"""Validate a reviewed retrieval corpus structurally; never certify its truth."""

from __future__ import annotations

import hashlib
import json
from collections import Counter

from core.message_intent import normalize_text

LIFECYCLE_KEYS = (
    "revoke_document_ids",
    "mutate_document_ids",
    "delete_document_ids",
    "revoke_after_retrieval_document_ids",
    "mutate_after_retrieval_document_ids",
    "delete_after_retrieval_document_ids",
)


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
    ids, questions, families, expected_splits = set(), set(), {}, {}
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
            expected_splits.setdefault(name, set()).add(split)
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
    expected_names = {name for case in cases for name in case.get("expected_document_ids", [])}
    lifecycle = payload.get("lifecycle", {})
    if not isinstance(lifecycle, dict):
        raise ValueError("Lifecycle must be an object.")
    if set(lifecycle) - set(LIFECYCLE_KEYS):
        raise ValueError("Unknown lifecycle field.")
    lifecycle_docs, lifecycle_summary = set(), {}
    for key in LIFECYCLE_KEYS:
        names = lifecycle.get(key, [])
        if not isinstance(names, list) or any(not isinstance(name, str) for name in names):
            raise ValueError("Lifecycle document IDs must be a list of strings.")
        if len(set(names)) != len(names):
            raise ValueError("Duplicate lifecycle document ID.")
        for name in names:
            if name not in by_id:
                raise ValueError("Lifecycle document missing.")
            if name in expected_names:
                raise ValueError("Lifecycle document cannot be expected.")
            if name in lifecycle_docs:
                raise ValueError("Lifecycle document declared more than once.")
            lifecycle_docs.add(name)
        if names:
            lifecycle_summary[key] = list(names)
    replacements = payload.get("replacements", {})
    if not isinstance(replacements, dict):
        raise ValueError("Replacements must be an object.")
    replacements_summary = {}
    for name, replacement in replacements.items():
        if not isinstance(name, str) or name not in by_id:
            raise ValueError("Replacement document missing.")
        if name not in lifecycle.get("mutate_document_ids", []):
            raise ValueError("Replacement requires a document declared for mutation.")
        if not isinstance(replacement, dict):
            raise ValueError("Invalid replacement record.")
        text = _text(replacement.get("text"), "replacement text")
        if text == by_id[name]["text"]:
            raise ValueError("Replacement text must differ from the original document.")
        effective_date = _text(
            replacement.get("effective_date"), "replacement effective date", limit=100
        )
        scope = _text(replacement.get("scope"), "replacement scope", limit=1000)
        replacements_summary[name] = {
            "effective_date": effective_date,
            "scope": scope,
            "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()
    split_texts = {
        split: {
            normalize_text(by_id[name]["text"])
            for name, splits in expected_splits.items()
            if split in splits
        }
        for split in ("calibration", "test")
    }
    return {
        "schema_version": 1,
        "dataset_id": payload["dataset_id"],
        "sha256": digest,
        "documents": len(documents),
        "cases": len(cases),
        "counts": dict(counts),
        "expected_sources_crossing_splits": sum(
            len(splits) > 1 for splits in expected_splits.values()
        ),
        "normalized_expected_texts_crossing_splits": len(
            split_texts["calibration"] & split_texts["test"]
        ),
        "lifecycle": lifecycle_summary,
        "replacements": replacements_summary,
        "structure_valid": True,
        "review_state_declared": payload["review_state"],
        "review_attestation_independently_verified": False,
        "semantic_evidence_sufficiency_verified": False,
        "quality_gate_approved": False,
    }


def preflight_independent_test(candidate, prior_corpora):
    """Flag normalized exact reuse; this cannot establish independence or novelty."""
    summary = validate_corpus(candidate)
    if not isinstance(prior_corpora, list) or not prior_corpora:
        raise ValueError("At least one previously observed corpus is required.")
    references = [validate_corpus(item) for item in prior_corpora]
    observed = {
        normalize_text(case["question"]) for corpus in prior_corpora for case in corpus["cases"]
    }
    test_questions = {
        normalize_text(case["question"]) for case in candidate["cases"] if case["split"] == "test"
    }
    overlap_count = len(test_questions & observed)
    observed_texts = {
        normalize_text(doc["text"]) for corpus in prior_corpora for doc in corpus["documents"]
    }
    observed_texts.update(
        normalize_text(replacement["text"])
        for corpus in prior_corpora
        for replacement in corpus.get("replacements", {}).values()
    )
    candidate_texts = [normalize_text(doc["text"]) for doc in candidate["documents"]]
    candidate_texts.extend(
        normalize_text(replacement["text"])
        for replacement in candidate.get("replacements", {}).values()
    )
    document_overlap_count = sum(text in observed_texts for text in candidate_texts)
    exact_reuse_checks_passed = all(
        (
            overlap_count == 0,
            document_overlap_count == 0,
            summary["expected_sources_crossing_splits"] == 0,
            summary["normalized_expected_texts_crossing_splits"] == 0,
        )
    )
    return {
        "dataset_id": summary["dataset_id"],
        "corpus_sha256": summary["sha256"],
        "lifecycle": summary["lifecycle"],
        "replacements": summary["replacements"],
        "expected_sources_crossing_splits": summary["expected_sources_crossing_splits"],
        "normalized_expected_texts_crossing_splits": summary[
            "normalized_expected_texts_crossing_splits"
        ],
        "prior_corpus_sha256": [item["sha256"] for item in references],
        "test_question_count": len(test_questions),
        "exact_question_overlap_count": overlap_count,
        "declared_review_state": summary["review_state_declared"],
        "exact_overlap_check_passed": overlap_count == 0,
        "normalized_document_overlap_count": document_overlap_count,
        "normalized_document_overlap_check_passed": document_overlap_count == 0,
        "exact_reuse_checks_passed": exact_reuse_checks_passed,
        "semantic_novelty_verified": False,
        "independent_human_review_verified": False,
        "test_frozen": False,
        "quality_gate_approved": False,
    }
