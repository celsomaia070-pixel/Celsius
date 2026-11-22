"""Synthetic admission/fallback receipt; no model, corpus or customer content."""

from __future__ import annotations

import argparse
from dataclasses import asdict
from pathlib import Path


def run():
    from core.rag_verification import SelectiveVerifier

    reports = {}
    for name, config, changes, expected in [
        ("disabled", {}, {}, "disabled"),
        ("unvalidated", {"enabled": True}, {}, "unvalidated_profile"),
        ("slow_profile", {"enabled": True, "profile_validated": True}, {}, "insufficient_budget"),
        ("missing", {}, {"source_count": 0}, "missing_evidence"),
        ("contradictory", {}, {"evidence_state": "contradictory"}, "conflicting_evidence"),
        (
            "cold",
            {"enabled": True, "profile_validated": True, "estimated_seconds": 0.1},
            {"is_resident": lambda: False},
            "not_resident",
        ),
    ]:
        calls = []

        def forbidden(deadline, calls=calls):
            calls.append(True)
            raise AssertionError("Inference should not have run.")

        request = {
            "needs_evidence": True,
            "source_count": 2,
            "evidence_state": "unverified",
            "remaining_seconds": 2,
            "authorize": lambda: True,
            "is_resident": lambda: True,
            "infer": forbidden,
        }
        request.update(changes)
        outcome = SelectiveVerifier(**config).verify(**request)
        reports[name] = {**asdict(outcome), "backend_calls": len(calls)}
        assert outcome.status == expected and not calls and not outcome.answer_authorized
    return {
        "stage": "ML.3.33",
        "status": "synthetic_admission_contract_pass",
        "scenarios": reports,
        "real_models_used": False,
        "production_config_modified": False,
        "quality_gate_approved": False,
        "shadow_controller_enabled_in_chat": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml333/admission.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(root / args.output, data_root=root / ".tmp/ml333")
    result = run()
    atomic_write_json(output, result)
    print({"stage": result["stage"], "status": result["status"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
