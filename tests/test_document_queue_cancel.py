"""Withdrawing queued document work preserves files, scope and later reindexing."""

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.users import UserRole
from core.web_api import create_app


class SyntheticRAG:
    def __init__(self):
        self.indexed = []

    def index_document(self, text, name, _metadata=None):
        self.indexed.append(name)
        return 1

    def document_summaries(self):
        return []


@pytest.fixture
def queue(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    cfg.voice.enabled = False
    cfg.mobile.enabled = False
    entered, release = threading.Event(), threading.Event()
    extracted = []

    def processor(path, **_kwargs):
        content = Path(path).read_text(encoding="utf-8")
        extracted.append(content)
        entered.set()
        assert release.wait(30)
        return content

    rag = SyntheticRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        processor=processor,
        rag_service=rag,
    )
    try:
        yield cfg, service, rag, entered, release, extracted
    finally:
        release.set()
        service._executor.shutdown(wait=True)
        service.shutdown()


def pair(service, entered):
    first, _ = service.submit_upload("ativo.txt", b"CONTEUDO FICTICIO ATIVO")
    assert entered.wait(5)
    second, document = service.submit_upload("na_fila.txt", b"CONTEUDO FICTICIO NA FILA")
    assert service.get_job(second["id"])["status"] == "queued"
    return first, second, document


def terminal(service, job_id):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        state = service.get_job(job_id)
        if state["status"] in service.TERMINAL_JOB_STATUSES:
            return state
        time.sleep(0.01)
    pytest.fail("Synthetic queued work did not finish")


def test_queued_cancellation_preserves_file_skips_work_and_allows_reindex(queue):
    _, service, rag, entered, release, extracted = queue
    first, second, document = pair(service, entered)
    assert second["can_cancel"]
    cancelled = service.cancel_job(second["id"])
    assert cancelled["phase"] == cancelled["status"] == "cancelled"
    assert not cancelled["can_cancel"] and not cancelled["started_at"]
    assert cancelled["finished_at"] and cancelled["timings"]["processing_ms"] == 0
    assert service.cancel_job(second["id"]) == cancelled
    path, _ = service.resolve_file(document["id"])
    assert path.read_bytes() == b"CONTEUDO FICTICIO NA FILA"
    assert service.record_service.get(document["id"]).fields["status"] == "Interrompido"
    release.set()
    terminal(service, first["id"])
    service._executor.submit(lambda: None).result(timeout=10)
    assert rag.indexed == ["ativo.txt"]
    assert extracted == ["CONTEUDO FICTICIO ATIVO"]
    assert service.get_job(second["id"])["timings"] == cancelled["timings"]
    replacement = service.submit_reindex(document["id"])
    assert terminal(service, replacement["id"])["status"] == "completed"
    assert rag.indexed == ["ativo.txt", "na_fila.txt"]


def test_active_stop_waits_for_current_stage_and_completed_job_remains_completed(queue):
    _, service, _, entered, release, _ = queue
    first, second, _ = pair(service, entered)
    assert service.cancel_job(first["id"])["status"] == "cancelling"
    assert service.get_job(first["id"])["finished_at"] == ""
    release.set()
    assert terminal(service, first["id"])["status"] == "cancelled"
    completed = terminal(service, second["id"])
    assert completed["status"] == "completed"
    assert service.cancel_job(second["id"]) == completed


def test_another_account_cannot_withdraw_or_inspect_queued_work(queue):
    _, service, _, entered, _, _ = queue
    with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
        _, second, _ = pair(service, entered)
    with bind_principal(Principal("beta", "user", (("knowledge", ("read", "write")),))):
        with pytest.raises(DocumentLibraryError, match="nao encontrado"):
            service.cancel_job(second["id"])
        with pytest.raises(DocumentLibraryError):
            service.get_job(second["id"])
    with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
        assert service.get_job(second["id"])["status"] == "queued"


