"""ML.5.2 read-only split audit of the *already observed* ML.2 synthetic set.

This is a development diagnostic, NOT an independently reviewed holdout or
training dataset. By default no audit runs. Never reads real customer messages.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.message_intent import normalize_text  # noqa: E402
from core.ml_dataset_partition_audit import audit_synthetic_splits  # noqa: E402


def _id(kind: str, text: str) -> str:
    return hashlib.sha256((kind + "\0" + text).encode("utf-8")).hexdigest()


def observed_ml2_synthetic_metadata() -> tuple[dict, ...]:
    from evals.ml2_intent_cases import all_cases

    rows: list[dict] = []
    for case in all_cases():
        # The text is used ONLY in memory to compute an exact normalized
        # fingerprint, and is never returned, persisted or logged.
        family = _id("family", case.family)
        rows.append(
            {
                "id": case.id,
                "origin": "synthetic",
                "label": case.label,
                "split": case.split,
                "family_id": family,
                "template_id": _id("template", case.family),
                "conversation_id": _id("conversation", case.family),
                "subject_id": _id("synthetic-virtual-subject", case.family),
                "text_sha256": _id("normalized-text", normalize_text(case.text)),
            }
        )
    return tuple(rows)


def run_offline() -> dict:
    report = audit_synthetic_splits(observed_ml2_synthetic_metadata())
    report.update(
        dataset="ml2_synthetic_preexisting_observed",
        original_text_in_report=False,
        synthetic_virtual_group_ids_only=True,
        new_holdout_created=False,
        source_sha256=hashlib.sha256((ROOT / "evals/ml2_intent_cases.py").read_bytes()).hexdigest(),
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.run_offline:
        print("ML.5.2 split audit did not run. Use --run-offline (synthetic only).")
        return 0
    print(json.dumps(run_offline(), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
