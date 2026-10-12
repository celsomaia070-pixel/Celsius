"""E6.8: transport shutdown does not hang delivery or replay uncertain effects.

All transport and message identifiers are synthetic. No WhatsApp network traffic.
"""

from concurrent.futures import ThreadPoolExecutor
import json
from queue import Empty, Queue
from threading import Event
from types import SimpleNamespace

import pytest

from core.settings import Settings
from core.users import UserService
from core.web_api.events import EventHub
from core.whatsapp import WhatsAppService
from core.whatsapp_outbox import WhatsAppOutbox


SELF = "5514999999999@s.whatsapp.net"


class FakeInput:
    def __init__(self):
        self.written = Event()

    def write(self, data):
        self.data = data
        self.written.set()

    def flush(self):
        pass


class FakeProcess:
    def __init__(self):
        self.stdin = FakeInput()
        self.stdout = []

    def poll(self):
        return None


@pytest.fixture
def service(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = False
    users = UserService(settings.data_dir)
    owner = users.register("recovery@example.test", "test-password-123")
    svc = WhatsAppService(
        settings=settings,
        coordinator=SimpleNamespace(),
        user_service=users,
        event_hub=EventHub(),
    )
    svc.config["owner_id"] = owner.id
    svc._state = "connected"
    svc._self_ids = {SELF}
    try:
        yield svc
    finally:
        svc._process = None
        svc.shutdown()
        svc.db.close()


def test_subprocess_eof_releases_pending_send_without_waiting_thirty_seconds(service):
    process = FakeProcess()
    service._process = process
    with ThreadPoolExecutor(max_workers=1) as executor:
        send = executor.submit(service._rpc, "send", jid=SELF, text="synthetic")
        assert process.stdin.written.wait(3)
        service._read(process)
        with pytest.raises(RuntimeError, match="Conexão encerrada"):
            send.result(timeout=3)
    assert service._state == "error"
    diagnostic = json.loads((service.root / "status.json").read_text(encoding="utf-8"))
    assert diagnostic["state"] == "error"
    assert diagnostic["self_chat_available"] is False
    assert SELF not in str(diagnostic)
    assert not service._requests


def test_send_disconnected_after_write_is_uncertain_and_not_auto_replayed(service, monkeypatch):
    monkeypatch.setattr(service, "_delivery_allowed", lambda _: True)
    service.outbox.enqueue("original-operation", SELF, {"response": "Synthetic report"})
    process = FakeProcess()
    service._process = process
    with ThreadPoolExecutor(max_workers=1) as executor:
        delivery = executor.submit(service._deliver_results)
        assert process.stdin.written.wait(3)
        service._read(process)
        delivery.result(timeout=3)

    assert service.outbox.counts({SELF})["uncertain"] == 1
    assert service.outbox.pending({SELF}) == []
    restored = WhatsAppOutbox(service.outbox.path, data_root=service.settings.data_dir)
    assert restored.counts({SELF})["uncertain"] == 1
    assert restored.pending({SELF}) == []


def test_eof_from_old_process_does_not_release_new_process_waiters(service):
    old_process, new_process = FakeProcess(), FakeProcess()
    old_waiter, new_waiter = Queue(maxsize=1), Queue(maxsize=1)
    service._process = new_process
    service._requests = {"old": (old_process, old_waiter), "new": (new_process, new_waiter)}
    service._read(old_process)
    assert old_waiter.get_nowait()["ok"] is False
    with pytest.raises(Empty):
        new_waiter.get_nowait()
    assert service._state == "connected"
    assert not (service.root / "status.json").exists()


def test_duplicate_transport_result_cannot_crash_reader_when_waiter_filled(service):
    process = FakeProcess()
    waiter = Queue(maxsize=1)
    original = {"ok": True, "result": {"message_id": "synthetic"}}
    waiter.put_nowait(original)
    service._requests["request-1"] = (process, waiter)
    service.receive({"type": "result", "request_id": "request-1", "ok": True})
    assert waiter.get_nowait() is original


def test_explicit_pre_send_disconnection_returns_to_queue_for_reconnection(service, monkeypatch):
    from core.whatsapp import DeliveryUnavailableError

    monkeypatch.setattr(service, "_delivery_allowed", lambda _: True)
    service.outbox.enqueue("original-operation", SELF, {"response": "Synthetic report"})
    process = FakeProcess()
    service._process = process
    with ThreadPoolExecutor(max_workers=1) as executor:
        delivery = executor.submit(service._deliver_results)
        assert process.stdin.written.wait(3)
        request_id = json.loads(process.stdin.data)["id"]
        service.receive(
            {
                "type": "result",
                "request_id": request_id,
                "ok": False,
                "code": "NOT_CONNECTED",
                "error": "WhatsApp desconectado.",
            }
        )
        delivery.result(timeout=3)
    assert service.outbox.counts({SELF})["queued"] == 1
    assert service.outbox.counts({SELF})["uncertain"] == 0
    assert len(service.outbox.pending({SELF})) == 1
    assert "reconectar" in service._error


def test_race_disconnected_error_is_distinguishable_from_unknown_send(service):
    from core.whatsapp import DeliveryUnavailableError

    process = FakeProcess()
    service._process = process
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(service._rpc, "send", jid=SELF, text="synthetic")
        assert process.stdin.written.wait(3)
        service.receive(
            {
                "type": "result",
                "request_id": json.loads(process.stdin.data)["id"],
                "ok": False,
                "code": "NOT_CONNECTED",
                "error": "WhatsApp desconectado.",
            }
        )
        with pytest.raises(DeliveryUnavailableError):
            pending.result(timeout=3)


def test_intentional_logout_does_not_become_false_connection_error(service):
    process = FakeProcess()
    service._process = process
    service.receive({"type": "logged_out"})
    assert service._state == "disconnected"
    service._read(process)
    assert service._state == "disconnected"
    status = json.loads((service.root / "status.json").read_text(encoding="utf-8"))
    assert status["state"] == "disconnected"
