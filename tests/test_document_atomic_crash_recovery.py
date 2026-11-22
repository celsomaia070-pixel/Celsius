"""Controlled crash between atomic vector/ledger commit and catalog checkpoint.

Uses only temporary data and a synthetic encoder, never the user's models.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.document_job_ownership import DocumentOwnership
from core.documents import DocumentLibraryService
from core.rag_source_provenance import SourceLedger
from core.settings import Settings


def test_crash_after_atomic_vectors_before_catalog_checkpoint_recovers(tmp_path):
    """An abandoned commit is idempotently recovered with exact source receipts."""
    import numpy as np
    from ai.rag import RAGService

    marker = tmp_path / "vector_committed_catalog_pending.marker"
    script = """
import json,sys,time
from pathlib import Path
import numpy as np
from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.settings import Settings

class FakeEncoder:
    device = "cpu"
    def encode(self, texts, **kwargs):
        return np.array([[0.10,0.70,0.30] for text in texts], dtype=np.float32)

class PausingRecords(BusinessRecordService):
    def save_record(self, module_id, title, fields, *args, **kwargs):
        if fields.get("status") == "Indexado":
            Path(sys.argv[2]).write_text("VECTORS_COMMITTED", encoding="utf-8")
            time.sleep(90)
        return super().save_record(module_id,title,fields,*args,**kwargs)

base=Path(sys.argv[1])
cfg=Settings(_env_file=None,base_dir=base,data_dir=base/"data")
cfg.rag.enable_reranking=False
rag=RAGService(settings=cfg)
rag._get_model=lambda: FakeEncoder()
service=DocumentLibraryService(
    settings=cfg, record_service=PausingRecords(settings=cfg),
    rag_service=rag,
    processor=lambda *_a,**_kw: (
        "FONTE TOTALMENTE FICTICIA: validacao de recuperacao"
        " segura e idempotente de documentos apos uma queda do servidor."
    ),
    durable_reindex_ownership=True,
)
job,doc=service.submit_upload(
    "crash_between_stores.txt",
    b"CONTEUDO FICTICIO PARA ENSAIAR TRANSACAO ENTRE VETORES E LEDGER",
)
print(json.dumps({"document_id":doc["id"]}),flush=True)
import threading
threading.Event().wait(90)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(tmp_path), str(marker)],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
    )
    service = None
    try:
        assert child.stdout is not None
        document_id = json.loads(child.stdout.readline())["document_id"]
        deadline = time.monotonic() + 18
        while not marker.exists() and time.monotonic() < deadline:
            assert child.poll() is None, "Controlled child unexpectedly exited"
            time.sleep(0.05)
        assert marker.exists(), "Child did not reach post-vector catalog boundary"
        child.kill()
        child.wait(timeout=10)

        cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
        cfg.rag.enable_reranking = False
        rag = RAGService(settings=cfg)

        class FakeEncoder:
            device = "cpu"

            def encode(self, texts, **kwargs):
                return np.array([[0.10, 0.70, 0.30] for _ in texts], dtype=np.float32)

        rag._get_model = lambda: FakeEncoder()
        record_store = BusinessRecordService(settings=cfg)
        service = DocumentLibraryService(
            settings=cfg,
            record_service=record_store,
            rag_service=rag,
            processor=lambda *_a, **_kw: (
                "FONTE TOTALMENTE FICTICIA: validacao de recuperacao"
                " segura e idempotente de documentos apos uma queda do servidor."
            ),
            durable_reindex_ownership=True,
        )
        before = record_store.get(document_id)
        assert before.fields["status"] == "Processando"
        source, filename = service.resolve_file(document_id)
        unchanged = source.read_bytes()
        saved = rag.collection.get(where={"nome_doc": filename})
        assert len(saved["ids"]) == 1
        ledger = SourceLedger(cfg.data_dir)
        assert ledger.valid_passage(saved["ids"][0], saved["documents"][0], saved["metadatas"][0])
        checkpoint = service.inspect_recovery(document_id)
        job = service.recover_document_explicit(
            document_id,
            expected_sha256=checkpoint["sha256"],
            expected_source_claim_id=checkpoint["source_claim_id"],
            expected_filename_claim_id=checkpoint["filename_claim_id"],
            confirmed=True,
        )
        service._executor.submit(lambda: None).result(timeout=20)
        assert service.get_job(job["id"])["status"] == "completed"
        assert record_store.get(document_id).fields["status"] == "Indexado"
        current = rag.collection.get(where={"nome_doc": filename})
        assert len(current["ids"]) == 1
        assert ledger.valid_passage(
            current["ids"][0], current["documents"][0], current["metadatas"][0]
        )
        assert source.read_bytes() == unchanged
        assert DocumentOwnership(cfg.data_dir, document_id)._snapshot()["state"] == "completed"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        if service is not None:
            service._executor.shutdown(wait=True)
            service.shutdown()
