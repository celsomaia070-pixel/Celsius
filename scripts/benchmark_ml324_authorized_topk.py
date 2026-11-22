"""ML.3.24: compare the retained post-filter control with authorized top-k."""

from __future__ import annotations

import argparse
import json
from pathlib import Path


def run(scratch: Path, *, rows=5000):
    from scripts.benchmark_ml323_same_account import run as compare

    legacy = compare(Path(scratch) / "legacy", rows=rows, contract="legacy_postfilter")
    current = compare(Path(scratch) / "authorized", rows=rows, contract="authorized_top_k")
    passed = (
        legacy["security_gates_pass"]
        and not legacy["legacy_exact_top5_parity_gate_pass"]
        and current["security_gates_pass"]
        and current["legacy_exact_top5_parity_gate_pass"]
        and legacy["final_rank_comparison"]["legacy_count"] == 4
        and current["final_rank_comparison"]["legacy_count"] == 5
        and current["final_rank_comparison"]["cached_count"] == 5
    )
    return {
        "stage": "ML.3.24",
        "status": "synthetic_authorized_topk_pass" if passed else "failed",
        "contract": "rank_then_filter_until_k_authorized; revalidate_before_delivery",
        "legacy_control": legacy,
        "authorized_contract": current,
        "production_approved": False,
        "real_models_used": False,
        "customer_data_used": False,
        "installed_cache_flag_changed": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--rows", type=int, default=5000)
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml324/results.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output_root = root / ".tmp/ml324"
    destination = validate_managed_path(root / args.output, data_root=output_root)
    result = run(destination.parent / (destination.stem + "-scratch"), rows=args.rows)
    atomic_write_json(destination, result)
    print(
        json.dumps(
            {
                "stage": result["stage"],
                "status": result["status"],
                "legacy_final_counts": result["legacy_control"]["final_rank_comparison"],
                "authorized_final_counts": result["authorized_contract"]["final_rank_comparison"],
            },
            indent=2,
        )
    )
    return 0 if result["status"] == "synthetic_authorized_topk_pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
