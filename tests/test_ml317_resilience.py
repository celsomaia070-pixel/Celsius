"""ML.3.17 synthetic reliability gates.

A rollback of the source ledger's tombstone deliberately fails the rollout
gate; the test asserts that the vulnerability is reported, not hidden.
"""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import numpy as np
import pytest

from core.rag_isolation import rag_db_path
from scripts import benchmark_ml317_resilience as lab
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml316_lab import tenant_fixture
from scripts.benchmark_ml316_tenant_cache import MultiTenantCache, _file_identity


@pytest.fixture
def lab_scratch():
    root = lab.ROOT / ".tmp" / "ml317"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="ml317-tests-", dir=root, ignore_cleanup_errors=True
    ) as folder:
        yield Path(folder)


def test_real_processes_revoke_modify_and_delete(lab_scratch):
    report = lab.multiprocess_probe(lab_scratch / "three-workers")
    assert report["pass"], report
    assert report["subprocess_file_edit_exited_zero"]
    assert report["file_change_blocked"]
    assert report["cross_process_tombstone_hidden"]
    assert report["cross_process_deleted_vector_hidden"]
    assert report["cache_rebuilds"] >= 3


def test_backup_rollback_security_gate_must_not_claim_success(lab_scratch):
    report = lab.backup_rollback_probe(lab_scratch / "backups")
    assert report["initially_visible"]
    assert report["revoke_denied"]
    assert report["vectors_only_restore_denied"]
    assert report["cache_rebuilt_after_restore"]
    # Restoring a copy of BOTH source ledger and associated data that predates
    # a deletion removes tombstones. This is an unresolved system-wide risk.
    assert report["revoked_resurrected_by_old_ledger"] is True
    assert report["anti_rollback_protection_present"] is False


def test_restore_checks_sqlite_state_even_when_file_metadata_unchanged(lab_scratch):
    data = lab_scratch / "file-identity"
    fixture = tenant_fixture(data, "owner")
    sqlite_path = fixture["store"].path
    original = _file_identity(sqlite_path)
    assert fixture["store"].get_by_ids([fixture["managed_id"]])
    backup = lab_scratch / "copy.sqlite3"
    lab.backup_database(sqlite_path, backup)
    with acting_as("owner"):
        fixture["store"].delete(ids=[fixture["managed_id"]])
        changed = _file_identity(sqlite_path)
        assert not fixture["store"].get_by_ids([fixture["managed_id"]])
        lab.restore_database(backup, sqlite_path)
        restored = _file_identity(sqlite_path)
    # Windows/SQLite can update rows without changing inode, size or even
    # observable timestamps. File metadata is only an advisory cache hint;
    # PRAGMA data_version and read-back must detect the real state change.
    assert fixture["store"].get_by_ids([fixture["managed_id"]])
    assert isinstance(original, tuple) and isinstance(changed, tuple)
    assert isinstance(restored, tuple)


def test_cache_rebuilds_after_sqlite_restore(lab_scratch):
    data = lab_scratch / "restore"
    fixture = tenant_fixture(data, "owner")
    backup = lab_scratch / "backup-vectors.sqlite3"
    lab.backup_database(fixture["store"].path, backup)
    manager = MultiTenantCache(data, budget_bytes=35_000, max_accounts=1)
    try:
        with acting_as("owner"):
            first = manager.query(fixture["query"])
            assert fixture["managed_id"] in first["ids"]
            fixture["store"].delete(ids=[fixture["managed_id"]])
            assert fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            lab.restore_database(backup, fixture["store"].path)
            restored = manager.query(fixture["query"])
            # This non-revoked restore is allowed. The separate test above
            # proves rollback of the ledger's revoked state is NOT safe.
            assert fixture["managed_id"] in restored["ids"]
            assert manager.builds >= 3
    finally:
        manager.close()


def test_pdf_hash_before_and_after_mutation(lab_scratch):
    report = lab.pdf_hash_probe(lab_scratch / "pdf", payload_mb=4)
    assert report["file_bytes"] > 4 * 1024 * 1024
    assert report["queries"] == 7
    assert report["mutation_blocked"]
    assert report["warm_p95_ms"] >= report["warm_p50_ms"]
    assert report["rehash_each_managed_source"]


def test_rss_and_nominal_lru_budgets_are_not_confused(lab_scratch):
    result = lab.rss_probe(lab_scratch / "rss", tenants=5)
    assert result["all_nominal_budgets_respected"]
    assert result["evictions"] >= 3
    assert result["resident_limit"] == 2
    assert result["peak_rss_sampled_bytes"] >= result["cache_nominal_budget_bytes"]
    assert result["process_rss_is_not_capped_by_matrix_budget"]


def test_worker_cannot_access_non_lab_path(tmp_path):
    with pytest.raises(PermissionError):
        lab.main(["--worker", "revoke", "--scratch", str(tmp_path)])
    with pytest.raises(PermissionError):
        lab.main(["--worker", "delete_vector", "--scratch", str(tmp_path)])


def test_cli_is_inert_and_never_overwrites(lab_scratch):
    assert lab.main([]) == 0
    old = lab_scratch.parent / "already-created.json"
    old.write_text("preserved", encoding="utf-8")
    with pytest.raises(SystemExit):
        lab.main(["--run", "--output", str(old)])
    assert old.read_text("utf-8") == "preserved"


def test_full_lab_reports_blocker_without_approving_rollout(lab_scratch):
    result = lab.run(lab_scratch / "full", pdf_mb=1)
    assert result["status"] == "rollout_blocked_by_security_gap"
    assert result["cache_production_rollout_approved"] is False
    assert result["no_real_data"]
    gates = result["rollout_gates"]
    assert gates["durable_revocation_after_old_ledger_restore"] is False
    assert all(v for k, v in gates.items() if k != "durable_revocation_after_old_ledger_restore")
