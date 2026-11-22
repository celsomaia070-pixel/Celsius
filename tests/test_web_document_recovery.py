"""Authenticated, opt-in recovery uses exact checkpoints and current write grants."""

import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.resource_access import bind_principal, principal_for_user
from core.settings import Settings
from core.users import UserRole
from core.web_api import create_app


class FakeRAG:
    def __init__(self):
        self.added = []

    def document_summaries(self):
        return []

    def index_document(self, _text, name, _metadata=None):
        self.added.append(name)
        return 1


@pytest.fixture
def recovery_web(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = cfg.voice.enabled = cfg.decision.enabled = False
    rag = FakeRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=lambda *_a, **_k: "CONTEUDO INTEIRAMENTE FICTICIO PARA RECUPERAR",
        durable_reindex_ownership=True,
    )
    app = create_app(settings=cfg, document_service=service)
    users = app.state.user_service
    owner = users.register("owner@example.test", "synthetic-password")
    foreign = users.register(
        "foreign@example.test",
        "synthetic-password",
        module_permissions={"knowledge": ["read", "write"]},
    )
    reader = users.register(
        "reader@example.test",
        "synthetic-password",
        role=UserRole.VIEWER,
        module_permissions={"knowledge": ["read"]},
    )
    denied = users.register("denied@example.test", "synthetic-password")
    headers = {
        label: {
            "Authorization": "Bearer "
            + users.authenticate(user.email, "synthetic-password").access_token
        }
        for label, user in (
            ("owner", owner),
            ("foreign", foreign),
            ("reader", reader),
            ("denied", denied),
        )
    }
    with bind_principal(principal_for_user(owner), users.get_user):
        record = service._create_pending_record(
            "recovery_synthetic.txt", b"ARQUIVO FICTICIO SEM DADOS DE CLIENTES"
        )
    # A real disposable child leaves active durable claims after its confirmed exit.
    script = """
import hashlib,sys,threading
from pathlib import Path
from core.document_job_ownership import DocumentOwnership
from core.rag_source_provenance import sha256
base,record_id,owner_id,stored = sys.argv[1:]
data=Path(base)/'data'
digest=sha256((data/'documents/files'/stored).read_bytes())
key=hashlib.sha256(f'{owner_id}\\0recovery_synthetic.txt'.encode()).hexdigest()
filename=DocumentOwnership(data,'filename_'+key)
source=DocumentOwnership(data,record_id)
filename.claim(owner_id=owner_id,source_sha256=digest)
source.claim(owner_id=owner_id,source_sha256=digest)
print('CLAIMED',flush=True)
threading.Event().wait(45)
"""
    child = subprocess.Popen(
        [
            sys.executable,
            "-c",
            script,
            str(tmp_path),
            record.id,
            owner.id,
            record.fields["arquivo_local"],
        ],
        cwd=Path(__file__).resolve().parents[1],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        assert child.stdout.readline().strip() == "CLAIMED"
        child.kill()
        child.wait(timeout=10)
        with bind_principal(principal_for_user(owner), users.get_user):
            checkpoint = service.inspect_recovery(record.id)
        with TestClient(app) as client:
            yield client, service, users, owner, headers, checkpoint, rag
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
        service._executor.shutdown(wait=True)
        service.shutdown()
        child.stdout.close()
        child.stderr.close()


def payload(checkpoint, **changes):
    return {
        "expected_sha256": checkpoint["sha256"],
        "expected_source_claim_id": checkpoint["source_claim_id"],
        "expected_filename_claim_id": checkpoint["filename_claim_id"],
        "confirmed": True,
        **changes,
    }


def endpoint(checkpoint):
    return f"/api/v1/documents/{checkpoint['document_id']}/recovery"


def test_owner_previews_then_explicitly_recovers_once(recovery_web):
    client, service, _, _, headers, checkpoint, rag = recovery_web
    url = endpoint(checkpoint)
    response = client.get(url, headers=headers["owner"])
    assert response.status_code == 200
    assert response.json()["checkpoint"] == checkpoint
    assert service._jobs == {} and rag.added == []
    assert (
        client.get("/api/v1/documents", headers=headers["owner"]).json()["recovery_enabled"] is True
    )
    response = client.post(url, headers=headers["owner"], json=payload(checkpoint))
    assert response.status_code == 202
    service._executor.submit(lambda: None).result(timeout=10)
    job = client.get(
        "/api/v1/documents/jobs/" + response.json()["job"]["id"], headers=headers["owner"]
    )
    assert job.json()["job"]["status"] == "completed"
    assert rag.added == ["recovery_synthetic.txt"]
    assert client.post(url, headers=headers["owner"], json=payload(checkpoint)).status_code == 409
    assert rag.added == ["recovery_synthetic.txt"]


@pytest.mark.parametrize(
    "label,expected", [(None, 401), ("foreign", 409), ("reader", 403), ("denied", 403)]
)
def test_recovery_cannot_be_previewed_or_started_without_owner_write(recovery_web, label, expected):
    client, service, _, _, headers, checkpoint, rag = recovery_web
    auth = headers.get(label, {})
    assert client.get(endpoint(checkpoint), headers=auth).status_code == expected
    response = client.post(endpoint(checkpoint), headers=auth, json=payload(checkpoint))
    assert response.status_code == expected
    assert checkpoint["sha256"] not in response.text
    assert service._jobs == {} and rag.added == []


@pytest.mark.parametrize(
    "confirmation,expected", [(False, 409), ("true", 422), (1, 422), (None, 422)]
)
def test_confirmation_is_an_explicit_boolean(recovery_web, confirmation, expected):
    client, service, _, _, headers, checkpoint, rag = recovery_web
    response = client.post(
        endpoint(checkpoint),
        headers=headers["owner"],
        json=payload(checkpoint, confirmed=confirmation),
    )
    assert response.status_code == expected
    assert service._jobs == {} and rag.added == []


def test_disabled_recovery_is_not_exposed(recovery_web):
    client, service, _, _, headers, checkpoint, rag = recovery_web
    service._durable_reindex_ownership = False
    assert client.get(endpoint(checkpoint), headers=headers["owner"]).status_code == 404
    assert (
        client.post(
            endpoint(checkpoint), headers=headers["owner"], json=payload(checkpoint)
        ).status_code
        == 404
    )
    assert (
        client.get("/api/v1/documents", headers=headers["owner"]).json()["recovery_enabled"]
        is False
    )
    assert service._jobs == {} and rag.added == []


def test_changed_checkpoint_and_revoked_write_refuse_dispatch(recovery_web):
    client, service, users, owner, headers, checkpoint, rag = recovery_web
    response = client.post(
        endpoint(checkpoint),
        headers=headers["owner"],
        json=payload(checkpoint, expected_source_claim_id="0" * 32),
    )
    assert response.status_code == 409
    users.update_user(owner.id, module_permissions={"knowledge": ["read"]})
    assert client.get(endpoint(checkpoint), headers=headers["owner"]).status_code == 403
    assert (
        client.post(
            endpoint(checkpoint), headers=headers["owner"], json=payload(checkpoint)
        ).status_code
        == 403
    )
    assert service._jobs == {} and rag.added == []


def test_recovery_preview_does_not_block_the_event_loop(recovery_web, monkeypatch):
    client, service, _, _, headers, checkpoint, _ = recovery_web
    entered, release = threading.Event(), threading.Event()
    original = service.inspect_recovery

    def gated(identifier):
        entered.set()
        assert release.wait(5)
        return original(identifier)

    monkeypatch.setattr(service, "inspect_recovery", gated)
    with ThreadPoolExecutor() as executor:
        pending = executor.submit(client.get, endpoint(checkpoint), headers=headers["owner"])
        try:
            assert entered.wait(3)
            started = time.monotonic()
            assert client.get("/api/v1/health", headers=headers["foreign"]).status_code == 200
            assert time.monotonic() - started < 1
            assert not pending.done()
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 200
