"""Synthetic structured evidence integration; zero model/backend calls."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path


def run():
    from core.rag_verification import SelectiveVerifier
    from core.resource_access import Principal, bind_principal
    from core.structured_evidence import FactKey, SourceSnapshot, StructuredClaim

    key = FactKey("synthetic-product", "minimum", "unit", "2026-10")
    a = SourceSnapshot("a", "synthetic-owner", "v1", "Minimum: 10 units.")
    b = SourceSnapshot("b", "synthetic-owner", "v1", "Minimum: 20 units.")
    equal = replace(b, text="Minimum: 10.00 units.")

    def anchor(source, value, scope=key):
        start = source.text.index(value)
        return StructuredClaim(
            scope,
            source.source_id,
            source.revision,
            source.digest,
            0,
            len(source.text),
            start,
            start + len(value),
        )

    scenarios = [
        (
            "conflict",
            {"a": a, "b": b},
            [key],
            [anchor(a, "10"), anchor(b, "20")],
            True,
            "conflicting_evidence",
        ),
        (
            "incomplete",
            {"a": a},
            [key, replace(key, attribute="lead_time", unit="day")],
            [anchor(a, "10")],
            True,
            "missing_evidence",
        ),
        (
            "equivalent_not_approved",
            {"a": a, "b": equal},
            [key],
            [anchor(a, "10"), anchor(equal, "10.00")],
            False,
            "disabled",
        ),
        (
            "different_period",
            {"a": a},
            [key],
            [anchor(a, "10", replace(key, period="2026-09"))],
            True,
            "missing_evidence",
        ),
        (
            "foreign",
            {"a": replace(a, owner_id="foreign-owner")},
            [key],
            [anchor(a, "10")],
            True,
            "missing_evidence",
        ),
    ]
    results = {}
    with bind_principal(Principal("synthetic-owner", "user", (("knowledge", ("read",)),))):
        for name, sources, requirements, claims, enabled, expected in scenarios:
            calls = []

            def forbidden(deadline, calls=calls):
                calls.append(True)
                raise AssertionError("Unexpected inference")

            assessment, outcome = SelectiveVerifier(
                enabled=enabled, profile_validated=True, estimated_seconds=0.1, max_seconds=1
            ).verify_structured(
                owner_id="synthetic-owner",
                requirements=requirements,
                claims=claims,
                resolve=sources.get,
                remaining_seconds=1,
                authorize=lambda: True,
                is_resident=lambda: True,
                infer=forbidden,
            )
            assert outcome.status == expected and not calls and not outcome.answer_authorized
            results[name] = {
                "state": assessment.evidence_state,
                "outcome": outcome.status,
                "missing": assessment.missing_requirements,
                "conflicts": assessment.conflicting_requirements,
                "rejected": assessment.rejected_claims,
                "backend_calls": len(calls),
            }
    return {
        "stage": "ML.3.34",
        "status": "synthetic_structured_contract_pass",
        "scenarios": results,
        "real_models_used": False,
        "production_config_modified": False,
        "quality_gate_approved": False,
        "free_text_contradiction_detection_claimed": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml334/structured.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(root / args.output, data_root=root / ".tmp/ml334")
    report = run()
    atomic_write_json(output, report)
    print({"stage": report["stage"], "status": report["status"]})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
