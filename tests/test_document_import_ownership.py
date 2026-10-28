"""Optional protected import shares the documented upload admission contract."""

import threading
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.settings import Settings


class SyntheticRAG:
    def __init__(self):
        self.indexed = []

    def document_summaries(self):
        return []

    def index_document(self, text, filename, metadata=None):
        self.indexed.append(filename)
        return 1


def test_optin_import_blocks_concurrent_same_name_upload(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    source = tmp_path / "fonte.txt"
    source.write_bytes(b"FONTE FICTICIA PARA IMPORTACAO SINCRONA")
    entered, release = threading.Event(), threading.Event()
    rag = SyntheticRAG()

    def processor(path, **kwargs):
        entered.set()
        assert release.wait(10)
        return Path(path).read_text(encoding="utf-8")

    importer = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    rival = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    results = []
    errors = []

    def import_worker():
        try:
            results.append(importer.import_path(source))
        except Exception as exc:
            errors.append(exc)

    thread = threading.Thread(target=import_worker)
    thread.start()
    try:
        assert entered.wait(5), "import did not enter extractor"
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            rival.submit_upload("fonte.TXT", b"OUTRA ORIGEM FICTICIA")
        assert rival._jobs == {}
        release.set()
        thread.join(timeout=10)
        assert not thread.is_alive()
        assert not errors
        assert len(results) == 1
        assert results[0]["status"] == "Indexado"
        assert len(rag.indexed) == 1
        original, _ = importer.resolve_file(results[0]["id"])
        assert original.read_bytes() == source.read_bytes()
    finally:
        release.set()
        thread.join(timeout=10)
        importer._executor.shutdown(wait=True)
        rival._executor.shutdown(wait=True)
        importer.shutdown()
        rival.shutdown()


def test_optin_import_fails_loudly_and_leaves_durable_terminal_state(tmp_path):
    from core.document_job_ownership import DocumentOwnership

    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    source = tmp_path / "broken.txt"
    source.write_bytes(b"ARQUIVO DE TESTE DE FALHA CONTROLADA")
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=SyntheticRAG(),
        processor=lambda *_a, **_kw: (_ for _ in ()).throw(
            ValueError("FALHA FICTICIA DE PROCESSAMENTO")
        ),
        durable_reindex_ownership=True,
    )
    try:
        with pytest.raises(DocumentLibraryError, match="FALHA FICTICIA"):
            service.import_path(source)
        rows = service.list_documents()
        assert len(rows) == 1
        assert rows[0]["status"] == "Revisar"
        assert rows[0]["file_available"] is True
        assert DocumentOwnership(cfg.data_dir, rows[0]["id"])._snapshot()["state"] == "failed"
    finally:
        service._executor.shutdown(wait=True)
        service.shutdown()
