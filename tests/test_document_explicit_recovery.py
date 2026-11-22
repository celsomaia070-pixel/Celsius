"""Explicit recovery contract with synthetic child process, no production data."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.document_job_ownership import DocumentOwnership
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.resource_access import Principal, bind_principal
from core.settings import Settings


class FakeRAG:
    def __init__(self):
        self.added = []

    def document_summaries(self):
        return []

    def index_document(self, text, name, metadata=None):
        self.added.append(name)
        return 1


@pytest.fixture
def abandoned(tmp_path):
    root = Path(__file__).resolve().parents[1]
    marker = tmp_path / "entered.json"
    script = """
import json, sys, threading
from pathlib import Path
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.settings import Settings

class RAG:
    def document_summaries(self): return []
    def index_document(self,*args,**kwargs):
        raise AssertionError("Synthetic child must not reach index")

def gated(*args, **kwargs):
    Path(sys.argv[2]).write_text("EXTRACTING", encoding="utf-8")
    threading.Event().wait(90)
    return "SYNTHETIC TEXT THAT MUST NEVER REACH VECTOR WRITES"

cfg = Settings(_env_file=None, base_dir=Path(sys.argv[1]), data_dir=Path(sys.argv[1])/"data")
service = DocumentLibraryService(settings=cfg, record_service=BusinessRecordService(settings=cfg),
    rag_service=RAG(), processor=gated, durable_reindex_ownership=True)
job, doc = service.submit_upload("resume.txt", b"ARQUIVO INTEIRAMENTE FICTICIO PRESERVADO")
print(json.dumps({"job": job["id"], "doc": doc["id"]}),flush=True)
threading.Event().wait(90)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(tmp_path), str(marker)],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=os.environ.copy(),
    )
    rag = FakeRAG()
    service = None
    try:
        assert child.stdout is not None
        initial = json.loads(child.stdout.readline())
        deadline = time.monotonic() + 12
        while not marker.is_file() and time.monotonic() < deadline:
            assert child.poll() is None
            time.sleep(0.05)
        assert marker.is_file()
        cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
        service = DocumentLibraryService(
            settings=cfg,
            record_service=BusinessRecordService(settings=cfg),
            rag_service=rag,
            processor=lambda *_a, **_kw: "TEXTO FICTICIO INDEXAVEL SEGURO",
            durable_reindex_ownership=True,
        )
        checkpoint = service.inspect_recovery(initial["doc"])
        yield service, rag, checkpoint, child
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        if service is not None:
            service._executor.shutdown(wait=True)
            service.shutdown()


def recover(service, checkpoint, **kwargs):
    return service.recover_document_explicit(
        checkpoint["document_id"],
        expected_sha256=checkpoint["sha256"],
        expected_source_claim_id=checkpoint["source_claim_id"],
        expected_filename_claim_id=checkpoint["filename_claim_id"],
        **kwargs,
    )


def test_live_owner_and_missing_confirmation_are_rejected(abandoned):
    service, rag, checkpoint, child = abandoned
    with pytest.raises(DocumentLibraryError, match="Confirmação"):
        recover(service, checkpoint)
    with pytest.raises(DocumentLibraryError, match="processo ativo|posse alterada"):
        recover(service, checkpoint, confirmed=True)
    assert child.poll() is None
    assert service._jobs == {}
    assert rag.added == []


def test_crashed_child_requires_exact_confirmation_then_reindexes_once(abandoned):
    service, rag, checkpoint, child = abandoned
    source, _ = service.resolve_file(checkpoint["document_id"])
    original = source.read_bytes()
    child.kill()
    child.wait(timeout=10)
    with pytest.raises(DocumentLibraryError, match="Checkpoints mudaram"):
        service.recover_document_explicit(
            checkpoint["document_id"],
            expected_sha256=checkpoint["sha256"],
            expected_source_claim_id="stale-id",
            expected_filename_claim_id=checkpoint["filename_claim_id"],
            confirmed=True,
        )
    job = recover(service, checkpoint, confirmed=True)
    service._executor.submit(lambda: None).result(timeout=10)
    assert service.get_job(job["id"])["status"] == "completed"
    assert rag.added == ["resume.txt"]
    assert source.read_bytes() == original
    assert service.record_service.get(checkpoint["document_id"]).fields["status"] == "Indexado"
    assert (
        DocumentOwnership(service.settings.data_dir, checkpoint["document_id"])._snapshot()["state"]
        == "completed"
    )
    with pytest.raises(DocumentLibraryError):
        recover(service, checkpoint, confirmed=True)


def test_wrong_account_and_revoked_write_permissions_deny_preview_and_recovery(abandoned):
    service, rag, checkpoint, child = abandoned
    child.kill()
    child.wait(timeout=10)
    with (
        bind_principal(Principal("other", "admin", (("knowledge", ("read", "write")),))),
        pytest.raises(DocumentLibraryError),
    ):
        service.inspect_recovery(checkpoint["document_id"])
    with bind_principal(Principal("local", "viewer")):
        with pytest.raises(PermissionError):
            service.inspect_recovery(checkpoint["document_id"])
        with pytest.raises(PermissionError):
            recover(service, checkpoint, confirmed=True)
    assert rag.added == []


def test_modified_source_fails_closed_without_job_start(abandoned):
    service, rag, checkpoint, child = abandoned
    child.kill()
    child.wait(timeout=10)
    source, _ = service.resolve_file(checkpoint["document_id"])
    source.write_bytes(b"FONTE CORROMPIDA PARA TESTE NEGATIVO")
    with pytest.raises((DocumentLibraryError, PermissionError)):
        recover(service, checkpoint, confirmed=True)
    assert service._jobs == {}
    assert rag.added == []


def test_audit_failure_refuses_recovery_before_any_takeover(abandoned, monkeypatch):
    service, rag, checkpoint, child = abandoned
    child.kill()
    child.wait(timeout=10)
    import core.store_audit

    monkeypatch.setattr(core.store_audit, "record_write", lambda *_a, **_kw: False)
    with pytest.raises(DocumentLibraryError, match="Auditoria indisponível"):
        recover(service, checkpoint, confirmed=True)
    assert service._jobs == {}
    assert rag.added == []
    source = DocumentOwnership(service.settings.data_dir, checkpoint["document_id"])
    assert source._snapshot()["claim_id"] == checkpoint["source_claim_id"]
    assert source._snapshot()["state"] == "active"
