"""ML.3.12 concurrency/crash-recovery/performance regression (invented data only)."""

from __future__ import annotations

import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from core.rag_source_provenance import SourceLedger
from core.vector_store import LocalVectorCollection
from scripts import benchmark_ml312_concurrency as ml312


def test_vector_sqlite_connections_actually_close(tmp_path):
    store = LocalVectorCollection(tmp_path / "vectors.sqlite3")
    with store._connect() as connection:
        assert connection.execute("SELECT 1").fetchone() == (1,)
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")
    store.add(
        ids=["hello"],
        documents=["synthetic"],
        embeddings=[[1.0, 0.0]],
        metadatas=[{}],
    )
    assert store.count() == 1
    # Windows must be able to release an otherwise-unused backing DB.
    db = store.path
    db.unlink()
    assert not db.exists()


def test_vector_transaction_rolls_back_on_exception(tmp_path):
    store = LocalVectorCollection(tmp_path / "vectors.sqlite3")
    with pytest.raises(RuntimeError, match="crash"), store._connect() as db:
        db.execute(
            "INSERT INTO vectors (id, document, metadata, embedding, dimensions) "
            "VALUES (?, ?, ?, ?, ?)",
            ("not_committed", "synthetic", "{}", b"\x00\x00\x80\x3f", 1),
        )
        raise RuntimeError("crash")
    assert store.count() == 0


def test_ledger_connections_close_and_transactions_rollback(tmp_path):
    ledger = SourceLedger(tmp_path / "data")
    with ledger._connect() as db:
        assert db.execute("SELECT 1").fetchone() == (1,)
    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        db.execute("SELECT 1")
    with pytest.raises(RuntimeError, match="crash"), ledger._connect() as db:
        db.execute(
            "INSERT INTO managed_sources (owner_id,record_id,stored_filename,"
            "document_name,file_sha256,revision) VALUES (?,?,?,?,?,?)",
            ("fake", "r", "f", "f", "abc", 1),
        )
        raise RuntimeError("crash")
    with ledger._connect() as db:
        assert (
            db.execute("SELECT COUNT(*) FROM managed_sources WHERE record_id=?", ("r",)).fetchone()[
                0
            ]
            == 0
        )


def test_concurrent_six_workers_and_tenant_ownership(tmp_path):
    outcome = ml312.thread_probe(tmp_path / "workers", workers=6, docs_each=3)
    assert outcome["pass"], outcome
    assert outcome["attempted_documents"] == 18
    assert outcome["valid_documents"] == 18
    assert outcome["no_cross_owner_contents"]
    assert outcome["error_types"] == []


@pytest.mark.parametrize("mode", sorted(ml312.CRASH_CODES))
def test_real_process_hard_exit_is_safe_after_restart(worker_scratch, mode):
    # Uses os._exit inside a real child interpreter and a synthetic SQLite DB.
    # Child exit is deliberate; the parent survives to inspect durable state.
    outcome = ml312.crash_probe(worker_scratch / mode, mode)
    assert outcome["pass"], outcome
    assert outcome["child_exit"] == ml312.CRASH_CODES[mode]
    assert outcome["vector_rows_left_after_crash"] >= 1
    assert not outcome["stale_source_exposed"]


