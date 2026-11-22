"""ML.4.1 offline-only decision-shadow replay over the existing synthetic Golden Set.

This is a *proposal audit*, not an executor, access grant, classifier training,
semantic validation, or production integration. Never reads customer prompts.
Without --run-offline, it does nothing beyond displaying a help message.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.message_intent import classify_intent  # noqa: E402

_SAFE_CLASSES = frozenset({"conversation", "general", "control", "tools", "task"})


def shadow_proposal(text: str, offered: list[str], *, max_candidates: int = 6) -> dict:
    """Inert proposal from *already retrieved* names; no tool or model call."""
    if not isinstance(text, str) or not 0 < max_candidates <= 20:
        raise ValueError("Invalid replay input or candidate limit.")
    if not isinstance(offered, list) or any(
        not isinstance(name, str) or not name.strip() for name in offered
    ):
        raise ValueError("Candidate names must be non-empty strings.")
    intent = classify_intent(text).kind
    if intent not in _SAFE_CLASSES:
        raise ValueError("Unknown intent class.")
    # General, social and explicit control turns must never be reinterpreted
    # as a speculative tool request; never perform an action in shadow mode.
    proposed = []
    if intent in {"tools", "task"}:
        proposed = list(dict.fromkeys(offered))[:max_candidates]
    return {
        "intent": intent,
        "candidate_ids": proposed,
        "requires_policy_and_schema_validation": bool(proposed),
        "effect_permitted": False,
        "tool_executed": False,
        "production_routing_changed": False,
    }


def replay() -> dict:
    """Measure existing intent and lexical proposal selection, with synthetic cases."""
    from evals.cases import CASES
    from evals.harness import select_lexical_only

    if not CASES or len({case.id for case in CASES}) != len(CASES):
        raise ValueError("Invalid Golden Set IDs.")
    counts = Counter()
    labels = Counter()
    candidate_counts = Counter()
    misses = Counter()
    hits = Counter()
    negative_errors = 0
    offered_positive = 0
    positive_cases = 0
    execution_count = 0
    for case in CASES:
        selected = select_lexical_only(case.prompt)
        proposal = shadow_proposal(case.prompt, selected)
        intent = proposal["intent"]
        labels[intent] += 1
        counts[case.category] += 1
        candidate_counts[intent] += len(proposal["candidate_ids"])
        execution_count += int(proposal["tool_executed"])
        if case.expect_no_tool:
            negative_errors += int(bool(proposal["candidate_ids"]))
        if case.required_tools:
            positive_cases += 1
            match = bool(set(proposal["candidate_ids"]) & case.required_tools)
            offered_positive += int(match)
            hits[case.category] += int(match)
            misses[case.category] += int(not match)
    sources = [
        "evals/cases.py",
        "evals/harness.py",
        "core/message_intent.py",
        "ai/react.py",
        "scripts/benchmark_ml41_decision_shadow.py",
    ]
    return {
        "schema_version": 1,
        "status": "offline_shadow_audit_only",
        "scope": "existing_synthetic_golden_set_lexical_fallback_no_private_sources",
        "golden_set_cases": len(CASES),
        "category_counts": dict(sorted(counts.items())),
        "intent_counts": dict(sorted(labels.items())),
        "proposed_candidate_counts_by_intent": dict(sorted(candidate_counts.items())),
        "labeled_positive_cases": positive_cases,
        "positive_cases_with_matching_candidate": offered_positive,
        "positive_cases_without_matching_candidate": positive_cases - offered_positive,
        "matches_by_category": dict(sorted(hits.items())),
        "misses_by_category": dict(sorted(misses.items())),
        "no_tool_expected_cases": sum(case.expect_no_tool for case in CASES),
        "no_tool_false_positive_cases": negative_errors,
        "tools_executed": execution_count,
        "effect_permitted": False,
        "auth_grants_created": False,
        "model_loaded": False,
        "encoder_loaded": False,
        "policy_and_schema_validation_performed": False,
        "production_routing_changed": False,
        "semantic_robustness_verified": False,
        "independent_acceptance_verified": False,
        "source_sha256": {
            item: hashlib.sha256((ROOT / item).read_bytes()).hexdigest() for item in sources
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.run_offline:
        print("No ML.4 decisions evaluated. Use --run-offline for synthetic-only replay.")
        return 0
    print(json.dumps(replay(), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
