"""ML.0.4 CI workflow contract: fail if key safety/coverage controls regress.

Static local checks only; does not install packages, contact GitHub or trigger CI.
The hosted GitHub Actions run is separate evidence, never implied by this check.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_REQUIRED_HEAVY_JOBS = ("test", "typecheck", "security", "native-smoke")
_REQUIRED_JOBS = ("lint", "test", "typecheck", "security", "native-smoke", "build")


def inspect_workflow(source: Path, *, development_branch: str) -> dict:
    """Check semantic YAML fields rather than silently relying on text matching."""
    import yaml

    raw = yaml.safe_load(source.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Invalid GitHub Actions YAML")
    # PyYAML 1.1 treats unquoted on as boolean True. Either is valid here.
    events = raw.get("on", raw.get(True, {}))
    jobs = raw.get("jobs", {})
    environment = raw.get("env", {})
    errors = []
    if not isinstance(events, dict) or not isinstance(jobs, dict):
        return {"ok": False, "errors": ["missing_events_or_jobs"], "hosted_ci": "not_checked"}
    branches = events.get("push", {}).get("branches", [])
    if development_branch not in branches:
        errors.append("development_branch_not_tested_on_push")
    if "workflow_dispatch" not in events:
        errors.append("manual_workflow_dispatch_missing")
    if environment.get("PIP_NO_CACHE_DIR") != "1":
        errors.append("runner_pip_cache_not_disabled")
    for job_name in _REQUIRED_JOBS:
        if job_name not in jobs:
            errors.append(f"missing_job:{job_name}")
    if "test" in jobs:
        test = jobs["test"]
        matrix = test.get("strategy", {}).get("matrix", {})
        if set(matrix.get("os", [])) != {"ubuntu-latest", "windows-latest"}:
            errors.append("os_matrix_missing_linux_or_windows")
        # The project now requires Python >=3.11 (Pillow 13 security floor).
        # Preserve all three supported CI interpreters, not the old 3.10.
        if {str(v) for v in matrix.get("python-version", [])} != {"3.11", "3.12", "3.14"}:
            errors.append("python_matrix_changed")
        if not 1 <= int(test.get("timeout-minutes", 0)) <= 90:
            errors.append("unbounded_test_duration")
        command = next(
            (
                str(step.get("run", ""))
                for step in test.get("steps", [])
                if step.get("name") == "Run tests with coverage"
            ),
            "",
        )
        if '-m "not real_model"' not in command:
            errors.append("real_model_not_isolated_or_tests_skipped_too_broadly")
        if "--cov=core" not in command or "--cov=ai" not in command:
            errors.append("coverage_disabled")
        if not any(
            "coverage report" in str(step.get("run", ""))
            and "--fail-under=" in str(step.get("run", ""))
            for step in test.get("steps", [])
        ):
            errors.append("coverage_gate_disabled")
    for job_name in _REQUIRED_HEAVY_JOBS:
        if job_name not in jobs:
            continue
        install = next(
            (
                str(step.get("run", ""))
                for step in jobs[job_name].get("steps", [])
                if step.get("name") == "Install dependencies"
            ),
            "",
        )
        cpu_torch = "torch --index-url https://download.pytorch.org/whl/cpu"
        if cpu_torch not in install:
            errors.append(f"{job_name}:torch_cpu_wheel_not_pinned_to_cpu_index")
        if install.find(cpu_torch) > install.find("-r requirements.txt") or (
            "-r requirements.txt" not in install
        ):
            errors.append(f"{job_name}:cpu_torch_installed_after_dependencies")
        if "pip install" not in install:
            errors.append(f"{job_name}:dependencies_not_installed")
    if "native-smoke" in jobs and not any(
        "integration_tests" in str(step.get("run", ""))
        and "--run-native-smoke" in str(step.get("run", ""))
        for step in jobs["native-smoke"].get("steps", [])
    ):
        errors.append("native_smoke_not_executed")
    if "security" in jobs:
        security_steps = jobs["security"].get("steps", [])
        if not all(
            any(token in str(step.get("run", "")) for step in security_steps)
            for token in ("pip_audit", "bandit")
        ):
            errors.append("security_scan_disabled")
        if not any(
            "tools/audit_ci_dependencies.py" in str(step.get("run", "")) for step in security_steps
        ):
            errors.append("third_party_audit_inventory_missing")
        if not any(
            "setuptools>=83.0.0" in str(step.get("run", ""))
            and "pip check" in str(step.get("run", ""))
            for step in security_steps
        ):
            errors.append("patched_setuptools_security_gate_missing")
        audit_command = next(
            (
                str(step.get("run", ""))
                for step in security_steps
                if step.get("name") == "pip-audit"
            ),
            "",
        )
        if not all(flag in audit_command for flag in ("--strict", "--no-deps", "--disable-pip")):
            errors.append("strict_third_party_vulnerability_gate_missing")
    return {
        "ok": not errors,
        "errors": errors,
        "job_count": len(jobs),
        "runner_combinations": (
            len(jobs.get("test", {}).get("strategy", {}).get("matrix", {}).get("os", []))
            * len(
                jobs.get("test", {}).get("strategy", {}).get("matrix", {}).get("python-version", [])
            )
        ),
        "real_model_evaluation": "separate_offline_not_approved_by_hosted_ci",
        "hosted_ci": "not_checked",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workflow", type=Path, default=ROOT / ".github/workflows/ci.yml")
    parser.add_argument("--branch", default="agent/consolida-web-seguranca")
    args = parser.parse_args()
    try:
        report = inspect_workflow(args.workflow, development_branch=args.branch)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(json.dumps({"ok": False, "error_type": type(exc).__name__}))
        return 2
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
