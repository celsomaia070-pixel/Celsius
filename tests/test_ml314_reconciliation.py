"""ML.3.14 operational dry-run: no destructive workflow exists."""

from __future__ import annotations

import json
import sqlite3

import pytest

from scripts import benchmark_ml314_reconciliation as audit


def test_synthetic_reconciliation_is_read_only_and_detects_stale_plan(tmp_path):
    result = audit.run(tmp_path / "sandbox")
    assert result["status"] == "read_only_plan_verified"
    assert result["no_mutations_during_audit"]
    assert result["initial_snapshot_consistent"]
    assert result["reject_changed_file_set"]
    assert result["reject_changed_vector_db"]
    assert result["automatic_repair_executed"] is False
    manifest = result["plan"]
    assert manifest["potentially_inconsistent_items"] >= 4
    assert manifest["status"] == "manual_review_required"
    assert manifest["can_delete_vectors"] is False
    assert manifest["can_change_owners"] is False
    assert manifest["operator_approval_collected"] is False
    assert manifest["apply_supported"] is False
    assert manifest["inventory"]["read_only"] is True
    assert manifest["inventory"]["valid_managed"] >= 1
    assert manifest["inventory"]["foreign_owner"] == 1
    assert manifest["inventory"]["missing_passage_receipt"] >= 1
    assert manifest["inventory"]["missing_source"] >= 1
    assert manifest["inventory"]["unverified_legacy"] >= 1


def test_dry_run_never_emits_private_text_or_source_path(tmp_path):
    result = audit.run(tmp_path / "sandbox")
    encoded = json.dumps(result, ensure_ascii=False)
    assert "INVENTED_AUDIT_REVISION_ONE_TEXT" not in encoded
    assert "fictional-valid.txt" not in encoded
    assert "account_a" not in encoded
    assert str(tmp_path) not in encoded
    assert len(result["plan"]["snapshot_sha256"]) == 64


def test_audit_fails_if_sqlite_missing_or_path_is_symlink(tmp_path):
    with pytest.raises((FileNotFoundError, ValueError)):
        audit.manifest_state(tmp_path / "missing.sqlite3", tmp_path / "other.sqlite3", tmp_path)
    source = tmp_path / "existing.sqlite3"
    conn = sqlite3.connect(source)
    conn.close()
    symlink = tmp_path / "shortcut.sqlite3"
    try:
        symlink.symlink_to(source)
    except (OSError, NotImplementedError):
        pytest.skip("Windows symbolic links unavailable")
    with pytest.raises(ValueError, match="symlink"):
        audit.manifest_state(symlink, source, tmp_path)


def test_plan_never_exposes_an_apply_cli(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "ROOT", tmp_path)
    assert audit.main([]) == 0
    with pytest.raises(PermissionError):
        audit.main(["--run", "--output", "C:/sensitive/report.json"])
    folder = tmp_path / ".tmp/ml314"
    folder.mkdir(parents=True)
    existing = folder / "immutable.json"
    existing.write_text("do not replace", encoding="utf-8")
    with pytest.raises(SystemExit):
        audit.main(["--run", "--output", ".tmp/ml314/immutable.json"])
    assert existing.read_text(encoding="utf-8") == "do not replace"
    with pytest.raises(SystemExit):
        audit.main(["--apply"])
