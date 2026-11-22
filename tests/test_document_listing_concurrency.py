"""The web catalog must remain readable while the local encoder is occupied."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

import numpy as np
import pytest

from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.rag_isolation import rag_db_path
from core.rag_source_provenance import SourceLedger
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.vector_store import LocalVectorCollection


@contextmanager
def account(owner):
    with bind_principal(Principal(owner, "user", (("knowledge", ("read", "write")),))):
        yield


class GatedEncoder:
    def __init__(self):
        self.started = Event()
        self.release = Event()
        self.block = False

    def encode(self, values, **_kwargs):
        if self.block:
            self.started.set()
            if not self.release.wait(10):
                raise TimeoutError("Test failed to release the encoder")
        return np.asarray([[1.0, 0.0] for _ in values], dtype=np.float32)


@pytest.fixture
def environment(tmp_path, monkeypatch):
    cfg = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.agent.explicit_module_access = False
    cfg.rag.enable_reranking = False
    cfg.decision.enabled = False
    encoder = GatedEncoder()
    monkeypatch.setattr(RAGService, "_get_model", lambda self: encoder)
    rag = RAGService(settings=cfg)
    records = BusinessRecordService(settings=cfg)
    library = DocumentLibraryService(
        settings=cfg,
        record_service=records,
        rag_service=rag,
        processor=lambda _path, **_kwargs: "FATO_DOCUMENTAL_SINTETICO_123",
    )
    from core.circuit_breaker import get_circuit_breaker

    get_circuit_breaker("rag:index").reset()
    try:
        yield cfg, rag, library, encoder
    finally:
        encoder.release.set()
        library.shutdown()
        rag.close()


def during_index(environment, reader):
    _cfg, rag, _library, encoder = environment
    encoder.block = True

    def index():
        with account("A"):
            return rag.index_document("NOVO_DOCUMENTO_EM_PROCESSAMENTO", "novo.txt")

    done = Event()

    def read():
        result = reader()
        done.set()
        return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        indexing = pool.submit(index)
        reading = None
        try:
            assert encoder.started.wait(3), "Indexing never reached the encoder"
            reading = pool.submit(read)
            assert done.wait(1), "Catalog waited for the occupied inference/indexing lock"
            return reading.result()
        finally:
            encoder.release.set()
            assert indexing.result(timeout=5) > 0
            if reading is not None:
                reading.result(timeout=5)


@pytest.mark.parametrize("reader_owner", ["A", "B"])
def test_catalog_keeps_accounts_separate_during_real_index_work(environment, reader_owner):
    cfg, rag, library, _encoder = environment
    with account("A"):
        rag.index_document("SEGREDO_EXCLUSIVO_A", "anterior-A.txt")
    with account("B"):
        rag.index_document("SEGREDO_EXCLUSIVO_B", "anterior-B.txt")

    def read():
        with account(reader_owner):
            return library.list_documents()

    rows = during_index(environment, read)
    assert [row["filename"] for row in rows] == [f"anterior-{reader_owner}.txt"]
    assert all(row["chunk_count"] == 1 for row in rows)
    assert rag_db_path(cfg.data_dir, "A") != rag_db_path(cfg.data_dir, "B")


@pytest.mark.parametrize("invalid_source", [None, "modified", "revoked", "tampered_chunk"])
def test_snapshot_still_requires_current_managed_source_proof(
    environment, tmp_path, invalid_source
):
    cfg, rag, library, _encoder = environment
    source = tmp_path / "origem.txt"
    source.write_bytes(b"ARQUIVO_FICTICIO_ORIGINAL")
    with account("A"):
        record = library.import_path(source)
        stored, _name = library.resolve_file(record["id"])
        if invalid_source == "modified":
            stored.write_bytes(b"ARQUIVO_ALTERADO")
        elif invalid_source == "revoked":
            SourceLedger(cfg.data_dir).revoke(record["id"])
        elif invalid_source == "tampered_chunk":
            data = rag.collection.get()
            rag.collection.add(
                ids=data["ids"],
                documents=["TRECHO_ALTERADO"],
                metadatas=data["metadatas"],
                embeddings=[[1.0, 0.0]],
            )

    def read():
        with account("A"):
            return rag.document_summaries()

    rows = during_index(environment, read)
    assert [row["name"] for row in rows] == (["origem.txt"] if invalid_source is None else [])


def test_catalog_does_not_create_another_accounts_index(environment):
    cfg, rag, _library, _encoder = environment
    path = rag_db_path(cfg.data_dir, "NEW_ACCOUNT")
    assert not path.exists()
    with account("NEW_ACCOUNT"):
        assert rag.document_summaries() == []
    assert not path.exists()


def test_catalog_snapshot_reads_committed_rows_during_vector_write(tmp_path):
    import sqlite3

    path = tmp_path / "vectors.sqlite3"
    collection = LocalVectorCollection(path)
    collection.add(
        ids=["one"],
        documents=["COMMITTED"],
        embeddings=[[1.0, 0.0]],
        metadatas=[{"nome_doc": "original.txt"}],
    )
    writer = sqlite3.connect(path)
    try:
        writer.execute("BEGIN IMMEDIATE")
        writer.execute("UPDATE vectors SET document='UNCOMMITTED'")
        snapshot = LocalVectorCollection.read_document_snapshot(path)
        assert snapshot == {
            "ids": ["one"],
            "documents": ["COMMITTED"],
            "metadatas": [{"nome_doc": "original.txt"}],
        }
    finally:
        writer.rollback()
        writer.close()
    collection.add(
        ids=["two"],
        documents=["AFTER_READ"],
        embeddings=[[1.0, 0.0]],
        metadatas=[{}],
    )
    assert collection.count() == 2


def test_corrupt_snapshot_is_not_silently_reported_as_empty(tmp_path):
    import sqlite3

    path = tmp_path / "corrupt.sqlite3"
    path.write_bytes(b"NOT_A_DATABASE")
    with pytest.raises(sqlite3.DatabaseError):
        LocalVectorCollection.read_document_snapshot(path)


def test_catalog_rejects_index_path_outside_configured_storage(environment, tmp_path, monkeypatch):
    _cfg, rag, _library, _encoder = environment
    monkeypatch.setattr(
        "core.rag_catalog.rag_db_path", lambda _data, _owner: tmp_path / "outside.sqlite3"
    )
    with account("A"), pytest.raises(PermissionError):
        rag.document_summaries()


def test_malformed_chunk_metadata_is_not_exposed_by_snapshot(environment):
    _cfg, rag, _library, _encoder = environment
    with account("A"):
        rag.collection.add(
            ids=["corrupted"],
            documents=["DADO_NAO_CONFIAVEL"],
            embeddings=[[1.0, 0.0]],
            metadatas=[["malformed"]],
        )
        assert rag.document_summaries() == []
