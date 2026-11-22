"""Read-only check that a human-review receipt still matches its inputs.

This checks internal consistency only. It cannot authenticate a person,
establish independent authorship, approve semantic labels or freeze a test.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.file_security import validate_managed_path
from scripts.document_review_receipt import _load_limited, assess_review


def verify_chain(corpus: dict, review: dict, receipt: dict) -> dict:
    """Recompute the receipt from supplied inputs; never trust approval fields."""
    expected = assess_review(corpus, review)
    if not isinstance(receipt, dict) or receipt != expected:
        raise ValueError(
            "Review receipt does not match the current corpus and review; "
            "preserve originals and investigate instead of overwriting."
        )
    return {
        "dataset_id": expected["dataset_id"],
        "corpus_sha256": expected["corpus_sha256"],
        "review_sha256": expected["review_sha256"],
        "receipt_matches_current_inputs": True,
        "requires_manual_reconciliation": expected["requires_manual_reconciliation"],
        "identity_authenticated": False,
        "independent_review_verified": False,
        "semantic_sufficiency_verified": False,
        "ready_for_freeze": False,
        "quality_gate_approved": False,
        "executed": False,
        "status": "integrity_consistent_manual_gates_pending",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--review", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    corpus = validate_managed_path(root / args.corpus, data_root=root / ".tmp/ml329")
    review = validate_managed_path(root / args.review, data_root=root / ".tmp/ml-review")
    receipt = validate_managed_path(root / args.receipt, data_root=root / ".tmp/ml-review")
    if review.resolve() == receipt.resolve():
        raise ValueError("Review and receipt must be distinct files.")
    result = verify_chain(_load_limited(corpus), _load_limited(review), _load_limited(receipt))
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
