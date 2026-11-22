"""Read-only structural preflight before an external blind document review.

No encoder, answer generation, test freeze or quality approval happens here.
Exact reuse detection is not semantic novelty or author independence.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.file_security import validate_managed_path
from evals.rag_corpus import preflight_independent_test
from scripts.document_review_receipt import _load_limited
from scripts.prepare_document_review_bundle import verify_packet_against_corpus


def review_readiness(
    corpus_path: Path, packet_dir: Path, prior_paths: list[Path], root: Path
) -> dict:
    """Check packet/original consistency and exact reuse, without writing files."""
    data_root = root / ".tmp/ml329"
    corpus_path = validate_managed_path(corpus_path, data_root=data_root)
    prior_paths = [validate_managed_path(p, data_root=data_root) for p in prior_paths]
    if not 1 <= len(prior_paths) <= 20:
        raise ValueError("Supply between 1 and 20 previously observed corpora.")
    if len(set(prior_paths)) != len(prior_paths):
        raise ValueError("Prior corpora cannot be repeated.")
    packet = verify_packet_against_corpus(packet_dir, corpus_path, root)
    candidate = _load_limited(corpus_path)
    prior_corpora = [_load_limited(p) for p in prior_paths]
    overlap = preflight_independent_test(candidate, prior_corpora)
    # The candidate is read once when its review packet is verified and again
    # for the overlap check. A writer may replace it between those reads.
    # Never issue a positive preflight for a different corpus snapshot.
    if overlap["corpus_sha256"] != packet["corpus_sha256"]:
        raise ValueError("Corpus changed between packet verification and preflight checks.")
    return {
        "status": "manual_review_still_required"
        if overlap["exact_reuse_checks_passed"]
        else "exact_reuse_or_split_overlap_detected",
        "dataset_id": overlap["dataset_id"],
        "corpus_sha256": overlap["corpus_sha256"],
        "packet_matches_original_corpus": packet["packet_matches_original_corpus"],
        "prior_corpus_count": len(prior_paths),
        "prior_corpus_sha256": overlap["prior_corpus_sha256"],
        "exact_reuse_checks_passed": overlap["exact_reuse_checks_passed"],
        "exact_question_overlap_count": overlap["exact_question_overlap_count"],
        "normalized_document_overlap_count": overlap["normalized_document_overlap_count"],
        "expected_sources_crossing_splits": overlap["expected_sources_crossing_splits"],
        "normalized_expected_texts_crossing_splits": overlap[
            "normalized_expected_texts_crossing_splits"
        ],
        "semantic_novelty_verified": False,
        "independent_human_review_verified": False,
        "ready_for_freeze": False,
        "quality_gate_approved": False,
        "executed": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--packet-dir", type=Path, required=True)
    parser.add_argument("--prior", type=Path, action="append", default=[], required=True)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    result = review_readiness(
        root / args.corpus, root / args.packet_dir, [root / p for p in args.prior], root
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["exact_reuse_checks_passed"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
