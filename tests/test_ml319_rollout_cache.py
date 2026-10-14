"""ML.3.19: dry-run revocation preflight and opt-in RAG cache integration.

All fixtures synthetic. Existing production data, auth and models untouched.
"""

from __future__ import annotations

import os
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from ai.rag import RAGService
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
from core.rag_source_provenance import SourceLedger
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml312_concurrency import settings_for
from scripts.benchmark_ml316_lab import tenant_fixture
from scripts import preflight_ml319_external_authority as preflight


class SizedEncoder:
    def __init__(self, dim=64):
        self.dim = dim

    def encode(self, lines, **_kwargs):
        output = np.zeros((len(lines), self.dim), dtype=np.float32)
        output[:, 0] = 1.0
        return output


@pytest.fixture
def synthetic(tmp_path, monkeypatch):
    config = settings_for(tmp_path / "fixture")
    config.rag.enable_hybrid_search = False
    config.rag.enable_reranking = False
    config.rag.experimental_exact_cache = True
    config.rag.experimental_cache_budget_mb = 8
    config.rag.experimental_cache_max_accounts = 2
    data = config.data_dir
    root = tmp_path / "external"
    root.mkdir(parents=True)
    RevocationAuthority.provision(root, data_dir=data)
    monkeypatch.setenv(ENV_ROOT, str(root))
    f = tenant_fixture(data, "alice")
    with patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        yield config, f, root


def test_flag_is_off_by_default_and_does_not_allocate_cache(tmp_path):
    cfg = settings_for(tmp_path / "default")
    assert not cfg.rag.experimental_exact_cache
    with acting_as("alice"):
        service = RAGService(settings=cfg)
        try:
            assert service._experimental_cache is None
            assert service._experimental_cache_successes == 0
        finally:
            service.close()


def test_experimental_cache_returns_same_rank_with_verified_managed_source(synthetic):
    cfg, f, root = synthetic
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        baseline_cfg = cfg.model_copy(deep=True)
        baseline_cfg.rag.experimental_exact_cache = False
        baseline = RAGService(settings=baseline_cfg)
        try:
            current = service._dense_search("synthetic query", 5)
            legacy = baseline._dense_search("synthetic query", 5)
            assert current[0] == legacy[0], (current, legacy)
            assert f["managed_id"] in current[0]
            assert service._experimental_cache_successes == 1
            assert service._experimental_cache is not None
            assert service._experimental_cache_fallbacks == 0
        finally:
            baseline.close()
            service.close()


def test_fallback_on_cache_memory_failure_without_exposing_other_owner(synthetic):
    cfg, f, root = synthetic
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        baseline = RAGService(settings=cfg.model_copy(deep=True))
        baseline._experimental_cache_flag = False
        try:
            # Deliberately reject the cache allocation; the exact path still
            # applies the final trusted RAG chunk check to every candidate.
            from core.rag_experimental_cache import MultiTenantCache

            with patch.object(MultiTenantCache, "query", side_effect=MemoryError("test quota")):
                expected = baseline._dense_search("synthetic", 5)
                current = service._dense_search("synthetic", 5)
            assert current[0] == expected[0]
            assert service._experimental_cache_fallbacks == 1
            assert service._experimental_cache_successes == 0
        finally:
            service.close()
            baseline.close()


def test_policy_failure_never_becomes_fallback(synthetic):
    cfg, f, root = synthetic
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        try:
            from core.rag_experimental_cache import MultiTenantCache

            with (
                patch.object(
                    MultiTenantCache, "query", side_effect=PermissionError("external denied")
                ),
                pytest.raises(PermissionError, match="external denied"),
            ):
                service._dense_search("synthetic", 5)
            assert service._experimental_cache_fallbacks == 0
        finally:
            service.close()


def test_no_authority_configured_forces_legacy_without_cache(synthetic, monkeypatch):
    cfg, f, root = synthetic
    monkeypatch.delenv(ENV_ROOT)
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        try:
            response = service._dense_search("synthetic", 5)
            assert response[0]
            assert service._experimental_cache is None
            assert service._experimental_cache_successes == 0
        finally:
            service.close()


def test_revoked_document_not_exposed_after_old_ledger_restore(synthetic, tmp_path):
    from scripts.benchmark_ml317_resilience import backup_database, restore_database

    cfg, f, root = synthetic
    old_ledger = tmp_path / "before-ledger.sqlite3"
    old_vector = tmp_path / "before-vectors.sqlite3"
    backup_database(f["ledger"].path, old_ledger)
    backup_database(f["store"].path, old_vector)
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        try:
            before = service._dense_search("synthetic", 5)
            assert f["managed_id"] in before[0]
            f["ledger"].revoke(f["receipt"].record_id)
            restore_database(old_vector, f["store"].path)
            restore_database(old_ledger, f["ledger"].path)
            after = service._dense_search("synthetic", 5)
            assert f["managed_id"] not in after[0]
            assert service._experimental_cache_fallbacks == 0
            assert f["managed_id"] in f["store"].get_by_ids([f["managed_id"]])
        finally:
            service.close()


