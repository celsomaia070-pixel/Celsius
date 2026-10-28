"""W19.2 opt-in integration. All sources and indices are synthetic."""

import hashlib
import threading
import time

import pytest

from core.business_records import BusinessRecordService
from core.document_job_ownership import DocumentOwnership
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.settings import Settings


class FakeRAG:
    def __init__(self):
        self.indexed = []

    def index_document(self, text, name, metadata=None):
        self.indexed.append((name, text))
        return 1

    def document_summaries(self):
        return []


def wait_terminal(service, job_id):
    for _ in range(500):
        state = service.get_job(job_id)
        if state["status"] in service.TERMINAL_JOB_STATUSES:
            return state
        time.sleep(0.01)
    raise AssertionError("synthetic job did not finish")


def test_opt_in_reindex_claim_blocks_second_instance_until_terminal(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    rag = FakeRAG()
    calls = []

    def processing(path, **kwargs):
        calls.append(path)
        entered.set()
        assert release.wait(10)
        return "CONTEUDO FICTICIO PARA SEGURANCA DE CONCORRENCIA"

    primary = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processing,
        durable_reindex_ownership=True,
    )
    secondary = None
    try:
        record = primary._create_pending_record(
            "concurrency.txt", b"FONTE FICTICIA PERSISTIDA PARA INDICE"
        )
        secondary = DocumentLibraryService(
            settings=cfg,
            record_service=BusinessRecordService(settings=cfg),
            rag_service=rag,
            processor=processing,
            durable_reindex_ownership=True,
        )
        first = primary.submit_reindex(record.id)
        assert entered.wait(5)
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            secondary.submit_reindex(record.id)
        assert secondary._jobs == {}
        assert len(calls) == 1
        release.set()
        assert wait_terminal(primary, first["id"])["status"] == "completed"
        primary._executor.submit(lambda: None).result(timeout=10)
        second = secondary.submit_reindex(record.id)
        assert wait_terminal(secondary, second["id"])["status"] == "completed"
        # Terminal job state precedes the ownership release in the worker finally.
        secondary._executor.submit(lambda: None).result(timeout=10)
        assert len(calls) == 2
        claim = DocumentOwnership(cfg.data_dir, record.id)
        assert claim._snapshot()["state"] == "completed"
    finally:
        release.set()
        primary._executor.shutdown(wait=True)
        primary.shutdown()
        if secondary is not None:
            secondary._executor.shutdown(wait=True)
            secondary.shutdown()


def test_stale_active_claim_blocks_reindex_without_changing_record(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    rag = FakeRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        durable_reindex_ownership=True,
    )
    try:
        record = service._create_pending_record(
            "stale.txt", b"FONTE SINTETICA PARA NEGAR RETOMADA AUTOMATICA"
        )
        before = service.record_service.get(record.id)
        lock = DocumentOwnership(cfg.data_dir, record.id)
        digest = hashlib.sha256(service._record_path(record).read_bytes()).hexdigest()
        lock.claim(owner_id="local", source_sha256=digest)
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            service.submit_reindex(record.id)
        assert service._jobs == {}
        assert service.record_service.get(record.id).fields == before.fields
        lock.release(outcome="cancelled")
    finally:
        service.shutdown()


def test_queued_opt_in_cancel_releases_claim_without_running_second_job(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    called = []

    def processor(path, **kwargs):
        called.append(path)
        entered.set()
        assert release.wait(10)
        return "CONTEUDO SINTETICO DE UM PROCESSAMENTO VALIDO"

    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=FakeRAG(),
        processor=processor,
        durable_reindex_ownership=True,
    )
    try:
        first = service._create_pending_record("first.txt", b"PRIMEIRO CONTEUDO FICTICIO")
        second = service._create_pending_record("second.txt", b"SEGUNDO CONTEUDO FICTICIO")
        active = service.submit_reindex(first.id)
        assert entered.wait(5)
        queued = service.submit_reindex(second.id)
        assert service.get_job(queued["id"])["status"] == "queued"
        assert service.cancel_job(queued["id"])["status"] == "cancelled"
        assert DocumentOwnership(cfg.data_dir, second.id)._snapshot()["state"] == "cancelled"
        release.set()
        assert wait_terminal(service, active["id"])["status"] == "completed"
        service._executor.submit(lambda: None).result(timeout=10)
        assert len(called) == 1
        assert service.record_service.get(second.id).fields["status"] == "Interrompido"
    finally:
        release.set()
        service._executor.shutdown(wait=True)
        service.shutdown()


def test_opt_in_detects_source_mutated_after_queue_admission(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    called = []

    def processor(path, **kwargs):
        called.append(path)
        if len(called) == 1:
            entered.set()
            assert release.wait(10)
        return "DOCUMENTO FICTICIO COM TEXTO PESQUISAVEL"

    rag = FakeRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    try:
        first = service._create_pending_record("holder.txt", b"PRIMEIRA FONTE FICTICIA")
        victim = service._create_pending_record("victim.txt", b"SEGUNDA FONTE FICTICIA")
        active = service.submit_reindex(first.id)
        assert entered.wait(5)
        queued = service.submit_reindex(victim.id)
        service._record_path(victim).write_bytes(b"MUTACAO FICTICIA APOS ADMISSAO")
        release.set()
        assert wait_terminal(service, active["id"])["status"] == "completed"
        assert wait_terminal(service, queued["id"])["status"] == "failed"
        service._executor.submit(lambda: None).result(timeout=10)
        assert len(called) == 1
        assert len(rag.indexed) == 1
        assert DocumentOwnership(cfg.data_dir, victim.id)._snapshot()["state"] == "failed"
    finally:
        release.set()
        service._executor.shutdown(wait=True)
        service.shutdown()
