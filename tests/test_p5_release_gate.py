"""P5 gate: all inputs read-only and a QA pass cannot promote a production tree."""

from __future__ import annotations

import json
import subprocess

import pytest

from scripts import verificar_prontidao_p5 as gate

SAFE = {
    "branch": gate.BRANCH,
    "isolated_dirty": False,
    "primary_dirty": False,
    "manifest_spec": "Pillow>=13.0,<14.0",
    "pyproject_spec": "Pillow>=13.0,<14.0",
    "installed_pillow": "13.0.0",
    "source_lock_valid": True,
    "ci_head_matches": True,
    "ci_succeeded": True,
    "open_alert_count": 0,
    "draft_pr": False,
}


def checks(**overrides):
    return gate.evaluate(**(SAFE | overrides))


def status(report, name):
    return next(row["status"] for row in report["checks"] if row["check"] == name)


def test_never_marks_production_ready_even_if_all_machine_checks_are_green():
    result = checks()
    assert result["release_decision"] == "BLOCKED"
    assert result["ready_for_production"] is False
    assert status(result, "primary_backup_rollback") == "blocked"
    assert status(result, "physical_microphone") == "blocked"


def test_actual_environment_pillow_12_3_is_not_misreported_as_patched():
    result = checks(installed_pillow="12.3.0")
    assert status(result, "pillow_installed") == "blocked"
    assert "12.3.0" in next(
        item["detail"] for item in result["checks"] if item["check"] == "pillow_installed"
    )


@pytest.mark.parametrize("version", ["12.9.9", "11.1.0", "invalid", "", None, "14.0.0"])
def test_unsupported_pillow_versions_fail_closed(version):
    assert status(checks(installed_pillow=version), "pillow_installed") == "blocked"


@pytest.mark.parametrize("manifest", ["Pillow>=12.3,<13.0", "Pillow>=12.3", "pillow", ""])
def test_outdated_or_ambiguous_manifest_fails(manifest):
    report = checks(manifest_spec=manifest)
    assert status(report, "pillow_manifest") == "blocked"
    assert status(report, "pillow_installed") == "blocked"


def test_main_dirty_blocks_with_no_private_filename_exposure():
    result = checks(primary_dirty=True)
    assert status(result, "primary_clean") == "blocked"
    assert "secret" not in json.dumps(result).lower()


def test_draft_pr_and_unstarted_ci_are_distinct_blockers():
    report = checks(draft_pr=True, ci_succeeded=False, open_alert_count=25)
    assert status(report, "pr_review") == "blocked"
    assert status(report, "github_ci_pass") == "blocked"
    assert status(report, "github_dependabot") == "blocked"


def test_network_unavailable_is_unknown_not_automatically_passed():
    report = checks(ci_head_matches=None, ci_succeeded=None, open_alert_count=None, draft_pr=None)
    for item in ("github_ci_head", "github_ci_pass", "github_dependabot", "pr_review"):
        assert status(report, item) == "unknown"
    assert report["ready_for_production"] is False


def test_old_head_fails_even_if_an_old_workflow_was_green():
    report = checks(ci_head_matches=False, ci_succeeded=True)
    assert status(report, "github_ci_head") == "blocked"
    assert status(report, "github_ci_pass") == "blocked"


def test_dirty_isolated_branch_and_wrong_branch_fail():
    report = checks(branch="main", isolated_dirty=True, source_lock_valid=False)
    for item in ("isolated_branch", "isolated_clean", "requirements_lock"):
        assert status(report, item) == "blocked"


def test_optional_pillow_specs_are_consistent_across_document_and_all_extras():
    project = {
        "project": {
            "optional-dependencies": {
                "documents": ["Pillow>=13.0,<14.0", "pypdf>=6.0"],
                "all": ["pypdf>=6.0", "Pillow>=13.0,<14.0"],
            }
        }
    }
    assert gate._project_pillow_spec(project) == "Pillow>=13.0,<14.0"
    project["project"]["optional-dependencies"]["documents"][0] = "Pillow>=12.3,<13.0"
    assert gate._project_pillow_spec(project) == ""
    project["project"]["optional-dependencies"]["documents"].clear()
    assert gate._project_pillow_spec(project) == ""


def test_nonstandard_manifest_versions_cannot_be_misparsed():
    assert gate._pillow_spec("Pillow>=13.0,<14.0") == ((13, 0, 0), (14, 0, 0))
    assert gate._pillow_spec("pillow>=12.3,<13.0") == ((12, 3, 0), (13, 0, 0))
    assert gate._pillow_spec("Pillow==13.0") is None
    assert gate._pillow_spec("Pillow>=14.0,<13.0") is None


def test_github_checks_are_read_only_and_bound_to_exact_commit(monkeypatch, tmp_path):
    called = []

    def fake(cmd, *, cwd, timeout=20):
        called.append(tuple(cmd))
        assert cwd == tmp_path
        if cmd[:3] == ["gh", "run", "list"]:
            return json.dumps([{"headSha": "abc", "status": "completed", "conclusion": "failure"}])
        if cmd[:2] == ["gh", "api"]:
            return json.dumps([{"number": 11}, {"number": 15}])
        if cmd[:3] == ["gh", "pr", "view"]:
            return json.dumps({"state": "OPEN", "isDraft": True, "headRefOid": "abc"})
        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(gate, "_shell", fake)
    assert gate._github(tmp_path, "abc") == (True, False, 2, True)
    assert called
    assert all(cmd[0] == "gh" for cmd in called)


def test_github_api_error_does_not_convert_unknown_into_pass(monkeypatch, tmp_path):
    def offline(*_args, **_kwargs):
        raise subprocess.TimeoutExpired(["gh"], 1)

    monkeypatch.setattr(gate, "_shell", offline)
    assert gate._github(tmp_path, "abc") == (None, None, None, None)
