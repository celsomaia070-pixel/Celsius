"""Cooperative document stops preserve source bytes and previously committed indexes."""

import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.operation_control import OperationCancelled, bind_control, check_control
from core.resource_access import Principal, bind_principal, principal_for_user
from core.settings import Settings
from core.web_api import create_app


class FakeCPU:
    device = "cpu"

    def __init__(self):
        self.entered, self.release = threading.Event(), threading.Event()
        self.release.set()

    def encode(self, texts, **_kwargs):
        self.entered.set()
        assert self.release.wait(15)
        return np.ones((len(texts), 2), dtype=np.float32)


@pytest.fixture
def active_library(tmp_path, monkeypatch):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    cfg.voice.enabled = False
    cfg.mobile.enabled = False
    model = FakeCPU()
    rag = RAGService(settings=cfg)
    monkeypatch.setattr(rag, "_get_model", lambda: model)
    monkeypatch.setattr(rag, "_chunk_text_semantic", lambda _text: [])
    service = DocumentLibraryService(
        settings=cfg,
        rag_service=rag,
        record_service=BusinessRecordService(settings=cfg),
        processor=lambda path, **_kwargs: Path(path).read_text(encoding="utf-8"),
    )
    try:
        yield cfg, service, rag, model
    finally:
        model.release.set()
        service._executor.shutdown(wait=True)
        service.shutdown()
        rag.close()


