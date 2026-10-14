"""ML.3.18 — rollback-resistant opt-in revocation authority, synthetic SQLite.

No existing user data, no network and no automatic provisioning/activation.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
from core.rag_source_provenance import SourceLedger
from scripts import benchmark_ml318_external_revocations as stage
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml316_lab import tenant_fixture
from scripts.benchmark_ml317_resilience import backup_database, restore_database


@pytest.fixture
def authority(tmp_path, monkeypatch):
    data = tmp_path / "restorable"
    root = tmp_path / "protected"
    root.mkdir()
    anchor = RevocationAuthority.provision(root, data_dir=data)
    monkeypatch.setenv(ENV_ROOT, str(root))
    return data, root, anchor


def test_protected_rollback_keeps_passages_revoked(tmp_path):
    result = stage.protected_rollback(tmp_path / "rollback")
    assert result["pass"], result
    assert result["initial_passage_valid"]
    assert result["locally_revoked"]
    assert result["external_tombstone_written"]
    assert result["rollback_blocks_passage"]
    assert result["external_ledger_still_revoked"]
    assert result["source_receipt_invalid"]
    assert result["ownership_denied_after_rollback"]
    assert result["reenrollment_denied"]
    assert result["unavailable_authority_fails_closed"]
    assert result["cannot_ack_revoke_without_authority"]
    assert result["durable_after_reopen"]
    assert result["owner_separation"]


def test_source_revocation_is_owner_scoped(authority):
    data, root, marker = authority
    with acting_as("alice"):
        marker.revoke("alice", "doc-1")
        assert SourceLedger(data).source_is_revoked("doc-1")
    with acting_as("bob"):
        assert not SourceLedger(data).source_is_revoked("doc-1")
    assert marker.is_revoked("alice", "doc-1")
    assert not marker.is_revoked("bob", "doc-1")


def test_revoke_first_external_before_restorable_ledger(authority, monkeypatch):
    data, root, marker = authority
    fixture = tenant_fixture(data, "owner")
    before = data / "before-ledger.sqlite3"
    backup_database(fixture["ledger"].path, before)
    with acting_as("owner"):
        ledger = SourceLedger(data)

        def injected_failure():
            raise OSError("simulated power interruption before local ledger commit")

        monkeypatch.setattr(ledger, "_connect", injected_failure)
        with pytest.raises(OSError, match="simulated power"):
            ledger.revoke(fixture["receipt"].record_id)
        assert marker.is_revoked("owner", fixture["receipt"].record_id)
        restore_database(before, fixture["ledger"].path)
        assert not SourceLedger(data).validate_source(fixture["receipt"])
        assert not SourceLedger(data).owns_record(
            fixture["receipt"].record_id, fixture["receipt"].stored_filename
        )


def test_if_external_write_fails_local_revocation_is_not_acknowledged(authority, monkeypatch):
    data, root, marker = authority
    fixture = tenant_fixture(data, "owner")
    with acting_as("owner"):
        ledger = SourceLedger(data)

        def injected_failure(*args):
            raise PermissionError("simulated external disk unavailable")

        monkeypatch.setattr(ledger.authority, "revoke", injected_failure)
        with pytest.raises(PermissionError, match="external disk"):
            ledger.revoke(fixture["receipt"].record_id)
        assert not fixture["ledger"].source_is_revoked(fixture["receipt"].record_id)


def test_without_provisioned_authority_configuration_fails_closed(tmp_path, monkeypatch):
    data = tmp_path / "data"
    missing = tmp_path / "not-provisioned"
    missing.mkdir()
    monkeypatch.setenv(ENV_ROOT, str(missing))
    with pytest.raises(PermissionError, match="Autoridade ausente"):
        SourceLedger(data)
    assert not (missing / "external_revocations.sqlite3").exists()
    assert not (data / "documents" / "rag_source_ledger.sqlite3").exists()


def test_authority_deleted_after_startup_denies_all_managed_reads(authority):
    data, root, marker = authority
    fixture = tenant_fixture(data, "owner")
    marker.path.unlink()
    with acting_as("owner"):
        with pytest.raises(PermissionError):
            SourceLedger(data)
        # Already constructed SourceLedger must not treat missing authority
        # as an empty revocation table.
        assert not fixture["ledger"].validate_source(fixture["receipt"])
        assert not fixture["ledger"].owns_record(
            fixture["receipt"].record_id, fixture["receipt"].stored_filename
        )
        with pytest.raises(PermissionError):
            fixture["ledger"].source_is_revoked(fixture["receipt"].record_id)


def test_authority_schema_corruption_is_not_silent(authority):
    data, root, marker = authority
    with sqlite3.connect(marker.path) as conn:
        conn.execute("DROP TABLE revoked_sources")
    with acting_as("owner"):
        with pytest.raises(PermissionError):
            marker.is_revoked("owner", "record-owner")
        with pytest.raises(PermissionError):
            SourceLedger(data).enroll("record-owner", "doc", "fictitious.txt")


def test_authority_path_nested_inside_restorable_data_is_rejected(tmp_path):
    data = tmp_path / "data"
    inner = data / "revocations"
    inner.mkdir(parents=True)
    with pytest.raises(PermissionError, match="fora|data_dir"):
        RevocationAuthority.provision(inner, data_dir=data)


def test_rejects_symlink_authority_root(tmp_path):
    data = tmp_path / "data"
    real = tmp_path / "real"
    real.mkdir()
    alias = tmp_path / "alias"
    try:
        alias.symlink_to(real, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Windows symlink privilege unavailable")
    with pytest.raises(PermissionError, match="simbólico"):
        RevocationAuthority.provision(alias, data_dir=data)


def test_existing_marker_not_silently_reinitialized(authority):
    data, root, marker = authority
    marker.revoke("owner", "doc")
    again = RevocationAuthority.provision(root, data_dir=data)
    assert again.is_revoked("owner", "doc")
    assert marker.path == again.path


def test_parallel_revoke_is_idempotent_and_persistent(authority):
    from concurrent.futures import ThreadPoolExecutor

    data, root, marker = authority

    def attempt(_i):
        RevocationAuthority(root, data_dir=data).revoke("owner", "doc")
        return True

    with ThreadPoolExecutor(max_workers=5) as pool:
        assert all(pool.map(attempt, range(15)))
    with sqlite3.connect(marker.path) as db:
        count = db.execute("SELECT count(*) FROM revoked_sources").fetchone()[0]
    assert count == 1
    assert RevocationAuthority(root, data_dir=data).is_revoked("owner", "doc")


def test_external_revocation_root_can_be_rolled_back_too_and_is_out_of_scope(authority, tmp_path):
    """Honest limitation: not tamperproof against restoring the anchor itself."""
    data, root, marker = authority
    older = tmp_path / "anchor-before.sqlite3"
    backup_database(marker.path, older)
    marker.revoke("owner", "doc")
    assert marker.is_revoked("owner", "doc")
    restore_database(older, marker.path)
    assert not marker.is_revoked("owner", "doc")


def test_subprocess_restored_ledger_still_denies(authority, tmp_path):
    # The test runner uses its own external authority under the ML318 sandbox.
    labroot = stage.ROOT / ".tmp/ml318"
    labroot.mkdir(parents=True, exist_ok=True)
    from tempfile import TemporaryDirectory

    with TemporaryDirectory(
        prefix="subprocess-test-", dir=labroot, ignore_cleanup_errors=True
    ) as folder:
        result = stage.cross_process_external(Path(folder))
    assert result["pass"], result


def test_cli_requires_explicit_run_and_safe_report_path(tmp_path, monkeypatch):
    monkeypatch.setattr(stage, "ROOT", tmp_path)
    assert stage.main([]) == 0
    with pytest.raises(PermissionError):
        stage.main(["--run", "--output", "C:/outside.json"])
    with pytest.raises(PermissionError):
        stage.main(["--worker", "revoke", "--scratch", str(tmp_path)])
    directory = tmp_path / ".tmp/ml318"
    directory.mkdir(parents=True)
    already = directory / "existing.json"
    already.write_text("not overwritten", encoding="utf-8")
    with pytest.raises(SystemExit):
        stage.main(["--run", "--output", ".tmp/ml318/existing.json"])
    assert already.read_text("utf-8") == "not overwritten"


def test_synthetic_benchmark_passes_without_production_rollout():
    from tempfile import TemporaryDirectory

    laboratory = stage.ROOT / ".tmp/ml318"
    laboratory.mkdir(parents=True, exist_ok=True)
    # Worker process deliberately refuses any source path outside .tmp/ml318.
    with TemporaryDirectory(
        prefix="full-test-", dir=laboratory, ignore_cleanup_errors=True
    ) as scratch:
        result = stage.run(Path(scratch))
    assert result["status"] == "external_authority_synthetic_pass", result
    assert result["rollback"]["pass"]
    assert result["cross_process"]["pass"]
    assert result["default_protection_opt_in"]
    assert result["production_cache_still_off"]
    assert not result["enterprise_approved"]
