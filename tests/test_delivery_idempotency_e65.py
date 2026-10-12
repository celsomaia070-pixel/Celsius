"""E6.5: no double delivery/operation on a repeated external request.

All transport calls and business operations in this suite are synthetic.
"""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time

import pytest
from fastapi.testclient import TestClient

from core.chat_service import ChatCoordinator
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.whatsapp_outbox import WhatsAppOutbox


SELF = "5514999999999@s.whatsapp.net"


@pytest.fixture
def outbox(tmp_path):
    data_root = tmp_path / "data"
    return WhatsAppOutbox(data_root / "whatsapp" / "outbox.db", data_root=data_root)


def test_enqueue_same_transport_message_does_not_duplicate_outputs(outbox):
    job = {"response": "Resultado concluído", "attachments": []}
    outbox.enqueue("incoming-a", SELF, job)
    outbox.enqueue("incoming-a", SELF, job)
    assert outbox.counts({SELF})["queued"] == 1
    assert len(outbox.pending({SELF})) == 1


def test_atomic_claim_prevents_two_workers_from_sending_same_item(outbox, tmp_path):
    outbox.enqueue("incoming-a", SELF, {"response": "Synthetic result"})
    second = WhatsAppOutbox(outbox.path, data_root=tmp_path / "data")
    delivery_id = outbox.pending({SELF})[0]["id"]
    barrier = Barrier(2)

    def reserve(instance):
        barrier.wait(timeout=10)
        return instance.claim(delivery_id, SELF)

    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = list(executor.map(reserve, (outbox, second)))
    assert sorted(attempts) == [False, True]
    assert outbox.counts({SELF})["sending"] == 1
    assert outbox.claim(delivery_id, SELF) is False
    assert outbox.transition(delivery_id, "sending", "sent") is True
    assert outbox.transition(delivery_id, "sending", "sent") is False
    assert outbox.counts({SELF})["sent"] == 1


def test_failed_or_revoked_delivery_cannot_be_retried(outbox):
    outbox.enqueue("revoked", SELF, {"response": "Private synthetic result"})
    item = outbox.pending({SELF})[0]
    assert outbox.claim(item["id"], SELF)
    assert outbox.transition(item["id"], "sending", "failed", "Autorização indisponível")
    assert outbox.retry_latest(SELF) is False
    assert outbox.counts({SELF})["queued"] == 0
    assert outbox.counts({SELF})["failed"] == 1


def test_unknown_ack_stays_uncertain_across_restart_until_explicit_retry(outbox, tmp_path):
    outbox.enqueue("unknown", SELF, {"response": "Synthetic result"})
    item = outbox.pending({SELF})[0]
    assert outbox.claim(item["id"], SELF)
    restored = WhatsAppOutbox(outbox.path, data_root=tmp_path / "data")
    assert restored.counts({SELF})["uncertain"] == 1
    assert restored.pending({SELF}) == []
    assert restored.retry_latest(SELF)
    assert len(restored.pending({SELF})) == 1
    assert restored.claim(item["id"], SELF)
    assert restored.transition(item["id"], "sending", "sent")
    assert not restored.retry_latest(SELF)


def test_retry_latest_cannot_reopen_older_uncertain_after_newer_result(outbox):
    outbox.enqueue("older", SELF, {"response": "Older synthetic"})
    old = outbox.pending({SELF})[0]
    assert outbox.claim(old["id"], SELF)
    assert outbox.transition(old["id"], "sending", "uncertain")
    outbox.enqueue("newer", SELF, {"response": "Newer synthetic"})
    new = next(item for item in outbox.pending({SELF}) if item["group_id"] == "newer")
    assert outbox.claim(new["id"], SELF)
    assert outbox.transition(new["id"], "sending", "sent")
    assert not outbox.retry_latest(SELF)
    assert outbox.counts({SELF})["uncertain"] == 1