def test_concurrent_revoke_registration_cannot_resurrect_passages(tmp_path):
    from scripts.benchmark_ml311_provenance import acting_as
    from core.rag_source_provenance import sha256

    data = tmp_path / "data"
    with acting_as("account"):
        ledger = SourceLedger(data)
        ledger.root.mkdir(parents=True, exist_ok=True)
        (ledger.root / "test.txt").write_bytes(b"invented only")
        receipt = ledger.enroll("test-record", "test.txt", "test.txt")
    barrier = Barrier(2)

    def register():
        with acting_as("account"):
            barrier.wait(timeout=5)
            try:
                SourceLedger(data).register_passages(
                    receipt, [("chunk_1", "synthetic_text", None, None)]
                )
                return "registered"
            except PermissionError:
                return "denied"

    def revoke():
        with acting_as("account"):
            barrier.wait(timeout=5)
            SourceLedger(data).revoke("test-record")
            return "revoked"

    with ThreadPoolExecutor(max_workers=2) as pool:
        registering = pool.submit(register)
        revoking = pool.submit(revoke)
        assert registering.result(timeout=10) in ("registered", "denied")
        assert revoking.result(timeout=10) == "revoked"
    with acting_as("account"):
        assert SourceLedger(data).source_is_revoked("test-record")
        assert not SourceLedger(data).valid_passage(
            "chunk_1",
            "synthetic_text",
            {
                "provenance_mode": "managed",
                "owner_id": "account",
                "nome_doc": "test.txt",
                "source_record_id": "test-record",
                "source_file_sha256": receipt.sha256,
                "source_revision": receipt.revision,
                "stored_filename": "test.txt",
                "source_page": None,
                "page_text_sha256": None,
                "chunk_sha256": sha256(b"synthetic_text"),
            },
        )


def test_scale_query_samples_capture_cost_not_fabricated_slo(tmp_path):
    samples = ml312.scale_probe(tmp_path / "scale", volumes=(100, 1000))
    assert [row["chunks"] for row in samples] == [100, 1000]
    for row in samples:
        assert len(row["cosine_query_3runs_ms"]) == 3
        assert row["rag_results"] > 0
        assert row["sqlite_file_bytes"] > 0
        assert row["vector_embedding_computation_included"] is False
        assert row["production_document_pipeline_included"] is False
        assert row["bulk_insert_ms"] >= 0
        assert row["candidate_validation_median_ms"] >= 0


def test_cli_opt_in_no_external_output_or_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(ml312, "ROOT", tmp_path)
    assert ml312.main([]) == 0
    with pytest.raises(PermissionError):
        ml312.main(["--run", "--output", "C:/outside/report.json"])
    with pytest.raises(PermissionError):
        ml312.main(
            [
                "--worker",
                "vector_without_ledger",
                "--scratch",
                str(tmp_path / "outside-scratch"),
            ]
        )
    d = tmp_path / ".tmp/ml312"
    d.mkdir(parents=True)
    target = d / "exists.json"
    target.write_text("no overwrite", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml312.main(["--run", "--output", ".tmp/ml312/exists.json"])
    assert target.read_text(encoding="utf-8") == "no overwrite"


def test_db_default_empty_bm25_fails_closed(tmp_path):
    from unittest.mock import patch
    from ai.rag import RAGService
    from scripts.benchmark_ml311_provenance import StubEncoder, acting_as

    cfg = ml312.settings_for(tmp_path)
    with (
        acting_as("account"),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as decision,
    ):
        decision.return_value.enabled = False
        service = RAGService(settings=cfg)
        try:
            # Deliberately invalid owner metadata: no chunks are authorized.
            service.collection.add(
                ids=["unauthorized"],
                documents=["invented_only"],
                embeddings=[[1.0, 0.0, 0.0, 0.0]],
                metadatas=[{"owner_id": "another-account"}],
            )
            service._bm25_dirty = True
            assert service._bm25_search("invented_only", 3) == ([], [])
            assert service._bm25 is None
            assert service.search_context("invented_only") == []
        finally:
            service.close()


def test_two_python_processes_write_same_account_without_losing_sources(worker_scratch):
    result = ml312.process_parallel_probe(worker_scratch / "processes")
    assert result["pass"], result
    assert result["exit_codes"] == [0, 0]
    assert result["persisted_chunks"] == 10
    assert result["verified_chunks"] == 10


@pytest.fixture
def worker_scratch():
    """Crash-capable child processes only work inside the ignored lab root."""
    area = ml312.ROOT / ".tmp/ml312"
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="pytest-workers-", dir=area, ignore_cleanup_errors=True
    ) as folder:
        yield Path(folder)