def test_missing_external_authority_does_not_enable_experimental_cache(synthetic):
    cfg, f, root = synthetic
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        try:
            (root / "external_revocations.sqlite3").unlink()
            with pytest.raises(PermissionError):
                service._dense_search("synthetic", 5)
            assert service._experimental_cache_fallbacks == 0
        finally:
            service.close()


def test_account_switch_never_returns_first_account_passage(synthetic):
    cfg, f, root = synthetic
    bob = tenant_fixture(cfg.data_dir, "bob")
    with patch.object(RAGService, "_get_model", lambda self: SizedEncoder()), acting_as("alice"):
        service = RAGService(settings=cfg)
        try:
            own = service._dense_search("synthetic", 5)
            assert f["managed_id"] in own[0]
            with acting_as("bob"):
                other = service._dense_search("synthetic", 5)
                assert f["managed_id"] not in other[0]
                assert bob["managed_id"] in other[0]
            assert f["managed_id"] in service._dense_search("synthetic", 5)[0]
        finally:
            service.close()


def test_source_ledger_preflight_detects_unsynced_tombstones(tmp_path, monkeypatch):
    data = tmp_path / "restorable"
    external = tmp_path / "outside"
    external.mkdir()
    authority = RevocationAuthority.provision(external, data_dir=data)
    monkeypatch.delenv(ENV_ROOT, raising=False)
    fixture = tenant_fixture(data, "alice")
    with acting_as("alice"):
        SourceLedger(data).revoke(fixture["receipt"].record_id)
    result = preflight.preflight(data, external)
    assert result["revoked_local"] == 1
    assert result["local_revocations_missing_external"] == 1
    assert not result["production_approved"]
    assert result["status"] == "blocked_for_operator_review"
    assert "Historical revocations require manual reconciliation" in result["issues"]
    assert not result["automatic_sync_performed"]
    # Manual operator action is deliberately outside the preflight.
    authority.revoke("alice", fixture["receipt"].record_id)
    recovered = preflight.preflight(data, external)
    assert recovered["local_revocations_missing_external"] == 0
    assert recovered["operator_acl_confirmed"] is False
    assert recovered["operator_backup_policy_confirmed"] is False


def test_preflight_missing_authority_and_missing_ledger_never_create(tmp_path):
    data = tmp_path / "data"
    result = preflight.preflight(data, None)
    assert result["local_db_present"] is False
    assert result["production_approved"] is False
    assert not (data / "documents" / "rag_source_ledger.sqlite3").exists()


def test_preflight_read_only_without_identity_export(tmp_path):
    data = tmp_path / "data"
    root = tmp_path / "external"
    root.mkdir()
    RevocationAuthority.provision(root, data_dir=data)
    fixture = tenant_fixture(data, "alice")
    before = fixture["ledger"].path.read_bytes()
    report = preflight.preflight(data, root)
    assert before == fixture["ledger"].path.read_bytes()
    assert "alice" not in str(report)
    assert fixture["receipt"].record_id not in str(report)
    assert report["active_managed_records"] == 1
    assert report["authority_available"]


def test_rag_close_clears_optional_cache(synthetic):
    cfg, f, root = synthetic
    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: SizedEncoder()):
        service = RAGService(settings=cfg)
        service._dense_search("synthetic", 5)
        previous = service._experimental_cache
        assert previous is not None
        service.close()
        assert service._experimental_cache is None
        assert not previous._entries


def test_sqlite_data_version_invalidates_even_when_file_metadata_unchanged(synthetic):
    cfg, document, root = synthetic
    with (
        acting_as("alice"),
        patch.object(RAGService, "_get_model", lambda self: SizedEncoder()),
        patch(
            "core.rag_experimental_cache._file_identity",
            return_value=(1, 1, 36_864, 1, 1),
        ),
    ):
        service = RAGService(settings=cfg)
        try:
            original = service._dense_search("synthetic", 5)
            assert document["managed_id"] in original[0]
            document["store"].delete(ids=[document["managed_id"]])
            # Same mocked inode/size/timestamps; separate SQLite connection
            # data_version must still reject the stale cached vector.
            current = service._dense_search("synthetic", 5)
            assert document["managed_id"] not in current[0]
            assert service._experimental_cache_successes == 2
        finally:
            service.close()
