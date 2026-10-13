"""E6.9: durable web request identity, fail-closed replay after restart.

All stores and requests use temporary paths. No real business mutations.
"""

from concurrent.futures import ThreadPoolExecutor
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from core.chat_request_ledger import ChatRequestLedger
from core.chat_service import ChatBusyError, ChatCoordinator
from core.settings import Settings
from core.web_api import EventHub, create_app


def test_ledger_persists_and_scopes_keys_per_principal(tmp_path):
    ledger = ChatRequestLedger(tmp_path)
    assert ledger.reserve("account-a", "same-request-123456789", "abc")
    assert not ChatRequestLedger(tmp_path).reserve("account-a", "same-request-123456789", "abc")
    assert ledger.reserve("account-b", "same-request-123456789", "different")
    with pytest.raises(ValueError, match="conteúdo diferente"):
        ledger.reserve("account-a", "same-request-123456789", "different")
    with sqlite3.connect(tmp_path / "chat_request_ids.db") as db:
        assert db.execute("SELECT COUNT(*) FROM request_ids").fetchone()[0] == 2
        assert "private prompt" not in str(db.execute("SELECT * FROM request_ids").fetchall())


@pytest.mark.parametrize("_trial", range(12))
def test_two_parallel_ledger_claims_are_atomic(tmp_path, _trial):
    def claim(_):
        return ChatRequestLedger(tmp_path).reserve("owner", "parallel-key-123456789", "finger")

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = list(executor.map(claim, range(2)))
    assert sorted(attempts) == [False, True]


def test_new_python_process_recognizes_reserved_request(tmp_path):
    key = "restarted-process-123456789"
    assert ChatRequestLedger(tmp_path).reserve("local", key, "f" * 64)
    command = (
        "from core.chat_request_ledger import ChatRequestLedger; "
        "import sys; print(ChatRequestLedger(sys.argv[1]).reserve('local', "
        "'restarted-process-123456789', 'f' * 64))"
    )
    result = subprocess.run(
        [sys.executable, "-c", command, str(tmp_path)],
        capture_output=True,
        text=True,
        check=True,
        timeout=15,
    )
    assert result.stdout.strip() == "False"


def test_http_replayed_post_after_server_restart_is_rejected_without_new_job(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "test-pairing-token"
    settings.features.memory = False
    headers = {"Authorization": "Bearer test-pairing-token"}
    payload = {"message": "Oi", "request_id": "restart-post-123456789"}
    first = ChatCoordinator(settings=settings, event_hub=EventHub())
    try:
        with TestClient(create_app(settings=settings, chat_coordinator=first)) as client:
            original = client.post("/api/v1/chat/messages", headers=headers, json=payload)
            assert original.status_code == 202, original.text
            conversation_id = original.json()["job"]["conversation_id"]
            assert (
                client.post("/api/v1/chat/messages", headers=headers, json=payload).json()["job"][
                    "id"
                ]
                == original.json()["job"]["id"]
            )
    finally:
        first.shutdown()

    second = ChatCoordinator(settings=settings, event_hub=EventHub())
    try:
        with TestClient(create_app(settings=settings, chat_coordinator=second)) as client:
            duplicate = client.post("/api/v1/chat/messages", headers=headers, json=payload)
            assert duplicate.status_code == 409
            assert "histórico" in duplicate.json()["error"]
            collision = client.post(
                "/api/v1/chat/messages",
                headers=headers,
                json={**payload, "message": "Outro pedido"},
            )
            assert collision.status_code == 400
            conversation = client.get(
                f"/api/v1/chat/conversations/{conversation_id}", headers=headers
            ).json()["conversation"]
            assert sum(msg["role"] == "user" for msg in conversation["messages"]) == 1
            intentional = client.post(
                "/api/v1/chat/messages",
                headers=headers,
                json={"message": "Oi", "request_id": "intentional-new-123456789"},
            )
            assert intentional.status_code == 202
    finally:
        second.shutdown()


def test_storage_failure_does_not_create_or_dispatch_job(tmp_path, monkeypatch):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    coordinator = ChatCoordinator(settings=settings, event_hub=EventHub())
    monkeypatch.setattr(
        coordinator._request_ledger,
        "reserve",
        lambda *args: (_ for _ in ()).throw(sqlite3.OperationalError("private filename")),
    )
    try:
        with pytest.raises(ChatBusyError, match="Nenhuma nova tarefa"):
            coordinator.submit(message="Oi", request_id="storage-error-123456789")
        assert coordinator._jobs == {}
    finally:
        coordinator.shutdown()


def test_crash_after_reservation_never_reexecutes_same_request(tmp_path, monkeypatch):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    coordinator = ChatCoordinator(settings=settings, event_hub=EventHub())
    monkeypatch.setattr(
        coordinator.conversations,
        "add_message",
        lambda *args, **kw: (_ for _ in ()).throw(OSError("simulated crash")),
    )
    payload = {"message": "Oi", "request_id": "interrupted-post-123456789"}
    try:
        with pytest.raises(OSError, match="simulated crash"):
            coordinator.submit(**payload)
    finally:
        coordinator.shutdown()
    restarted = ChatCoordinator(settings=settings, event_hub=EventHub())
    try:
        with pytest.raises(ChatBusyError, match="histórico"):
            restarted.submit(**payload)
        assert restarted._jobs == {}
    finally:
        restarted.shutdown()


def test_concurrent_first_bootstrap_in_separate_python_processes(tmp_path):
    command = (
        "from core.chat_request_ledger import ChatRequestLedger; "
        "import sys; print(ChatRequestLedger(sys.argv[1]).reserve('local', "
        "'concurrent-first-123456789', 'e' * 64))"
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", command, str(tmp_path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(2)
    ]
    output = []
    for process in processes:
        stdout, stderr = process.communicate(timeout=15)
        assert process.returncode == 0, stderr
        output.append(stdout.strip())
    assert sorted(output) == ["False", "True"]
