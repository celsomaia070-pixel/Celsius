"""Inert, local intake of human review annotations for a synthetic RAG corpus.

This validates provenance and structural consistency, never semantic truth or
the identity/independence of the reviewer. No model or product setting is used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from datetime import date
from pathlib import Path

from core.file_security import restrict_private_file, validate_managed_path
from core.json_persistence import locked_path
from evals.rag_corpus import validate_corpus

_NEGATIVE_KINDS = frozenset({"missing_fact", "foreign_only", "no_source", "contradiction"})
_DECISIONS = frozenset({"answerable", "unanswerable", "inconclusive"})
_ATTESTATIONS = ("participated_in_method", "authored_or_adjusted_cases", "saw_proposed_labels")


def _text(value, label: str, maximum: int = 4000) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > maximum:
        raise ValueError(f"Invalid {label}.")
    return value.strip()


def template_for(corpus: dict) -> dict:
    summary = validate_corpus(corpus)
    if corpus["origin"] != "synthetic":
        raise ValueError("Only declared synthetic corpora may be exported.")
    return {
        "schema_version": 1,
        "dataset_id": summary["dataset_id"],
        "corpus_sha256": summary["sha256"],
        "reviewer": "",
        "reviewed_on": "",
        "participated_in_method": None,
        "authored_or_adjusted_cases": None,
        "saw_proposed_labels": None,
        "cases": [
            {
                "case_id": item["id"],
                "decision": None,
                "source_ids": [],
                "evidence": [],
                "negative_kind": None,
                "rationale": "",
            }
            for item in corpus["cases"]
        ],
    }


def assess_review(corpus: dict, review: dict) -> dict:
    """Assess a completed review, not its truth, signature or independence."""
    summary = validate_corpus(corpus)
    if corpus["origin"] != "synthetic":
        raise ValueError("Only declared synthetic corpora may be reviewed.")
    if (
        not isinstance(review, dict)
        or type(review.get("schema_version")) is not int
        or review["schema_version"] != 1
    ):
        raise ValueError("Review schema_version must equal 1.")
    if review.get("dataset_id") != summary["dataset_id"]:
        raise ValueError("Review dataset_id does not match the corpus.")
    if review.get("corpus_sha256") != summary["sha256"]:
        raise ValueError("Review hash does not match the current corpus.")
    _text(review.get("reviewer"), "reviewer", maximum=200)
    date_string = _text(review.get("reviewed_on"), "reviewed_on", maximum=10)
    try:
        reviewed_date = date.fromisoformat(date_string)
    except ValueError as exc:
        raise ValueError("Review date must be an ISO calendar date.") from exc
    if reviewed_date.isoformat() != date_string:
        raise ValueError("Review date must use YYYY-MM-DD.")
    for name in _ATTESTATIONS:
        if type(review.get(name)) is not bool:
            raise ValueError(f"{name} must be an explicit boolean declaration.")
    declarations_clear = all(review[name] is False for name in _ATTESTATIONS)

    entries = review.get("cases")
    expected_cases = {item["id"]: item for item in corpus["cases"]}
    documents = {item["id"]: item for item in corpus["documents"]}
    if not isinstance(entries, list) or len(entries) != len(expected_cases):
        raise ValueError("Review must contain exactly one entry for each case.")

    observed_ids: set[str] = set()
    disagreements: list[str] = []
    inconclusives: list[str] = []
    unsupported_claims: list[str] = []
    stale_source_claims: list[str] = []
    source_differences: list[str] = []
    lifecycle = corpus.get("lifecycle", {})
    unavailable_sources = set().union(*(set(ids) for ids in lifecycle.values()))
    for item in entries:
        if not isinstance(item, dict):
            raise ValueError("Review entry must be an object.")
        case_id = item.get("case_id")
        if not isinstance(case_id, str) or case_id not in expected_cases or case_id in observed_ids:
            raise ValueError("Review contains an unknown or duplicated case_id.")
        observed_ids.add(case_id)
        case = expected_cases[case_id]
        decision = item.get("decision")
        if not isinstance(decision, str) or decision not in _DECISIONS:
            raise ValueError(f"{case_id}: decision must be explicit.")
        _text(item.get("rationale"), f"{case_id}.rationale")
        sources = item.get("source_ids")
        evidence = item.get("evidence")
        if not isinstance(sources, list) or not isinstance(evidence, list):
            raise ValueError(f"{case_id}: source_ids/evidence must be lists.")
        if any(not isinstance(source, str) for source in sources):
            raise ValueError(f"{case_id}: source IDs must be strings.")
        if len(sources) != len(set(sources)):
            raise ValueError(f"{case_id}: duplicate source IDs.")
        if any(source not in documents for source in sources):
            raise ValueError(f"{case_id}: source IDs must exist in this corpus.")
        cited_sources = set()
        for quote in evidence:
            if not isinstance(quote, dict) or quote.get("document_id") not in sources:
                raise ValueError(f"{case_id}: evidence must cite a listed source.")
            document_id = quote["document_id"]
            excerpt = _text(quote.get("quote"), f"{case_id}.quote", maximum=100_000)
            if excerpt not in documents[document_id]["text"]:
                raise ValueError(f"{case_id}: quote is not literal in its source.")
            cited_sources.add(document_id)
        if decision == "answerable":
            if item.get("negative_kind") is not None:
                raise ValueError(f"{case_id}: answerable decision cannot have a negative category.")
            if not sources or cited_sources != set(sources):
                raise ValueError(f"{case_id}: answerable cases require quoted evidence per source.")
        elif decision == "unanswerable":
            if item.get("negative_kind") not in _NEGATIVE_KINDS:
                raise ValueError(f"{case_id}: unanswerable requires a valid negative category.")
            if cited_sources != set(sources):
                raise ValueError(f"{case_id}: each listed source requires a literal quote.")
        else:
            if item.get("negative_kind") is not None or sources or evidence:
                raise ValueError(
                    f"{case_id}: inconclusive must have no asserted category/evidence."
                )
            inconclusives.append(case_id)

        # Both positive and negative reviews can cite sources. Even when a
        # foreign/unavailable source merely explains an abstention, it must
        # be surfaced for human reconciliation rather than silently cleared.
        if any(documents[name]["owner_id"] != case["owner_id"] for name in sources):
            unsupported_claims.append(case_id)
        if any(name in unavailable_sources for name in sources):
            stale_source_claims.append(case_id)

        original_decision = "answerable" if case["answerable"] else "unanswerable"
        if decision != "inconclusive" and (
            decision != original_decision
            or (decision == "unanswerable" and item["negative_kind"] != case.get("negative_kind"))
        ):
            disagreements.append(case_id)
        if decision == "answerable" and set(sources) != set(case["expected_document_ids"]):
            source_differences.append(case_id)

    review_hash = hashlib.sha256(
        json.dumps(review, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "dataset_id": summary["dataset_id"],
        "corpus_sha256": summary["sha256"],
        "review_sha256": review_hash,
        "case_count": len(entries),
        "reviewed_on": date_string,
        "self_declared_no_prior_participation_or_labels": declarations_clear,
        "decision_or_category_disagreements": sorted(disagreements),
        "expected_source_differences": sorted(source_differences),
        "inconclusive_cases": sorted(inconclusives),
        "unauthorized_source_claims": sorted(unsupported_claims),
        "unavailable_source_claims": sorted(stale_source_claims),
        "requires_manual_reconciliation": bool(
            disagreements
            or source_differences
            or inconclusives
            or unsupported_claims
            or stale_source_claims
            or not declarations_clear
        ),
        "identity_authenticated": False,
        "independent_review_verified": False,
        "semantic_sufficiency_verified": False,
        "quality_gate_approved": False,
        "executed": False,
    }


def _load_limited(path: Path) -> dict:
    with path.open("rb") as stream:
        payload = stream.read(2_000_001)
    if len(payload) > 2_000_000:
        raise ValueError("File exceeds the 2 MB review intake limit.")
    value = json.loads(payload.decode("utf-8"))
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object.")
    return value


def _write_once(output: Path, payload: dict) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with locked_path(output):
        if output.exists():
            raise ValueError("Output exists; choose a new version instead of overwriting.")
        descriptor, temporary = tempfile.mkstemp(dir=output.parent, suffix=".tmp")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                restrict_private_file(Path(temporary))
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            # Hard links are atomic create-if-absent on the same filesystem.
            # Unlike os.replace, this refuses to clobber a file created by a
            # noncooperating writer after our output.exists() check.
            os.link(temporary, output)
        finally:
            Path(temporary).unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true")
    mode.add_argument("--review", type=Path)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    corpus_path = validate_managed_path(root / args.corpus, data_root=root / ".tmp/ml329")
    output = validate_managed_path(root / args.output, data_root=root / ".tmp/ml-review")
    corpus = _load_limited(corpus_path)
    if args.template:
        payload = template_for(corpus)
    else:
        review_path = validate_managed_path(root / args.review, data_root=root / ".tmp/ml-review")
        payload = assess_review(corpus, _load_limited(review_path))
    _write_once(output, payload)
    print({key: payload[key] for key in ("dataset_id", "corpus_sha256")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
