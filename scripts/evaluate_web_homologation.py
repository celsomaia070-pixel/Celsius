"""Evaluate local commercial evidence; missing or failed gates never approve a release."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json

REQUIRED_GATES = frozenset(
    {
        "regression",
        "code_quality",
        "dependency_security",
        "source_security",
        "real_business_workflow",
        "document_recovery",
        "cancel_budget",
        "workload_envelope",
        "clean_install_upgrade_restore",
        "supported_platform_ci",
        "operational_acceptance",
    }
)


def verdict(gates: dict) -> dict:
    missing = sorted(REQUIRED_GATES - gates.keys())
    failed = sorted(
        name for name in REQUIRED_GATES & gates.keys() if gates[name].get("status") == "failed"
    )
    pending = sorted(
        name
        for name in REQUIRED_GATES & gates.keys()
        if gates[name].get("status") != "passed" and name not in failed
    )
    approved = not missing and not failed and not pending
    return {
        "commercial_approved": approved,
        "status": "approved_for_declared_profile" if approved else "not_approved",
        "failed_gates": failed,
        "pending_gates": sorted([*missing, *pending]),
    }


def collect(evidence: Path, root: Path = ROOT) -> dict:
    evidence = validate_managed_path(evidence, data_root=root / "output")
    receipts = {}

    def read(name):
        path = validate_managed_path(evidence / name, data_root=evidence)
        if not path.is_file():
            return None
        receipts[name] = hashlib.sha256(path.read_bytes()).hexdigest()
        return json.loads(path.read_text(encoding="utf-8"))

    def gate(passed, detail):
        return {
            "status": "pending" if passed is None else "passed" if passed else "failed",
            "detail": detail,
        }

    prefix = (
        "general_regression_final"
        if (evidence / "general_regression_final").is_dir()
        else "general_regression"
    )
    general = read(prefix + "/results.json")
    snapshots = read(prefix + "/snapshot_hashes.json")
    unchanged = False
    if snapshots:
        production = {
            name: digest
            for name, digest in snapshots.items()
            if name.split("/")[0] in {"core", "ai", "workers", "ui", "processors"}
        }
        unchanged = bool(production) and all(
            validate_managed_path(root / name, data_root=root).is_file()
            and hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
            for name, digest in production.items()
        )
    regression = (
        None
        if not general
        else bool(
            general.get("status") == "passed_in_separate_processes"
            and general.get("failures") == general.get("errors") == 0
            and general.get("selected", 0) > 0
            and general["selected"] == general.get("passed", 0) + general.get("skipped", 0)
            and general.get("line_coverage", 0) >= 0.5
            and all(
                general.get(name) is True
                for name in (
                    "exact_scope_union",
                    "no_missing_or_duplicate_cases",
                    "source_hashes_unchanged",
                )
            )
            and unchanged
        )
    )
    gates = {
        "regression": gate(
            regression,
            "Separate processes; slow/integration excluded; native single-process Qt incident remains open.",
        )
    }
    quality = []
    for name in (
        "ruff_final",
        "format_final",
        "mypy",
        "node",
        "pip_check",
        "requirements_sync",
        "requirements_lock",
    ):
        path = validate_managed_path(evidence / (name + ".exit"), data_root=evidence)
        quality.append(
            int(path.read_text(encoding="utf-8-sig").strip()) == 0 if path.is_file() else None
        )
        if path.is_file():
            receipts[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
    gates["code_quality"] = gate(
        None if None in quality else all(quality),
        "Ruff, format, Mypy, JavaScript, installed package consistency and manifest checks.",
    )

    audit = read("third_party_audit.json")
    audit_process = read("third_party_audit_process.json")
    vulnerabilities = []
    if audit:
        vulnerabilities = sorted(
            {
                (package["name"], package["version"], issue["id"])
                for package in audit.get("dependencies", [])
                for issue in package.get("vulns", [])
            }
        )
    audited = bool(
        audit
        and audit.get("dependencies")
        and audit_process
        and audit_process.get("returncode") == 0
    )
    gates["dependency_security"] = gate(
        False if vulnerabilities else True if audited else None,
        {
            "unique_package_advisory_ids": len(vulnerabilities),
            "affected_packages": sorted({name for name, _, _ in vulnerabilities}),
            "first_party_exclusion": "celsius only; source audited separately",
        },
    )

    bandit = read("bandit_final.json")
    reviews = read("bandit_reviews.json") or []
    accepted = {(item["filename"], item["line_number"], item["test_id"]): item for item in reviews}
    unresolved = []
    if bandit:
        for item in bandit.get("results", []):
            if item["issue_severity"] not in {"MEDIUM", "HIGH"}:
                continue
            name = item["filename"].replace("\\", "/")
            review = accepted.get((name, item["line_number"], item["test_id"]))
            path = validate_managed_path(root / name, data_root=root)
            if (
                not review
                or not review.get("rationale")
                or review.get("sha256") != hashlib.sha256(path.read_bytes()).hexdigest()
            ):
                unresolved.append(
                    {"filename": name, "line": item["line_number"], "rule": item["test_id"]}
                )
    gates["source_security"] = gate(
        None if not bandit else not bandit.get("errors") and not unresolved,
        {
            "unreviewed_medium_high": unresolved,
            "low_findings": sum(
                item["issue_severity"] == "LOW" for item in (bandit or {}).get("results", [])
            ),
        },
    )

    business = read("business_real.json")
    expected_cases = {
        "model_cold",
        "model_warm_1",
        "model_warm_2",
        "pdf_short",
        "stock_read_after_movement",
    }
    cases = (business or {}).get("cases", [])
    business_passed = (
        None
        if not business
        else bool(
            business.get("status") == "measured"
            and not business.get("javascript_errors")
            and expected_cases <= {item["id"] for item in cases if item.get("correct") is True}
            and business.get("browser_business_flow", {}).get("status") == "passed"
            and business.get("model_or_encoder_mocked") is False
        )
    )
    gates["real_business_workflow"] = gate(
        business_passed,
        "Short PDF and synthetic inventory; real local GGUF. Does not approve arbitrary long PDFs.",
    )
    recovery = [
        read(name)
        for name in (
            "completion_chrome_final/completion_browser.json",
            "completion_mobile_real/completion_browser.json",
        )
    ]
    gates["document_recovery"] = gate(
        None
        if any(item is None for item in recovery)
        else all(
            item.get("passed") is True
            and item.get("checks")
            and all(value is True for value in item["checks"].values())
            for item in recovery
        ),
        "Experimental completion opt-in only; original/index/catalog preserved without repeated model work.",
    )
    cancellation = (business or {}).get("cancel")
    gates["cancel_budget"] = gate(
        None
        if not cancellation
        else cancellation.get("terminal_status") == "cancelled"
        and 0 <= cancellation.get("elapsed_ms", float("inf")) <= 2000,
        {
            "target_ms": 2000,
            "observed": cancellation,
            "target_source": "PLANO_EVOLUCAO_CELSIUS_PLATFORM.md; proposed profile gate",
        },
    )
    for name, detail in {
        "workload_envelope": "Long document corpus, sustained multi-user load and operational capacity remain unapproved.",
        "clean_install_upgrade_restore": "Component backup rehearsal and inherited package overlay do not prove a clean installation, whole-product restore or downgrade safety.",
        "supported_platform_ci": "No new CI matrix run for this complete working tree.",
        "operational_acceptance": "Human rehearsal, operational support and delivery acceptance not recorded.",
    }.items():
        gates[name] = gate(None, detail)
    return {
        "profile": "web_local_single_company",
        "gates": gates,
        **verdict(gates),
        "evidence_sha256": receipts,
        "experimental_rollout_enabled": False,
        "publication_performed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = (ROOT / args.evidence_dir).resolve()
    target = validate_managed_path((ROOT / args.output).resolve(), data_root=evidence)
    if target.exists():
        parser.error("Choose a new report; existing evidence is never overwritten")
    report = collect(evidence)
    atomic_write_json(target, report)
    print(
        json.dumps(
            {
                name: report[name]
                for name in ("status", "commercial_approved", "failed_gates", "pending_gates")
            }
        ),
        flush=True,
    )
    return 0 if report["commercial_approved"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