def terminal(service, job_id, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        state = service.get_job(job_id)
        if state["status"] in service.TERMINAL_JOB_STATUSES:
            return state
        time.sleep(0.01)
    pytest.fail("Cooperative document job did not finish")


def hold_extraction(service):
    entered, release = threading.Event(), threading.Event()

    def extract(*_args, **_kwargs):
        entered.set()
        assert release.wait(5)
        return "TEXTO FICTICIO COM ESTADO RETIDO"

    service._processor = extract
    return entered, release


def test_cancel_embedding_preserves_previous_index(active_library, monkeypatch, tmp_path):
    _, service, rag, model = active_library
    source = tmp_path / "manual.txt"
    source.write_text("PROCEDIMENTO FICTICIO LOCAL DE AUDITORIA. " * 180, encoding="utf-8")
    document = service.import_path(source)
    previous = rag.collection.get()
    added = []
    original_add = rag.collection.add

    def tracked_add(*args, **kwargs):
        added.append(True)
        return original_add(*args, **kwargs)

    monkeypatch.setattr(rag.collection, "add", tracked_add)
    model.entered.clear()
    model.release.clear()
    job = service.submit_reindex(document["id"])
    try:
        assert model.entered.wait(5)
        assert service.get_job(job["id"])["can_interrupt"]
        requested = service.cancel_job(job["id"])
        assert requested["status"] == requested["phase"] == "cancelling"
        assert not requested["finished_at"]
        assert service.cancel_job(job["id"])["status"] == "cancelling"
    finally:
        model.release.set()
    stopped = terminal(service, job["id"])
    assert stopped["status"] == "cancelled" and stopped["finished_at"]
    assert added == [] and rag.collection.get() == previous
    assert service.resolve_file(document["id"])[0].read_bytes() == source.read_bytes()
    assert service.list_documents()[0]["status"] == "Interrompido"
    assert not any(key.startswith("_") for key in stopped)


def test_waiting_for_rag_lock_can_stop_without_entering_model(active_library):
    _, service, rag, model = active_library
    with rag._lock:
        job, _ = service.submit_upload("fila_indice.txt", b"TEXTO FICTICIO PARA INDICE LOCAL")
        deadline = time.monotonic() + 2
        while service.get_job(job["id"])["phase"] != "indexing" and time.monotonic() < deadline:
            time.sleep(0.01)
        assert service.cancel_job(job["id"])["status"] == "cancelling"
        assert terminal(service, job["id"], timeout=1)["status"] == "cancelled"
        assert not model.entered.is_set()


def test_stop_is_refused_after_index_persistence_begins(active_library, monkeypatch):
    _, service, rag, _ = active_library
    entered, release = threading.Event(), threading.Event()
    original = rag.collection.add

    def gated_add(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(rag.collection, "add", gated_add)
    job, document = service.submit_upload("gravacao.txt", b"CONTEUDO FICTICIO PARA GRAVACAO")
    try:
        assert entered.wait(5)
        assert not service.get_job(job["id"]).get("can_interrupt", False)
        with pytest.raises(DocumentLibraryError):
            service.cancel_job(job["id"])
        assert service.get_job(job["id"])["status"] == "processing"
    finally:
        release.set()
    assert terminal(service, job["id"])["status"] == "completed"
    assert service.resolve_file(document["id"])[0].is_file()


def test_accepted_background_job_does_not_inherit_parent_stop(active_library):
    _, service, _, _ = active_library
    entered, release = hold_extraction(service)
    parent_cancel = threading.Event()
    try:
        with bind_control(parent_cancel.is_set):
            job, _ = service.submit_upload("aceito.txt", b"ORIGINAL FICTICIO DO TRABALHO ACEITO")
            assert entered.wait(5)
            parent_cancel.set()
        release.set()
        service._executor.submit(lambda: None).result(timeout=5)
        assert service.get_job(job["id"])["status"] == "completed"
    finally:
        release.set()


def test_independent_control_restores_outer_control():
    with bind_control(lambda: True):
        with bind_control(None, inherit=False):
            check_control()
        with pytest.raises(OperationCancelled):
            check_control()
    check_control()


def test_stop_save_failure_is_visible_and_original_remains(active_library, monkeypatch):
    _, service, _, _ = active_library
    entered, release = hold_extraction(service)
    job, document = service.submit_upload("estado.txt", b"ORIGINAL FICTICIO PRESERVADO")
    original = service.record_service.save_record

    def fail(module, title, fields, **kwargs):
        if fields.get("status") == "Interrompido":
            raise OSError("FALHA FICTICIA DE ESTADO")
        return original(module, title, fields, **kwargs)

    try:
        assert entered.wait(5)
        monkeypatch.setattr(service.record_service, "save_record", fail)
        assert service.cancel_job(job["id"])["status"] == "cancelling"
    finally:
        release.set()
    state = terminal(service, job["id"])
    assert state["status"] == "cancelled" and "salvar o estado" in state["error"]
    assert service.record_service.get(document["id"]).fields["status"] == "Processando"
    assert service.list_documents()[0]["status"] == "Interrompido"
    assert service.resolve_file(document["id"])[0].read_bytes() == b"ORIGINAL FICTICIO PRESERVADO"


def test_http_active_stop_is_accepted_and_foreign_owner_blocked(active_library):
    cfg, service, _, _ = active_library
    entered, release = hold_extraction(service)
    app = create_app(settings=cfg, document_service=service)
    users = app.state.user_service
    alpha = users.register("alpha@example.test", "synthetic-password-2026")
    beta = users.register(
        "beta@example.test",
        "synthetic-password-2026",
        module_permissions={"knowledge": ["read", "write"]},
    )
    alpha_token = users.authenticate(alpha.email, "synthetic-password-2026").access_token
    beta_token = users.authenticate(beta.email, "synthetic-password-2026").access_token
    with bind_principal(Principal(alpha.id, "admin", (("knowledge", ("read", "write")),))):
        job, document = service.submit_upload("http.txt", b"ORIGINAL FICTICIO HTTP")
    try:
        assert entered.wait(5)
        with TestClient(app) as client:
            path = f"/api/v1/documents/jobs/{job['id']}/cancel"
            assert (
                client.post(path, headers={"Authorization": f"Bearer {beta_token}"}).status_code
                == 404
            )
            response = client.post(path, headers={"Authorization": f"Bearer {alpha_token}"})
            assert response.status_code == 202, response.text
            assert response.json()["job"]["status"] == "cancelling"
            assert response.json()["job"]["finished_at"] == ""
            release.set()
            with bind_principal(Principal(alpha.id, "admin", (("knowledge", ("read", "write")),))):
                assert terminal(service, job["id"])["status"] == "cancelled"
                assert (
                    service.resolve_file(document["id"])[0].read_bytes()
                    == b"ORIGINAL FICTICIO HTTP"
                )
    finally:
        release.set()
        app.state.chat_coordinator.shutdown()


def test_independent_job_still_honors_fresh_write_revocation(active_library):
    cfg, service, rag, _ = active_library
    entered, release = hold_extraction(service)
    app = create_app(settings=cfg, document_service=service)
    users = app.state.user_service
    user = users.register("revoked@example.test", "synthetic-password-2026")
    token = users.authenticate(user.email, "synthetic-password-2026").access_token
    headers = {"Authorization": f"Bearer {token}"}
    try:
        with TestClient(app) as client:
            accepted = client.post(
                "/api/v1/documents/upload",
                headers={**headers, "X-Celsius-Filename": "privado.txt"},
                content=b"CONTEUDO FICTICIO COM PERMISSAO REVOGADA",
            )
            assert accepted.status_code == 202
            job_id = accepted.json()["job"]["id"]
            assert entered.wait(5)
            users.update_user(user.id, module_permissions={"knowledge": ["read"]})
            assert (
                client.post(f"/api/v1/documents/jobs/{job_id}/cancel", headers=headers).status_code
                == 403
            )
            release.set()
            service._executor.submit(lambda: None).result(timeout=5)
            result = client.get(f"/api/v1/documents/jobs/{job_id}", headers=headers)
            assert result.status_code == 200 and result.json()["job"]["status"] == "failed"
            with bind_principal(principal_for_user(users.get_user(user.id)), users.get_user):
                assert rag.collection.count() == 0
    finally:
        release.set()
        app.state.chat_coordinator.shutdown()
