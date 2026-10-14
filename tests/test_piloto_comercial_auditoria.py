"""Testes de segurança do roteiro de auditoria comercial WEB, sem UI desktop."""

from __future__ import annotations

import json
import subprocess

import pytest

from scripts import piloto_comercial_auditoria as audit


def test_only_web_groups_and_all_declared_test_files_exist():
    assert audit.CHECKS
    assert "interface_web" in audit.CHECKS
    assert "voz_e_celular_web" in audit.CHECKS
    assert all("desktop" not in name and "instalacao" not in name for name in audit.CHECKS)
    for group, paths in audit.CHECKS.items():
        assert paths, group
        assert all((audit.ROOT / p).is_file() for p in paths)
        assert all("test_ui.py" not in p and "test_main.py" not in p for p in paths)


def test_cli_without_run_only_displays_groups(capsys):
    assert audit.main([]) == 0
    result = capsys.readouterr().out
    assert "Use --run" in result
    assert "interface_web" in result


def test_report_restricts_output_path_and_prevents_overwrite(tmp_path):
    path = tmp_path / ".tmp" / "piloto_comercial"
    path.mkdir(parents=True)
    output = ".tmp/piloto_comercial/audit.json"
    assert audit.safe_report_destination(output, root=tmp_path) == path / "audit.json"
    (path / "audit.json").write_text("never replace", encoding="utf-8")
    with pytest.raises(FileExistsError):
        audit.safe_report_destination(output, root=tmp_path)
    with pytest.raises(PermissionError):
        audit.safe_report_destination("docs/private-data.json", root=tmp_path)
    with pytest.raises(ValueError):
        audit.safe_report_destination(".tmp/piloto_comercial/result.txt", root=tmp_path)


def test_green_automated_checks_never_mean_web_demo_passed(monkeypatch):
    calls = []

    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        return subprocess.CompletedProcess(
            args, 0, stdout="................ [100%]\n16 passed in 0.2s\n", stderr=""
        )

    monkeypatch.setattr(audit.subprocess, "run", fake_run)
    monkeypatch.setattr(audit, "equipment_snapshot", lambda: {"model_inference_executed": False})
    result = audit.run_checks(("interface_web", "chat_web"))
    assert result["status"] == "automated_gates_pass_manual_pending"
    assert result["groups"]["interface_web"]["counts"]["passed"] == 16
    assert not result["commercial_demo_approved"]
    assert not result["web_demo_end_to_end_verified"]
    assert not result["sale_ready"]
    assert result["target_interface"] == "web_local_browser"
    assert len(calls) == 2


def test_failed_test_group_blocks_green(monkeypatch):
    def fake_run(args, **kwargs):
        return subprocess.CompletedProcess(
            args, 1, stdout=".... [100%]\n1 failed, 3 passed in 0.4s\n", stderr=""
        )

    monkeypatch.setattr(audit.subprocess, "run", fake_run)
    monkeypatch.setattr(audit, "equipment_snapshot", lambda: {})
    result = audit.run_checks(("voz_e_celular_web",))
    assert result["status"] == "automated_gates_incomplete"
    assert result["groups"]["voz_e_celular_web"]["counts"]["failed"] == 1


def test_audit_report_never_writes_raw_private_stdout(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    monkeypatch.setattr(
        audit,
        "run_checks",
        lambda *_a, **_kw: {
            "status": "automated_gates_pass_manual_pending",
            "groups": {"web": {"status": "automated_pass"}},
            "all_selected_automated_groups_pass": True,
            "commercial_demo_approved": False,
        },
    )
    dest = ".tmp/piloto_comercial/auditoria-teste.json"
    assert audit.main(["--run", "--output", dest]) == 0
    result = json.loads((tmp_path / dest).read_text(encoding="utf-8"))
    assert result["commercial_demo_approved"] is False
    with pytest.raises(FileExistsError):
        audit.main(["--run", "--output", dest])