def test_claim_cannot_take_other_account_or_other_jid(outbox):
    outbox.enqueue("private", SELF, {"response": "Private synthetic"})
    delivery_id = outbox.pending({SELF})[0]["id"]
    assert not outbox.claim(delivery_id, "5514000000000@s.whatsapp.net")
    assert outbox.counts({SELF})["queued"] == 1


def test_duplicate_web_request_returns_original_job_without_second_effect(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    calls = []

    def responder(_prompt, **_kwargs):
        calls.append("mutation-simulated")
        return "Resultado sintético"

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda *_: None,
    )
    try:
        payload = {
            "message": "Produza um texto curto para teste",
            "request_id": "browser-submit-123456789",
        }
        first = coordinator.submit(**payload)
        duplicate = coordinator.submit(**payload)
        assert duplicate["id"] == first["id"]
        assert duplicate["conversation_id"] == first["conversation_id"]
        limit = time.monotonic() + 10
        while time.monotonic() < limit:
            job = coordinator.get_job(first["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed"
        again = coordinator.submit(**payload)
        assert again["id"] == first["id"]
        assert len(calls) == 1
        conversation = coordinator.get_conversation(first["conversation_id"])
        assert sum(msg["role"] == "user" for msg in conversation["messages"]) == 1
    finally:
        coordinator.shutdown()


def test_same_request_id_with_different_payload_is_rejected_before_effect(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda *_: None,
    )
    try:
        first = coordinator.submit(message="Oi", request_id="client-retry-123456789")
        with pytest.raises(ValueError, match="conteúdo diferente"):
            coordinator.submit(message="Outro comando", request_id="client-retry-123456789")
        assert coordinator.get_job(first["id"])["status"] == "completed"
    finally:
        coordinator.shutdown()


def test_intentional_repeat_with_distinct_key_creates_new_turn(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    coordinator = ChatCoordinator(settings=settings, event_hub=EventHub())
    try:
        first = coordinator.submit(message="Oi", request_id="request-one-123456789")
        second = coordinator.submit(message="Oi", request_id="request-two-123456789")
        assert first["id"] != second["id"]
        assert first["conversation_id"] != second["conversation_id"]
    finally:
        coordinator.shutdown()


def test_web_http_replay_does_not_duplicate_job_or_user_message(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "test-pairing-token"
    hub = EventHub()
    coordinator = ChatCoordinator(settings=settings, event_hub=hub)
    app = create_app(settings=settings, event_hub=hub, chat_coordinator=coordinator)
    headers = {"Authorization": "Bearer test-pairing-token"}
    payload = {"message": "Oi", "request_id": "same-web-attempt-123456789"}
    with TestClient(app) as client:
        first = client.post("/api/v1/chat/messages", headers=headers, json=payload)
        second = client.post("/api/v1/chat/messages", headers=headers, json=payload)
        assert first.status_code == 202, first.text
        assert second.status_code == 202, second.text
        a = first.json()["job"]
        b = second.json()["job"]
        assert a["id"] == b["id"]
        assert a["conversation_id"] == b["conversation_id"]
        thread = client.get(
            "/api/v1/chat/conversations/" + a["conversation_id"], headers=headers
        ).json()["conversation"]
        assert sum(msg["role"] == "user" for msg in thread["messages"]) == 1
        collision = client.post(
            "/api/v1/chat/messages",
            headers=headers,
            json={"message": "Confirma uma baixa?", "request_id": payload["request_id"]},
        )
        assert collision.status_code == 400
        invalid = client.post(
            "/api/v1/chat/messages",
            headers=headers,
            json={"message": "Oi", "request_id": "../invalid"},
        )
        assert invalid.status_code == 422


def test_duplicate_prevented_even_if_job_record_is_pruned(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    coordinator = ChatCoordinator(settings=settings, event_hub=EventHub())
    try:
        payload = {"message": "Oi", "request_id": "pruned-request-123456789"}
        first = coordinator.submit(**payload)
        coordinator._jobs.pop(first["id"])
        from core.chat_service import ChatBusyError

        with pytest.raises(ChatBusyError, match="histórico"):
            coordinator.submit(**payload)
    finally:
        coordinator.shutdown()
