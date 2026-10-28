"""Opt-in cross-instance upload admissions with fictional data only."""

import threading
import time

import pytest

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.settings import Settings


class FakeRAG:
    def __init__(self):
        self.indexed = []

    def document_summaries(self):
        return []

    def index_document(self, text, name, metadata=None):
        self.indexed.append((name, text))
        return 1


def terminal(service, job_id):
    for _ in range(500):
        status = service.get_job(job_id)
        if status["status"] in service.TERMINAL_JOB_STATUSES:
            return status
        time.sleep(0.01)
    raise AssertionError("Synthetic processing timeout")


def test_upload_same_name_cannot_replace_active_file_in_second_instance(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    rag = FakeRAG()

    def processor(path, **kwargs):
        entered.set()
        assert release.wait(10)
        return "EXTRACAO SINTETICA SEM DADOS REAIS"

    first = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    second = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    try:
        initial, document = first.submit_upload(
            "Fonte.txt", b"DOCUMENTO FICTICIO ORIGINAL SEM DADOS PESSOAIS"
        )
        assert entered.wait(5)
        path = first.resolve_file(document["id"])[0]
        before = path.read_bytes()
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            second.submit_upload("fonte.TXT", b"OUTRA VERSAO QUE NAO PODE ENTRAR")
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            second.submit_reindex(document["id"])
        assert first.resolve_file(document["id"])[0].read_bytes() == before
        assert len(first.list_documents()) == 1
        assert second._jobs == {}
        release.set()
        assert terminal(first, initial["id"])["status"] == "completed"
        first._executor.submit(lambda: None).result(timeout=10)
        replacement, current = second.submit_upload(
            "Fonte.txt", b"DOCUMENTO FICTICIO SEGUNDA VERSAO SEM DADOS PESSOAIS"
        )
        assert terminal(second, replacement["id"])["status"] == "completed"
        second._executor.submit(lambda: None).result(timeout=10)
        assert current["id"] == document["id"]
        assert len(rag.indexed) == 2
    finally:
        release.set()
        first._executor.shutdown(wait=True)
        second._executor.shutdown(wait=True)
        first.shutdown()
        second.shutdown()


def test_reindex_admission_blocks_upload_of_same_source(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    rag = FakeRAG()

    def processor(path, **kwargs):
        entered.set()
        assert release.wait(10)
        return "EXTRACAO SINTETICA PARA TESTE DE LOCK"

    a = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    b = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=processor,
        durable_reindex_ownership=True,
    )
    try:
        record = a._create_pending_record("fonte.txt", b"ORIGINAL TOTALMENTE FICTICIO")
        job = a.submit_reindex(record.id)
        assert entered.wait(5)
        before = a.resolve_file(record.id)[0].read_bytes()
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            b.submit_upload("fonte.txt", b"INJETAR VERSAO DURANTE REINDEXACAO")
        assert a.resolve_file(record.id)[0].read_bytes() == before
        assert b._jobs == {}
        release.set()
        assert terminal(a, job["id"])["status"] == "completed"
        a._executor.submit(lambda: None).result(timeout=10)
    finally:
        release.set()
        a._executor.shutdown(wait=True)
        b._executor.shutdown(wait=True)
        a.shutdown()
        b.shutdown()


def test_crashed_upload_keeps_source_and_blocks_unverified_replacement(tmp_path):
    import hashlib
    import os
    import subprocess
    import sys
    import time
    from pathlib import Path

    marker = tmp_path / "synthetic_upload_started.marker"
    script = """
import sys, threading
from pathlib import Path
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.settings import Settings
class Fake:
    def document_summaries(self): return []
    def index_document(self, *_args, **_kw): raise AssertionError("must not index before kill")
cfg=Settings(_env_file=None,base_dir=Path(sys.argv[1]),data_dir=Path(sys.argv[1]) / "data")
svc=DocumentLibraryService(
    settings=cfg,record_service=BusinessRecordService(settings=cfg),
    rag_service=Fake(),processor=lambda *_a,**_kw:threading.Event().wait(90),
    durable_reindex_ownership=True,
)
svc.submit_upload("crash.txt",b"CONTEUDO FICTICIO DE TESTE DE QUEDA")
Path(sys.argv[2]).write_text("READY")
threading.Event().wait(90)
"""
    child = subprocess.Popen(
        [sys.executable, "-c", script, str(tmp_path), str(marker)],
        cwd=str(Path(__file__).resolve().parents[1]),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        env=os.environ.copy(),
    )
    observer = None
    try:
        deadline = time.monotonic() + 12
        while not marker.is_file() and time.monotonic() < deadline:
            assert child.poll() is None, "Synthetic child exited unexpectedly"
            time.sleep(0.05)
        assert marker.is_file(), "Synthetic child did not reach upload admission"
        child.kill()
        child.wait(timeout=10)
        cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
        observer = DocumentLibraryService(
            settings=cfg,
            record_service=BusinessRecordService(settings=cfg),
            rag_service=FakeRAG(),
            durable_reindex_ownership=True,
        )
        item = next(x for x in observer.list_documents() if x["filename"] == "crash.txt")
        source = observer.resolve_file(item["id"])[0]
        original_digest = hashlib.sha256(source.read_bytes()).hexdigest()
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            observer.submit_upload("CRASH.txt", b"NAO SUBSTITUIR ORIGINAL APOS QUEDA")
        with pytest.raises(DocumentLibraryError, match="posse exclusiva"):
            observer.submit_reindex(item["id"])
        assert hashlib.sha256(source.read_bytes()).hexdigest() == original_digest
        assert observer._jobs == {}
        assert item["status"] == "Processando"
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        if observer is not None:
            observer.shutdown()


def test_same_filename_across_accounts_keeps_claims_and_catalog_separate(tmp_path):
    from core.resource_access import Principal, bind_principal

    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()

    def slow_processor(path, **kwargs):
        entered.set()
        assert release.wait(10)
        return "FONTE DE ALPHA TOTALMENTE FICTICIA"

    first = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=FakeRAG(),
        processor=slow_processor,
        durable_reindex_ownership=True,
    )
    second = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=FakeRAG(),
        processor=lambda *_a, **_kw: "FONTE DE BETA TOTALMENTE FICTICIA",
        durable_reindex_ownership=True,
    )
    try:
        with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
            alpha_job, alpha_doc = first.submit_upload("mesmo.txt", b"ARQUIVO FICTICIO ALPHA")
        assert entered.wait(5)
        with bind_principal(Principal("beta", "admin", (("knowledge", ("read", "write")),))):
            beta_job, beta_doc = second.submit_upload("mesmo.txt", b"ARQUIVO FICTICIO BETA")
            assert terminal(second, beta_job["id"])["status"] == "completed"
            assert [item["id"] for item in second.list_documents()] == [beta_doc["id"]]
        release.set()
        with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
            assert terminal(first, alpha_job["id"])["status"] == "completed"
            assert [item["id"] for item in first.list_documents()] == [alpha_doc["id"]]
        assert alpha_doc["id"] != beta_doc["id"]
        with (
            bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))),
            pytest.raises(DocumentLibraryError),
        ):
            first.resolve_file(beta_doc["id"])
        with (
            bind_principal(Principal("beta", "admin", (("knowledge", ("read", "write")),))),
            pytest.raises(DocumentLibraryError),
        ):
            second.resolve_file(alpha_doc["id"])
    finally:
        release.set()
        first._executor.shutdown(wait=True)
        second._executor.shutdown(wait=True)
        first.shutdown()
        second.shutdown()
