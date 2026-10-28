"""Validate an explicitly supplied corpus under .tmp/ml329; emit no source text."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def validate_file(source: Path, output: Path):
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json
    from evals.rag_corpus import validate_corpus

    root = Path(__file__).resolve().parents[1] / ".tmp/ml329"
    source = validate_managed_path(source, data_root=root)
    output = validate_managed_path(output, data_root=root)
    if source.resolve() == output.resolve():
        raise ValueError("The validation receipt must not overwrite its corpus.")
    with source.open("rb") as stream:
        raw = stream.read(2_000_001)
    if len(raw) > 2_000_000:
        raise ValueError("Corpus exceeds the two-megabyte intake limit.")
    summary = validate_corpus(json.loads(raw.decode("utf-8")))
    atomic_write_json(output, summary)
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml329/validation.json"))
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    print(json.dumps(validate_file(root / args.input, root / args.output), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
