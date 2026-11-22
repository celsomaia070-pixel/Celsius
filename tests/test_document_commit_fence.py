"""Synthetic commit-stage fences for opt-in durable document ownership."""

import json
import threading
import time

import pytest

from core.business_records import BusinessRecordService
from core.document_job_ownership import DocumentOwnership
from core.documents import DocumentLibraryService
from core.settings import Settings


class CommitRAG:
    def __init__(self):
        self.calls = []

    def document_summaries(self):
        return []

    def index_document(self, text, name, metadata=None):
        self.calls.append(name)
        return 1


@pytest.mark.parametrize("mutation", ["source", "claim", "record"])
def test_commit_refuses_changed_source_claim_or_record(tmp_path, mutation):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    rag = CommitRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=lambda *_a, **_kw: "TEXTO DE TESTE SINTETICO BEM FORMADO",
        durable_reindex_ownership=True,
    )
    entered, resume = threading.Event(), threading.Event()
    original_commit = service._begin_job_commit

    def wait_before_commit(job_id):
        entered.set()
        assert resume.wait(10)
        return original_commit(job_id)

    service._begin_job_commit = wait_before_commit
    try:
        record = service._create_pending_record(
            "fence.txt", b"FONTE TOTALMENTE FICTICIA PARA TESTAR VERSOES"
        )
        job = service.submit_reindex(record.id)
        assert entered.wait(5), "worker must reach commit boundary"
        if mutation == "source":
            service._record_path(record).write_bytes(b"FONTE ALTERADA ENTRE EXTRACAO E GRAVACAO")
        elif mutation == "claim":
            claim = DocumentOwnership(cfg.data_dir, record.id)
            saved = json.loads(claim.metadata_path.read_text(encoding="utf-8"))
            saved["claim_id"] = "tampered-claim"
            claim.metadata_path.write_text(json.dumps(saved), encoding="utf-8")
        else:
            replacement = service.record_service.get(record.id)
            fields = dict(replacement.fields)
            fields["arquivo_local"] = "changed-source.txt"
            service.record_service.save_record(
                replacement.module_id, replacement.title, fields, record_id=record.id
            )
        resume.set()
        service._executor.submit(lambda: None).result(timeout=10)
        assert service.get_job(job["id"])["status"] in {"failed", "superseded"}
        assert rag.calls == [], "commit fence must prevent vector writes"
        assert DocumentOwnership(cfg.data_dir, record.id)._snapshot()["state"] in {
            "failed",
            "superseded",
        }
    finally:
        resume.set()
        service._executor.shutdown(wait=True)
        service.shutdown()
