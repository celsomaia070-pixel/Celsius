"""Revocation after admission must prevent experimental vector persistence."""

import threading

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.rag_source_provenance import SourceLedger
from core.settings import Settings


class SyntheticRAG:
    def __init__(self):
        self.calls = []

    def document_summaries(self):
        return []

    def index_document(self, text, filename, metadata=None):
        self.calls.append(filename)
        return 1


def test_revoked_managed_source_denied_at_commit(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    rag = SyntheticRAG()
    commit_entered, continue_commit = threading.Event(), threading.Event()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=lambda *_a, **_k: "DOCUMENTO DE TESTE SEM DADOS REAIS",
        durable_reindex_ownership=True,
    )
    original = service._begin_job_commit

    def paused(job_id):
        commit_entered.set()
        assert continue_commit.wait(10)
        return original(job_id)

    service._begin_job_commit = paused
    try:
        record = service._create_pending_record("to_revoke.txt", b"ARQUIVO FICTICIO PARA REVOGACAO")
        job = service.submit_reindex(record.id)
        assert commit_entered.wait(5)
        SourceLedger(cfg.data_dir).revoke(record.id)
        continue_commit.set()
        service._executor.submit(lambda: None).result(timeout=10)
        assert service.get_job(job["id"])["status"] == "failed"
        assert rag.calls == []
    finally:
        continue_commit.set()
        service._executor.shutdown(wait=True)
        service.shutdown()
