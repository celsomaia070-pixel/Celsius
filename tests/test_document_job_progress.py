"""Document queue and work phases expose measured times only to their owner."""

import threading
import time

import pytest

from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.resource_access import Principal, bind_principal
from core.settings import Settings


class RecordingHub:
    def __init__(self):
        self.events = []

    def publish(self, event_type, payload):
        self.events.append((event_type, payload))


class SyntheticRAG(RAGService):
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def index_document(self, *_args, _source_receipt=None, _before_commit=None):
        self.entered.set()
        assert self.release.wait(15)
        if _before_commit is not None:
            _before_commit()
        return 2

    def document_summaries(self):
        return []


@pytest.fixture
def library(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    hub, rag = RecordingHub(), SyntheticRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        event_hub=hub,
        rag_service=rag,
        processor=lambda *_a, **_k: "TEXTO FICTICIO PARA INDICE LOCAL",
    )
    try:
        yield service, rag, hub
    finally:
        rag.release.set()
        service._executor.shutdown(wait=True)
        service.shutdown()


def terminal(service, job_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        job = service.get_job(job_id)
        if job["status"] in service.TERMINAL_JOB_STATUSES:
            return job
        time.sleep(0.01)
    pytest.fail("Synthetic document job did not finish")


def test_live_phases_queue_and_terminal_times_are_measured(library):
    service, rag, hub = library
    extracting, release_extraction = threading.Event(), threading.Event()
    original = service._processor

    def extract(*args, **kwargs):
        extracting.set()
        assert release_extraction.wait(15)
        return original(*args, **kwargs)

    service._processor = extract
    try:
        first, first_document = service.submit_upload("primeiro.txt", b"CONTEUDO FICTICIO PRIMEIRO")
        assert extracting.wait(5)
        state = service.get_job(first["id"])
        assert state["phase"] == "extracting" and state["status"] == "processing"
        assert state["created_at"] and state["started_at"] and not state["finished_at"]
        second, second_document = service.submit_upload("segundo.txt", b"CONTEUDO FICTICIO SEGUNDO")
        time.sleep(0.03)
        queued = service.get_job(second["id"])
        assert queued["phase"] == queued["status"] == "queued"
        assert queued["timings"]["queue_ms"] >= 20
        assert queued["timings"]["processing_ms"] == 0
        assert not queued["started_at"] and not queued["finished_at"]
        catalog = {item["id"]: item for item in service.list_documents()}
        assert catalog[first_document["id"]]["processing"]["phase"] == "extracting"
        assert catalog[second_document["id"]]["processing"]["phase"] == "queued"
        release_extraction.set()
        assert rag.entered.wait(15)
        assert service.get_job(first["id"])["phase"] == "indexing"
        rag.release.set()
        complete = terminal(service, first["id"])
        terminal(service, second["id"])
        time.sleep(0.03)
        assert service.get_job(first["id"])["timings"] == complete["timings"]
        assert complete["phase"] == complete["status"] == "completed"
        assert complete["created_at"] <= complete["started_at"] <= complete["finished_at"]
        durations = complete["timings"]
        assert durations["processing_ms"] > 0
        assert (
            abs(durations["total_ms"] - durations["queue_ms"] - durations["processing_ms"]) < 0.01
        )
        phases = [
            payload["job"]["phase"]
            for event, payload in hub.events
            if event == "documents.job" and payload["job"]["id"] == first["id"]
        ]
        assert phases == ["extracting", "indexing", "persisting", "completed"]
        assert not any(key.startswith("_") for key in complete)
    finally:
        release_extraction.set()
        rag.release.set()


@pytest.mark.parametrize("failure_phase", ["extracting", "indexing"])
def test_failure_finishes_measurement_and_preserves_original(library, failure_phase):
    service, rag, _ = library

    def fail(*_args, **_kwargs):
        raise ValueError("FALHA FICTICIA CONTROLADA")

    if failure_phase == "extracting":
        service._processor = fail
    else:
        rag.index_document = fail
    job, document = service.submit_upload("falha.txt", b"ORIGINAL FICTICIO PRESERVADO")
    failed = terminal(service, job["id"])
    assert failed["phase"] == failed["status"] == "failed"
    assert failed["finished_at"] and "FALHA FICTICIA" in failed["error"]
    time.sleep(0.02)
    assert service.get_job(job["id"])["timings"] == failed["timings"]
    path, _ = service.resolve_file(document["id"])
    assert path.read_bytes() == b"ORIGINAL FICTICIO PRESERVADO"


def test_job_progress_is_private_and_reindex_replaces_latest_job(library):
    service, rag, _ = library
    rag.release.set()
    with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
        first, document = service.submit_upload("privado.txt", b"ORIGINAL FICTICIO PRIVADO")
        terminal(service, first["id"])
        second = service.submit_reindex(document["id"])
        terminal(service, second["id"])
        assert service.list_documents()[0]["processing"]["id"] == second["id"]
    with bind_principal(Principal("beta", "user", (("knowledge", ("read", "write")),))):
        assert service.list_documents() == []
        for job in (first, second):
            with pytest.raises(DocumentLibraryError):
                service.get_job(job["id"])
