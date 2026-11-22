"""Authenticated web completion closes only the exact reviewed durable index."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from core.users import UserRole
from core.web_api import create_app
from tests.test_document_completion_reconciliation import (
    completed as _completed_fixture,
    reviewed,
    snapshots,
)

completed = _completed_fixture


@pytest.fixture
def web_completion(completed):
    state = completed
    app = create_app(settings=state.cfg, document_service=state.service)
    users = app.state.user_service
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
        name: {
            "Authorization": "Bearer "
            + users.authenticate(user.email, "synthetic-password").access_token
        }
        for name, user in (
            ("owner", state.owner),
            ("foreign", foreign),
            ("reader", reader),
            ("denied", denied),
        )
    }
    with TestClient(app) as client:
        yield state, client, users, headers


def url(state):
    return f"/api/v1/documents/{state.id}/completion"


def test_review_then_finalize_without_reindex_and_repeat_safely(web_completion):
    state, client, _, headers = web_completion
    before = snapshots(state)
    response = client.get(url(state), headers=headers["owner"])
    assert response.status_code == 200
    assert response.json()["checkpoint"]["pending"] is True
    assert snapshots(state) == before
    assert (
        client.get("/api/v1/documents", headers=headers["owner"]).json()[
            "completion_reconciliation_enabled"
        ]
        is True
    )
    body = {**reviewed(state), "confirmed": True}
    calls, rows, record = list(state.calls), state.rag.collection.get(), state.records.get(state.id)
    response = client.post(url(state), headers=headers["owner"], json=body)
    assert response.status_code == 200
    assert response.json()["completion"] == {
        "document_id": state.id,
        "status": "completed",
        "reindexed": False,
    }
    closed = snapshots(state)
    assert closed != before
    assert client.post(url(state), headers=headers["owner"], json=body).status_code == 200
    assert snapshots(state) == closed
    assert state.calls == calls and state.service._jobs == {}
    assert state.rag.collection.get() == rows
    assert state.records.get(state.id) == record
    assert client.get(url(state), headers=headers["owner"]).json()["checkpoint"]["pending"] is False


@pytest.mark.parametrize(
    "label,expected", [(None, 401), ("foreign", 409), ("reader", 403), ("denied", 403)]
)
def test_completion_requires_current_owner_write(web_completion, label, expected):
    state, client, _, headers = web_completion
    before = snapshots(state)
    body = {**reviewed(state), "confirmed": True}
    for response in (
        client.get(url(state), headers=headers.get(label, {})),
        client.post(url(state), headers=headers.get(label, {}), json=body),
    ):
        assert response.status_code == expected
        assert body["expected_sha256"] not in response.text
    assert snapshots(state) == before


@pytest.mark.parametrize(
    "change,expected",
    [
        ({"confirmed": False}, 409),
        ({"confirmed": "true"}, 422),
        ({"confirmed": 1}, 422),
        ({"expected_ledger_revision": True}, 422),
        ({"expected_ledger_revision": "1"}, 422),
        ({"expected_ledger_revision": 0}, 422),
        ({"expected_index_digest": "0" * 64}, 409),
        ({"extra": "field"}, 422),
    ],
)
def test_strict_reviewed_body_refuses_any_write(web_completion, change, expected):
    state, client, _, headers = web_completion
    before = snapshots(state)
    response = client.post(
        url(state), headers=headers["owner"], json={**reviewed(state), "confirmed": True, **change}
    )
    assert response.status_code == expected
    assert snapshots(state) == before


def test_default_off_capability_and_endpoints(web_completion):
    state, client, _, headers = web_completion
    body = {**reviewed(state), "confirmed": True}
    before = snapshots(state)
    state.service._durable_reindex_ownership = False
    assert client.get(url(state), headers=headers["owner"]).status_code == 404
    assert client.post(url(state), headers=headers["owner"], json=body).status_code == 404
    assert (
        client.get("/api/v1/documents", headers=headers["owner"]).json()[
            "completion_reconciliation_enabled"
        ]
        is False
    )
    assert snapshots(state) == before


def test_revocation_after_review_prevents_completion(web_completion):
    state, client, users, headers = web_completion
    body = {**reviewed(state), "confirmed": True}
    before = snapshots(state)
    users.update_user(state.owner.id, module_permissions={"knowledge": ["read"]})
    assert client.post(url(state), headers=headers["owner"], json=body).status_code == 403
    assert snapshots(state) == before


@pytest.mark.parametrize("method", ["GET", "POST"])
def test_completion_integrity_checks_run_outside_event_loop(web_completion, monkeypatch, method):
    state, client, _, headers = web_completion
    body = {**reviewed(state), "confirmed": True}
    entered, release = threading.Event(), threading.Event()
    name = "inspect_completed_document" if method == "GET" else "reconcile_completed_document"
    original = getattr(state.service, name)

    def gated(*args, **kwargs):
        entered.set()
        assert release.wait(5)
        return original(*args, **kwargs)

    monkeypatch.setattr(state.service, name, gated)
    with ThreadPoolExecutor() as executor:
        pending = executor.submit(
            client.request,
            method,
            url(state),
            headers=headers["owner"],
            **({"json": body} if method == "POST" else {}),
        )
        try:
            assert entered.wait(3)
            started = time.monotonic()
            assert client.get("/api/v1/health", headers=headers["foreign"]).status_code == 200
            assert time.monotonic() - started < 1
            assert not pending.done()
        finally:
            release.set()
        assert pending.result(timeout=5).status_code == 200
