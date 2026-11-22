"""Offline ML.5.3 release/rollback *metadata* exercise, without model files.

All values are fictitious. No training, model loading, promotion or rollback.
Use --run-offline explicitly; default is a no-op.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.ml_classifier_release_gate import (  # noqa: E402
    audit_ml53_release_candidate,
    plan_ml53_rollback,
)
from core.ml_training_example_contract import LABELS  # noqa: E402


def replay_synthetic_release_gate() -> dict:
    labels = sorted(LABELS)
    baseline = {
        "version": "synthetic-baseline",
        "artifact_sha256": "a" * 64,
        "train_sha256": "b" * 64,
        "validation_sha256": "c" * 64,
        "test_sha256": "d" * 64,
        "trainer_version": "synthetic-trainer",
        "seed": 42,
        "license_id": "synthetic-experiment",
        "metrics": {
            "n": 200,
            "macro_f1": 0.70,
            "critical_errors": 0,
            "recall": dict.fromkeys(labels, 0.75),
            "support": dict.fromkeys(labels, 40),
        },
    }
    improved = deepcopy(baseline)
    improved["version"] = "synthetic-candidate"
    improved["artifact_sha256"] = "e" * 64
    improved["metrics"]["macro_f1"] = 0.80
    improved["metrics"]["recall"] = dict.fromkeys(labels, 0.85)
    critical = deepcopy(improved)
    critical["metrics"]["critical_errors"] = 1
    retired = deepcopy(improved)

    results = (
        audit_ml53_release_candidate(candidate=improved, baseline=baseline),
        audit_ml53_release_candidate(candidate=critical, baseline=baseline),
        audit_ml53_release_candidate(
            candidate=retired,
            baseline=baseline,
            quarantined_artifact_hashes=frozenset({retired["artifact_sha256"]}),
        ),
    )
    rollback = plan_ml53_rollback(
        current_version=improved["version"],
        target_version=baseline["version"],
        last_verified_baseline=baseline,
    )
    return {
        "status": "offline_synthetic_release_metadata_only",
        "synthetic_cases": len(results),
        "screening_status_counts": dict(sorted(Counter(r["status"] for r in results).items())),
        "screening_reason_counts": dict(
            sorted(Counter(reason for r in results for reason in r["reason_codes"]).items())
        ),
        "rollback_preflight_status": rollback["status"],
        "rollback_performed": rollback["rollback_performed"],
        "model_trained": False,
        "model_loaded": False,
        "production_routing_changed": False,
        "promotions_permitted": 0,
        "actual_holdout_used": False,
        "license_independently_verified": False,
        "data_written": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.run_offline:
        print("ML.5.3 gate did not run. Use --run-offline for synthetic-only replay.")
        return 0
    print(json.dumps(replay_synthetic_release_gate(), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
