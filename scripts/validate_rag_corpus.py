"""Validate an explicitly supplied corpus under .tmp/ml329; emit no source text."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate_file(source: Path, output: Path, prior_sources=(), *, freeze=False):
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json, locked_path
    from evals.rag_corpus import preflight_independent_test, validate_corpus

    root = Path(__file__).resolve().parents[1] / ".tmp/ml329"
    if len(prior_sources) > 20:
        raise ValueError("At most 20 prior corpora are supported.")
    source = validate_managed_path(source, data_root=root)
    output = validate_managed_path(output, data_root=root)
    prior_sources = [validate_managed_path(item, data_root=root) for item in prior_sources]
    if output.resolve() in {item.resolve() for item in [source, *prior_sources]}:
        raise ValueError("The validation receipt must not overwrite its corpus.")

    def read_corpus(path):
        with path.open("rb") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Corpus exceeds the two-megabyte intake limit.")
        return json.loads(raw.decode("utf-8"))

    candidate = read_corpus(source)
    summary = validate_corpus(candidate)
    if prior_sources:
        summary["holdout_preflight"] = preflight_independent_test(
            candidate, [read_corpus(path) for path in prior_sources]
        )
    summary["receipt"] = {
        "mode": "non_overwriting" if freeze else "replaceable_validation",
        "refuses_existing_output": freeze,
        "expected_corpus_sha256": summary["sha256"],
        "corpus_content_externally_immutable": False,
        "independent_review_verified": False,
        "quality_gate_approved": False,
    }
    with locked_path(output):
        if freeze and output.exists():
            raise ValueError("The freeze receipt already exists; refusing to overwrite.")
        atomic_write_json(output, summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml329/validation.json"))
    parser.add_argument("--prior", type=Path, action="append", default=[])
    parser.add_argument("--freeze", action="store_true")
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    print(
        json.dumps(
            validate_file(
                root / args.input,
                root / args.output,
                [root / path for path in args.prior],
                freeze=args.freeze,
            ),
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
