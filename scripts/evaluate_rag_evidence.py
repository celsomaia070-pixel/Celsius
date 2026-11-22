"""Offline evidence evaluation with bounded explicit inputs or synthetic controls."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate_files(corpus_path, predictions_path, output):
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json
    from evals.rag_evidence import evaluate_predictions

    root = Path(__file__).resolve().parents[1] / ".tmp/ml330"
    corpus_path, predictions_path, output = [
        validate_managed_path(p, data_root=root) for p in (corpus_path, predictions_path, output)
    ]
    if output in {corpus_path, predictions_path}:
        raise ValueError("Output must not overwrite evaluation inputs.")
    loaded = []
    for path in (corpus_path, predictions_path):
        with path.open("rb") as stream:
            raw = stream.read(2_000_001)
        if len(raw) > 2_000_000:
            raise ValueError("Evaluation input exceeds two megabytes.")
        loaded.append(json.loads(raw.decode("utf-8")))
    report = evaluate_predictions(*loaded)
    atomic_write_json(output, report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic-controls", action="store_true")
    parser.add_argument("--corpus", type=Path)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml330/evidence.json"))
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    if args.synthetic_controls:
        if args.corpus or args.predictions:
            parser.error("Synthetic controls cannot be combined with external inputs.")
        from core.file_security import validate_managed_path
        from core.json_persistence import atomic_write_json
        from evals.ml330_evidence_cases import controls
        from evals.rag_evidence import evaluate_predictions

        payload, scenarios = controls()
        report = {
            "stage": "ML.3.30",
            "synthetic_only": True,
            "real_model_used": False,
            "quality_gate_approved": False,
            "scenarios": {
                name: evaluate_predictions(payload, rows) for name, rows in scenarios.items()
            },
        }
        output = validate_managed_path(root / args.output, data_root=root / ".tmp/ml330")
        atomic_write_json(output, report)
    else:
        if not args.corpus or not args.predictions:
            parser.error("Supply both corpus and predictions, or request synthetic controls.")
        report = evaluate_files(root / args.corpus, root / args.predictions, root / args.output)
    print({"stage": report["stage"], "quality_gate_approved": report["quality_gate_approved"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
