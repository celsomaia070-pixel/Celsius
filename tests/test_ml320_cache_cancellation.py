"""ML.3.20: espera cancelável, falhas sem fallback e liberação real das matrizes."""

import sqlite3
import threading
import time
from unittest.mock import patch

import numpy as np
import pytest

from ai.rag import RAGService
from core import rag_experimental_cache as cache
from core.operation_control import OperationCancelled, OperationTimeoutError, bind_control
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml312_concurrency import settings_for
from scripts.benchmark_ml316_lab import tenant_fixture


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    cfg = settings_for(tmp_path / "fixture")
    cfg.rag.experimental_exact_cache = True
    cfg.rag.experimental_cache_budget_mb = 8
    external = tmp_path / "authority"
    external.mkdir()
    RevocationAuthority.provision(external, data_dir=cfg.data_dir)
    monkeypatch.setenv(ENV_ROOT, str(external))
    return cfg, tenant_fixture(cfg.data_dir, "alice")


@pytest.mark.parametrize("timeout", [False, True])
def test_lock_wait_obeys_cancel_and_deadline_without_disturbing_holder(fixture, timeout):
    cfg, data = fixture
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=8 * 1024**2)
    held = threading.Event()
    release = threading.Event()

    def holder():
        with manager._guard:
            held.set()
            release.wait(5)

    thread = threading.Thread(target=holder)
    thread.start()
    try:
        assert held.wait(2)
        started = time.monotonic()
        cancel = None if timeout else lambda: time.monotonic() - started >= 0.1
        deadline = started + 0.1 if timeout else None
        with (
            acting_as("alice"),
            bind_control(cancel, deadline),
            pytest.raises(OperationTimeoutError if timeout else OperationCancelled),
        ):
            manager.query(data["query"])
        assert held.is_set() and thread.is_alive()
        assert manager.builds == 0
        # Limite do teste detecta espera indefinida, não promete SLA de cancelamento.
        assert time.monotonic() - started < 2
    finally:
        release.set()
        thread.join(2)
        manager.close()
    assert not thread.is_alive()


def test_build_cancel_after_allocation_closes_connections_and_does_not_publish(
    fixture, monkeypatch
):
    cfg, data = fixture
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=8 * 1024**2)
    handles = []
    cancelled = False
    original_open = cache._readonly
    original_empty = np.empty

    def opened(path):
        connection = original_open(path)
        handles.append(connection)
        return connection

    def allocate(*args, **kwargs):
        nonlocal cancelled
        matrix = original_empty(*args, **kwargs)
        cancelled = True
        return matrix

    monkeypatch.setattr(cache, "_readonly", opened)
    monkeypatch.setattr(cache.np, "empty", allocate)
    with acting_as("alice"), bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
        manager.query(data["query"])
    assert manager.builds == 0 and manager.memory_bytes == 0 and not manager._entries
    assert handles
    for handle in handles:
        with pytest.raises(sqlite3.ProgrammingError):
            handle.execute("SELECT 1")
    assert manager._guard.acquire(blocking=False)
    manager._guard.release()
    manager.close()


def test_scan_cancel_and_timeout_keep_valid_cache_without_rebuild(fixture, monkeypatch):
    cfg, data = fixture
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=8 * 1024**2)
    cancelled = False
    with acting_as("alice"):
        manager.query(data["query"])
        entry = manager._entries["alice"]
        original_score = cache._score_scalar

        def score(*args):
            nonlocal cancelled
            result = original_score(*args)
            cancelled = True
            return result

        monkeypatch.setattr(cache, "_score_scalar", score)
        with bind_control(lambda: cancelled), pytest.raises(OperationCancelled):
            manager.query(data["query"])
        with bind_control(None, time.monotonic() - 1), pytest.raises(OperationTimeoutError):
            manager.query(data["query"])
        assert manager._entries["alice"] is entry and not entry.closed and manager.builds == 1
        monkeypatch.setattr(cache, "_score_scalar", original_score)
        assert data["managed_id"] in manager.query(data["query"])["ids"]
    manager.close()


def test_timeout_during_version_check_does_not_evict_valid_matrix(fixture, monkeypatch):
    cfg, data = fixture
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=8 * 1024**2)
    try:
        with acting_as("alice"):
            manager.query(data["query"])
            entry = manager._entries["alice"]

            def timeout():
                raise OperationTimeoutError()

            monkeypatch.setattr(entry, "_check_version", timeout)
            with pytest.raises(OperationTimeoutError):
                manager.query(data["query"])
            assert manager._entries["alice"] is entry and not entry.closed
            assert manager.builds == 1 and manager.evictions == 0
    finally:
        manager.close()


def test_cancel_at_delivery_does_not_return_result_and_cleanup_ignores_cancel(fixture):
    cfg, data = fixture
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=8 * 1024**2)
    cancelled = False

    def before_return():
        nonlocal cancelled
        cancelled = True

    with acting_as("alice"), bind_control(lambda: cancelled):
        with pytest.raises(OperationCancelled):
            manager.query(data["query"], before_return=before_return)
        entry = manager._entries["alice"]
        manager.close()
    assert entry.closed and entry.matrix.nbytes == entry.norms.nbytes == entry.bytes == 0
    assert not entry.ids and not manager._entries


def test_budget_counts_retained_buffer_of_rejected_rows_and_evicts_safely(fixture):
    cfg, alice = fixture
    bob = tenant_fixture(cfg.data_dir, "bob")
    for owner, data in (("alice", alice), ("bob", bob)):
        with acting_as(owner):
            data["store"].add(
                ids=[f"invalid-{i}" for i in range(64)],
                embeddings=[data["query"].tolist()] * 64,
                documents=["fixture without trusted scope"] * 64,
                metadatas=[{}] * 64,
            )
    estimate = 97 * (64 * 4 + 4)
    manager = cache.MultiTenantCache(cfg.data_dir, budget_bytes=int(estimate * 1.5), max_accounts=2)
    try:
        with acting_as("alice"):
            first = manager.query(alice["query"])
            entry = manager._entries["alice"]
            assert first["cached_vectors"] == 33
            assert entry.bytes == entry.matrix.base.nbytes + entry.norms.nbytes
        with acting_as("bob"):
            result = manager.query(bob["query"])
            assert bob["managed_id"] in result["ids"] and alice["managed_id"] not in result["ids"]
        assert manager.evictions == 1 and entry.closed
        assert list(manager._entries) == ["bob"]
        assert manager.memory_bytes <= manager.budget_bytes
    finally:
        manager.close()


@pytest.mark.parametrize("error", [OperationCancelled, OperationTimeoutError])
def test_rag_integration_does_not_convert_cancel_into_fallback(fixture, error):
    cfg, data = fixture

    class Encoder:
        def encode(self, lines, **kwargs):
            return np.tile(data["query"], (len(lines), 1))

    with acting_as("alice"), patch.object(RAGService, "_get_model", lambda self: Encoder()):
        service = RAGService(settings=cfg)
        try:
            with (
                patch.object(cache.MultiTenantCache, "query", side_effect=error()),
                patch.object(service.collection, "query", side_effect=AssertionError("fallback")),
                pytest.raises(error),
            ):
                service._dense_search("pergunta fictícia", 5)
            assert (
                service._experimental_cache_successes == service._experimental_cache_fallbacks == 0
            )
        finally:
            service.close()