def test_failed_status_save_leaves_queued_work_retryable(queue, monkeypatch):
    _, service, _, entered, _, _ = queue
    _, second, document = pair(service, entered)
    original = service.record_service.save_record

    def fail(module, title, fields, **kwargs):
        if fields.get("status") == "Interrompido":
            raise OSError("FALHA FICTICIA DE PERSISTENCIA")
        return original(module, title, fields, **kwargs)

    monkeypatch.setattr(service.record_service, "save_record", fail)
    with pytest.raises(OSError, match="FALHA FICTICIA"):
        service.cancel_job(second["id"])
    assert service.get_job(second["id"])["status"] == "queued"
    assert service.record_service.get(document["id"]).fields["status"] == "Processando"
    monkeypatch.setattr(service.record_service, "save_record", original)
    assert service.cancel_job(second["id"])["status"] == "cancelled"


def test_withdrawing_old_queue_entry_preserves_newer_reindex_state(queue):
    _, service, rag, entered, release, _ = queue
    first, old, document = pair(service, entered)
    newer = service.submit_reindex(document["id"])
    service.cancel_job(old["id"])
    assert service.record_service.get(document["id"]).fields["status"] == "Processando"
    row = next(item for item in service.list_documents() if item["id"] == document["id"])
    assert row["processing"]["id"] == newer["id"]
    release.set()
    terminal(service, first["id"])
    assert terminal(service, newer["id"])["status"] == "completed"
    assert rag.indexed.count("na_fila.txt") == 1


def test_cancelled_job_survives_same_instance_reopen_and_remains_reindexable(queue):
    _, service, _, entered, release, _ = queue
    first, second, document = pair(service, entered)
    cancelled = service.cancel_job(second["id"])
    release.set()
    terminal(service, first["id"])
    service.shutdown()
    service._resume()
    assert service.get_job(second["id"]) == cancelled
    assert service.resolve_file(document["id"])[0].read_bytes() == b"CONTEUDO FICTICIO NA FILA"
    resumed = service.submit_reindex(document["id"])
    assert terminal(service, resumed["id"])["status"] == "completed"


def test_failed_job_remains_failed_when_withdrawal_is_repeated(queue):
    _, service, _, _, release, _ = queue
    release.set()

    def fail(*_args, **_kwargs):
        raise ValueError("FALHA FICTICIA DE EXTRACAO")

    service._processor = fail
    job, _ = service.submit_upload("falha.txt", b"ORIGINAL FICTICIO PRESERVADO")
    failed = terminal(service, job["id"])
    assert failed["status"] == "failed"
    assert service.cancel_job(job["id"]) == failed


def test_http_cancel_contract_owner_viewer_and_active_request(queue):
    cfg, service, _, entered, release, _ = queue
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
        first, second, document = pair(service, entered)
    with bind_principal(Principal(beta.id, "user", (("knowledge", ("read", "write")),))):
        beta_job, _ = service.submit_upload("beta.txt", b"CONTEUDO FICTICIO DE BETA")
    users.update_user(beta.id, role=UserRole.VIEWER)
    try:
        with TestClient(app) as client:
            alpha_headers = {"Authorization": f"Bearer {alpha_token}"}
            beta_headers = {"Authorization": f"Bearer {beta_token}"}
            for job_id in (second["id"], "unknown"):
                assert (
                    client.post(
                        f"/api/v1/documents/jobs/{job_id}/cancel", headers=beta_headers
                    ).status_code
                    == 403
                )
            users.update_user(beta.id, role=UserRole.USER)
            assert (
                client.post(
                    f"/api/v1/documents/jobs/{second['id']}/cancel", headers=beta_headers
                ).status_code
                == 404
            )
            users.update_user(beta.id, role=UserRole.VIEWER)
            assert (
                client.post(
                    f"/api/v1/documents/jobs/{beta_job['id']}/cancel", headers=beta_headers
                ).status_code
                == 403
            )
            requested = client.post(
                f"/api/v1/documents/jobs/{first['id']}/cancel", headers=alpha_headers
            )
            assert requested.status_code == 202
            assert requested.json()["job"]["status"] == "cancelling"
            assert requested.json()["job"]["finished_at"] == ""
            result = client.post(
                f"/api/v1/documents/jobs/{second['id']}/cancel", headers=alpha_headers
            )
            assert result.status_code == 200 and result.json()["job"]["status"] == "cancelled"
            assert (
                client.get(
                    f"/api/v1/documents/{document['id']}/file", headers=alpha_headers
                ).content
                == b"CONTEUDO FICTICIO NA FILA"
            )
    finally:
        release.set()
        app.state.chat_coordinator.shutdown()
