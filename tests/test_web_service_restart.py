"""Reopening web workers must preserve data and never overlap unfinished work."""

import threading
import time

import httpx
import pytest

from core.business_records import BusinessRecordService
from core.chat_service import ChatBusyError, ChatCoordinator, ChatNotFoundError
from core.conversations import ConversationManager
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import create_app
from core.web_api.events import EventHub
from core.web_api.server import LocalWebApiServer


@pytest.fixture
def cfg(tmp_path):
    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    settings.features.memory = False
    settings.voice.enabled = False
    settings.mobile.enabled = False
    settings.mobile.pairing_token = "synthetic-restart-token"
    settings.agent.explicit_module_access = False
    settings.modules.set_enabled([*settings.modules.enabled, "knowledge"])
    return settings


class FakeRAG:
    def index_document(self, *_args, **_kwargs):
        return 1

    def document_summaries(self):
        return []


def coordinator(cfg, responder=None):
    return ChatCoordinator(
        settings=cfg,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(cfg.data_dir / "conversations"),
        responder=responder or (lambda *_a, **_k: "RESPOSTA_LOCAL_FICTICIA"),
        ensure_model_ready=lambda _: None,
    )


def library(cfg, processor=None):
    return DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=FakeRAG(),
        processor=processor or (lambda *_a, **_k: "TEXTO_FICTICIO_LOCAL"),
    )


def terminal(get_job, job, statuses):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = get_job(job["id"])
        if state["status"] in statuses:
            return state
        time.sleep(0.01)
    pytest.fail("Synthetic worker did not finish")


def test_same_server_serves_chat_and_documents_after_repeated_restart(cfg, monkeypatch):
    import socket

    chat, documents = coordinator(cfg), library(cfg)
    app = create_app(
        settings=cfg, event_hub=chat.event_hub, chat_coordinator=chat, document_service=documents
    )
    monkeypatch.setattr("core.web_api.server.create_app", lambda **_kwargs: app)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=port)
    previous_jobs = []
    try:
        for index in range(3):
            assert server.start(timeout=10)
            with httpx.Client(
                base_url=server.url,
                timeout=5,
                headers={"Authorization": "Bearer synthetic-restart-token"},
            ) as client:
                assert client.get("/api/v1/health").status_code == 200
                response = client.post(
                    "/api/v1/chat/messages", json={"message": "Explique um fluxo ficticio."}
                )
                assert response.status_code == 202, response.text
                job = response.json()["job"]
                assert terminal(chat.get_job, job, chat._TERMINAL_STATUSES)["status"] == "completed"
                for old in previous_jobs:
                    assert chat.get_job(old["id"])["status"] == "completed"
                previous_jobs.append(job)
                uploaded = client.post(
                    "/api/v1/documents/upload",
                    content=b"CONTEUDO_SINTETICO_PRESERVADO",
                    headers={"X-Celsius-Filename": f"documento-{index}.txt"},
                )
                assert uploaded.status_code == 202, uploaded.text
                document_job = uploaded.json()["job"]
                assert (
                    terminal(documents.get_job, document_job, documents.TERMINAL_JOB_STATUSES)[
                        "status"
                    ]
                    == "completed"
                )
                rows = client.get("/api/v1/documents").json()["items"]
                assert len(rows) == index + 1
                assert all(row["status"] == "Indexado" for row in rows)
                assert len(client.get("/api/v1/chat/conversations").json()["items"]) == index + 1
            server.stop(timeout=10)
    finally:
        server.stop(timeout=10)
        chat.shutdown()
        documents.shutdown()


