"""A passing demo cannot approve a release with missing or failed evidence."""

import json

import pytest

from core.json_persistence import atomic_write_json
from scripts.evaluate_web_homologation import REQUIRED_GATES, collect, verdict


def test_no_evidence_never_approves():
    result = verdict({})
    assert result["commercial_approved"] is False
    assert set(result["pending_gates"]) == REQUIRED_GATES


def test_approval_requires_every_declared_gate():
    gates = {name: {"status": "passed"} for name in REQUIRED_GATES}
    assert verdict(gates)["commercial_approved"] is True
    gates.pop("operational_acceptance")
    assert verdict(gates)["commercial_approved"] is False


@pytest.mark.parametrize("status", ["failed", "pending", "skipped", "unknown", None])
def test_browser_success_cannot_hide_security_or_unknown_status(status):
    gates = {name: {"status": "passed"} for name in REQUIRED_GATES}
    gates["dependency_security"] = {"status": status}
    assert verdict(gates)["commercial_approved"] is False


def test_missing_receipts_produce_pending_not_success(tmp_path):
    evidence = tmp_path / "output/lab"
    evidence.mkdir(parents=True)
    report = collect(evidence, root=tmp_path)
    assert report["status"] == "not_approved"
    assert report["gates"]["regression"]["status"] == "pending"
    assert report["gates"]["dependency_security"]["status"] == "pending"


def test_dependency_findings_are_deduplicated_but_never_ignored(tmp_path):
    evidence = tmp_path / "output/lab"
    evidence.mkdir(parents=True)
    issue = {"id": "SYNTHETIC-ADVISORY"}
    atomic_write_json(
        evidence / "third_party_audit.json",
        {"dependencies": [{"name": "fixture", "version": "1.0", "vulns": [issue, issue]}]},
    )
    atomic_write_json(evidence / "third_party_audit_process.json", {"returncode": 0})
    report = collect(evidence, root=tmp_path)
    gate = report["gates"]["dependency_security"]
    assert gate["status"] == "failed"
    assert gate["detail"]["unique_package_advisory_ids"] == 1
    assert report["commercial_approved"] is False


def test_partial_audit_is_not_a_security_pass(tmp_path):
    evidence = tmp_path / "output/lab"
    evidence.mkdir(parents=True)
    atomic_write_json(
        evidence / "third_party_audit.json",
        {"dependencies": [{"name": "fixture", "version": "1.0", "vulns": []}]},
    )
    atomic_write_json(evidence / "third_party_audit_process.json", {"returncode": 1})
    assert collect(evidence, root=tmp_path)["gates"]["dependency_security"]["status"] == "pending"
