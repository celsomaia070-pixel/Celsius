"""ML.3.16 experimental account cache: tenant ACL, LRU, tombstones, races."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pytest

from core.rag_isolation import rag_db_path, trusted_chunk_metadata
from core.resource_access import LOCAL, Principal, bind_principal
from core.vector_store import LocalVectorCollection
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml316_lab import gate_probe, tenant_fixture, timed_probe
from scripts.benchmark_ml316_tenant_cache import AccountMatrix, MultiTenantCache


def test_four_tenants_with_two_slot_global_ram_budget(tmp_path):
    report = gate_probe(tmp_path)
    assert report["pass"], report
    assert report["owners"] == 4
    assert report["max_accounts"] == 2
    assert all(report["gates"].values())
    assert report["memory_budget_bytes"] < 20_000


def test_two_tenants_reuse_one_cache_only_for_same_account(tmp_path):
    base = tmp_path / "data"
    a = tenant_fixture(base, "a")
    b = tenant_fixture(base, "b")
    manager = MultiTenantCache(base, budget_bytes=100_000, max_accounts=2)
    try:
        with acting_as("a"):
            first = manager.query(a["query"])
            assert a["managed_id"] in first["ids"]
            assert b["managed_id"] not in first["ids"]
            assert manager.builds == 1
            second = manager.query(a["query"])
            assert second["ids"] == first["ids"]
            assert manager.builds == 1
        with acting_as("b"):
            second = manager.query(b["query"])
            assert b["managed_id"] in second["ids"]
            assert a["managed_id"] not in second["ids"]
            assert manager.builds == 2
        assert list(manager._entries) == ["a", "b"]
    finally:
        manager.close()


def test_unauthorized_principal_cannot_reuse_cached_owner(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "a")
    manager = MultiTenantCache(base, budget_bytes=100_000)
    try:
        with acting_as("a"):
            assert manager.query(f["query"])["ids"]
        with (
            bind_principal(Principal("a", "user", (("knowledge", ("write",)),))),
            pytest.raises(PermissionError),
        ):
            manager.query(f["query"])
        with bind_principal(LOCAL), pytest.raises(PermissionError):
            manager.query(f["query"])
    finally:
        manager.close()


def test_managed_provenance_is_verified_on_every_query(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "a")
    manager = MultiTenantCache(base)
    try:
        with acting_as("a"):
            assert f["managed_id"] in manager.query(f["query"])["ids"]
            path = f["ledger"].root / f["receipt"].stored_filename
            path.write_text("altered original source", encoding="utf-8")
            assert f["managed_id"] not in manager.query(f["query"])["ids"]
            # Disk file deletion without touching vector/ledger:
            path.unlink()
            assert f["managed_id"] not in manager.query(f["query"])["ids"]
            path.write_text(f["managed_text"], encoding="utf-8")
            assert f["managed_id"] in manager.query(f["query"])["ids"]
    finally:
        manager.close()


def test_durable_tombstone_without_vector_deletion(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):
            assert f["managed_id"] in manager.query(f["query"])["ids"]
            f["ledger"].revoke(f["receipt"].record_id)
            response = manager.query(f["query"])
            assert f["managed_id"] not in response["ids"]
            assert f["store"].get_by_ids([f["managed_id"]])
            assert response["verified_managed"] == 0
    finally:
        manager.close()


def test_source_revision_invalidates_cache_and_old_receipt(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):
            assert f["managed_id"] in manager.query(f["query"])["ids"]
            original = f["ledger"].root / f["receipt"].stored_filename
            original.write_text("NEW_SYNTHETIC_REVISION", encoding="utf-8")
            receipt = f["ledger"].enroll(f["receipt"].record_id, "v2", f["receipt"].stored_filename)
            assert receipt.revision == 2
            response = manager.query(f["query"])
            assert f["managed_id"] not in response["ids"]
            assert manager.builds == 2
            new_text = "NEW_SYNTHETIC_REVISION"
            new_meta = trusted_chunk_metadata(
                owner="owner",
                doc_name="v2",
                text=new_text,
                chunk=new_text,
                chunk_index=0,
                untrusted_metadata=None,
            )
            new_meta.update(
                {
                    "provenance_mode": "managed",
                    "source_record_id": receipt.record_id,
                    "source_file_sha256": receipt.sha256,
                    "source_revision": receipt.revision,
                    "stored_filename": receipt.stored_filename,
                    "source_page": None,
                    "page_text_sha256": None,
                }
            )
            f["store"].add(
                ids=[f["managed_id"]],
                documents=[new_text],
                embeddings=[f["query"].tolist()],
                metadatas=[new_meta],
            )
            f["ledger"].register_passages(receipt, [(f["managed_id"], new_text, None, None)])
            response = manager.query(f["query"])
            assert f["managed_id"] in response["ids"]
            assert new_text in response["documents"]
            assert manager.builds == 3
    finally:
        manager.close()


def test_revoke_between_score_and_delivery_fails_closed(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):

            def revoke():
                f["ledger"].revoke(f["receipt"].record_id)

            with pytest.raises(RuntimeError, match="Ledger changed"):
                manager.query(f["query"], before_return=revoke)
            recovered = manager.query(f["query"])
            assert f["managed_id"] not in recovered["ids"]
    finally:
        manager.close()


def test_delete_between_score_and_delivery_fails_closed(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):
            with pytest.raises(RuntimeError, match="Vector DB changed"):
                manager.query(
                    f["query"], before_return=lambda: f["store"].delete(ids=[f["managed_id"]])
                )
            assert f["managed_id"] not in manager.query(f["query"])["ids"]
    finally:
        manager.close()


def test_forged_managed_receipt_is_not_returned(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    with acting_as("owner"):
        owned = f["store"].get_by_ids([f["managed_id"]])[f["managed_id"]]
        forged = {**owned[1], "source_record_id": "fake-record"}
        f["store"].add(
            ids=["malicious"],
            documents=[owned[0]],
            embeddings=[f["query"].tolist()],
            metadatas=[forged],
        )
        manager = MultiTenantCache(base)
        try:
            assert "malicious" not in manager.query(f["query"])["ids"]
            assert f["managed_id"] in manager.query(f["query"])["ids"]
        finally:
            manager.close()


def test_change_other_account_does_not_reveal_its_documents(tmp_path):
    base = tmp_path / "data"
    a = tenant_fixture(base, "a")
    b = tenant_fixture(base, "b")
    manager = MultiTenantCache(base, budget_bytes=200_000, max_accounts=2)
    try:
        with acting_as("a"):
            manager.query(a["query"])
        with acting_as("b"):
            b["ledger"].revoke(b["receipt"].record_id)
        with acting_as("a"):
            response = manager.query(a["query"])
            assert a["managed_id"] in response["ids"]
            assert b["managed_id"] not in response["ids"]
    finally:
        manager.close()


def test_global_quota_prevents_silent_large_allocations(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner", dims=64, raw_count=32)
    manager = MultiTenantCache(base, budget_bytes=1024)
    try:
        with acting_as("owner"), pytest.raises(MemoryError):
            manager.query(f["query"])
        assert manager.memory_bytes == 0
        assert manager.builds == 0
    finally:
        manager.close()


def test_threaded_five_tenants_all_retrieve_only_own(tmp_path):
    base = tmp_path / "data"
    fixtures = {f"acc_{n}": tenant_fixture(base, f"acc_{n}") for n in range(5)}
    manager = MultiTenantCache(base, budget_bytes=18_000, max_accounts=2)
    try:

        def one(owner):
            f = fixtures[owner]
            with acting_as(owner):
                response = manager.query(f["query"])
                return f["managed_id"] in response["ids"] and all(
                    other not in str(response) for other in fixtures if other != owner
                )

        with ThreadPoolExecutor(max_workers=5) as pool:
            outcome = list(pool.map(one, list(fixtures) * 3))
        assert all(outcome)
        assert manager.memory_bytes <= manager.budget_bytes
        assert len(manager._entries) <= manager.max_accounts
        assert manager.evictions > 0
    finally:
        manager.close()


def test_malformed_vector_and_missing_db_are_denied(tmp_path):
    base = tmp_path / "data"
    tenant_fixture(base, "owner")
    manager = MultiTenantCache(base, budget_bytes=100_000)
    try:
        with acting_as("unknown"), pytest.raises(FileNotFoundError):
            manager.query(np.zeros(64, dtype=np.float32))
        with acting_as("owner"):
            with pytest.raises(ValueError):
                manager.query(np.ones(3, dtype=np.float32), dimension=64)
            with pytest.raises(ValueError):
                manager.query(np.ones(64, dtype=np.float32), top_k=31)
    finally:
        manager.close()


def test_raw_cache_exact_top5_matches_sqlite(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner", raw_count=40)
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):
            expected = f["store"].query(query_embeddings=[f["query"].tolist()], n_results=5)["ids"][
                0
            ]
            actual = manager.query(f["query"])["ids"]
            assert actual == expected
    finally:
        manager.close()


def test_experiment_does_not_write_into_production_rag(tmp_path):
    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    vec = f["store"].path
    before = vec.read_bytes()
    manager = MultiTenantCache(base)
    try:
        with acting_as("owner"):
            assert manager.query(f["query"])["ids"]
    finally:
        manager.close()
    assert vec.read_bytes() == before
    with sqlite3.connect(vec) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "vectors" in tables
    assert not any("ml316" in x for x in tables)


def test_small_benchmark_includes_proofs_and_identical_top5(tmp_path):
    result = timed_probe(tmp_path, count=500, dimension=64, runs=5)
    assert result["full_top5_match"]
    assert result["identical_top5_rankings"] == 5
    assert result["cache_bytes"] == 500 * (64 * 4 + 4)
    assert result["cold_query_plus_cache_build_ms"] >= 0
    assert result["warm_p95_nearest_rank_ms"] >= result["warm_p50_ms"]
    assert result["build_count"] == 1


def test_cli_inert_and_does_not_overwrite_existing_output(tmp_path, monkeypatch):
    from scripts import benchmark_ml316_tenant_cache as module

    monkeypatch.setattr(module, "__file__", str(tmp_path / "scripts" / "module.py"))
    assert module.main([]) == 0
    folder = tmp_path / ".tmp/ml316"
    folder.mkdir(parents=True)
    existing = folder / "existing.json"
    existing.write_text("safe", encoding="utf-8")
    with pytest.raises(SystemExit):
        module.main(["--run", "--output", ".tmp/ml316/existing.json"])
    assert existing.read_text("utf-8") == "safe"
    with pytest.raises(PermissionError):
        module.main(["--run", "--output", "C:/outside.json"])


def test_account_deactivation_during_query_is_denied(tmp_path):
    from types import SimpleNamespace

    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    state = {"active": True}
    principal = Principal("owner", "user", (("knowledge", ("read",)),))

    def resolver(_id):
        return SimpleNamespace(
            id="owner",
            is_active=state["active"],
            role=SimpleNamespace(value="user"),
            module_permissions={"knowledge": ["read"]},
            module_permissions_version=1,
        )

    try:
        with bind_principal(principal, resolver=resolver):
            assert manager.query(f["query"])["ids"]
            with pytest.raises(PermissionError, match="desativada"):
                manager.query(
                    f["query"],
                    before_return=lambda: state.update(active=False),
                )
            state["active"] = True
            assert f["managed_id"] in manager.query(f["query"])["ids"]
    finally:
        manager.close()


def test_module_read_permission_revoked_mid_query(tmp_path):
    from types import SimpleNamespace

    base = tmp_path / "data"
    f = tenant_fixture(base, "owner")
    manager = MultiTenantCache(base)
    state = {"access": True}
    principal = Principal("owner", "user", (("knowledge", ("read",)),))

    def resolver(_id):
        return SimpleNamespace(
            id="owner",
            is_active=True,
            role=SimpleNamespace(value="user"),
            module_permissions={"knowledge": ["read"] if state["access"] else ["write"]},
            module_permissions_version=1,
        )

    try:
        with bind_principal(principal, resolver=resolver):
            assert f["managed_id"] in manager.query(f["query"])["ids"]
            with pytest.raises(PermissionError):
                manager.query(
                    f["query"],
                    before_return=lambda: state.update(access=False),
                )
    finally:
        manager.close()


def test_missing_source_ledger_blocks_cache_creation(tmp_path):
    base = tmp_path / "data"
    with acting_as("owner"):
        path = rag_db_path(base, "owner")
        store = LocalVectorCollection(path)
        doc = "FICTITIOUS_FROM_UNATTESTED_LEDGER"
        store.add(
            ids=["missing-ledger"],
            embeddings=[[1.0, 0.0, 0.0, 0.0]],
            documents=[doc],
            metadatas=[
                trusted_chunk_metadata(
                    owner="owner",
                    doc_name="test",
                    text=doc,
                    chunk=doc,
                    chunk_index=0,
                    untrusted_metadata=None,
                )
            ],
        )
        manager = MultiTenantCache(base)
        try:
            with pytest.raises(FileNotFoundError):
                manager.query(np.array([1.0, 0.0, 0.0, 0.0], np.float32))
        finally:
            manager.close()