def test_chat_reopen_rejects_unfinished_worker_and_preserves_owner(cfg):
    entered, release = threading.Event(), threading.Event()
    calls = []

    def respond(*_args, **_kwargs):
        calls.append(True)
        entered.set()
        assert release.wait(5)
        return "RESPOSTA_FICTICIA"

    chat = coordinator(cfg, respond)
    owner = Principal("owner-A", "user", (("chat", ("read", "write")),))
    try:
        with bind_principal(owner):
            first = chat.submit(message="Explique uma operacao ficticia.")
        assert entered.wait(3)
        chat.shutdown()
        with pytest.raises(ChatBusyError):
            chat._resume()
        assert len(calls) == 1
        release.set()
        with bind_principal(owner):
            terminal(chat.get_job, first, chat._TERMINAL_STATUSES)
        chat._resume()
        with bind_principal(Principal("owner-B", "user")), pytest.raises(ChatNotFoundError):
            chat.get_job(first["id"])
        with bind_principal(owner):
            second = chat.submit(message="Explique outra operacao ficticia.")
            assert terminal(chat.get_job, second, chat._TERMINAL_STATUSES)["status"] == "completed"
        assert len(calls) == 2
    finally:
        release.set()
        chat.shutdown()


def test_document_reopen_rejects_unfinished_job_and_closed_upload_leaves_no_record(cfg):
    entered, release = threading.Event(), threading.Event()

    def process(*_args, **_kwargs):
        entered.set()
        assert release.wait(5)
        return "TEXTO_FICTICIO_LOCAL"

    documents = library(cfg, process)
    try:
        job, _record = documents.submit_upload("original.txt", b"ORIGINAL_FICTICIO")
        assert entered.wait(3)
        documents.shutdown()
        with pytest.raises(RuntimeError):
            documents._resume()
        files = set(documents.storage_dir.iterdir())
        with pytest.raises(DocumentLibraryError):
            documents.submit_upload("recusado.txt", b"NAO_CRIAR_ARQUIVO")
        assert set(documents.storage_dir.iterdir()) == files
        release.set()
        assert (
            terminal(documents.get_job, job, documents.TERMINAL_JOB_STATUSES)["status"]
            == "completed"
        )
        documents._resume()
        next_job, _ = documents.submit_upload("seguinte.txt", b"DOCUMENTO_SEGUINTE")
        assert (
            terminal(documents.get_job, next_job, documents.TERMINAL_JOB_STATUSES)["status"]
            == "completed"
        )
        assert len(documents.list_documents()) == 2
    finally:
        release.set()
        documents.shutdown()


def test_closed_reindex_does_not_mark_persisted_document_processing(cfg):
    documents = library(cfg)
    try:
        job, pending = documents.submit_upload("pronto.txt", b"ARQUIVO_FICTICIO")
        terminal(documents.get_job, job, documents.TERMINAL_JOB_STATUSES)
        documents.shutdown()
        with pytest.raises(DocumentLibraryError):
            documents.submit_reindex(pending["id"])
        assert documents.list_documents()[0]["status"] == "Indexado"
    finally:
        documents.shutdown()


def test_server_start_stays_unavailable_until_old_document_worker_finishes(cfg, monkeypatch):
    import socket

    entered, release = threading.Event(), threading.Event()

    def process(*_args, **_kwargs):
        entered.set()
        assert release.wait(10)
        return "TEXTO_FICTICIO_LOCAL"

    chat, documents = coordinator(cfg), library(cfg, process)
    app = create_app(
        settings=cfg, event_hub=chat.event_hub, chat_coordinator=chat, document_service=documents
    )
    monkeypatch.setattr("core.web_api.server.create_app", lambda **_kwargs: app)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    server = LocalWebApiServer(settings=cfg, host="127.0.0.1", port=port)
    try:
        assert server.start(timeout=5)
        job, _ = documents.submit_upload("em-processamento.txt", b"FONTE_FICTICIA")
        assert entered.wait(3)
        server.stop(timeout=5)
        assert not server.start(timeout=2)
        release.set()
        assert (
            terminal(documents.get_job, job, documents.TERMINAL_JOB_STATUSES)["status"]
            == "completed"
        )
        assert server.start(timeout=5)
        with httpx.Client(base_url=server.url, timeout=3) as client:
            assert client.get("/api/v1/health").status_code == 200
        assert len(documents.list_documents()) == 1
    finally:
        release.set()
        server.stop(timeout=5)
        chat.shutdown()
        documents.shutdown()
