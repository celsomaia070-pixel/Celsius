"""Limites e cancelamento da fila não podem duplicar execução ou cruzar donos."""

import threading
import time

import pytest

from core.chat_service import ChatBusyError, ChatCoordinator, ChatNotFoundError
from core.operation_control import OperationCancelled
from core.resource_access import Principal, bind_principal, bound_principal
from core.settings import Settings
from core.web_api.events import EventHub


def make_queue(tmp_path, responder, **limits):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    return ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda _: None,
        **limits,
    )


def wait(coordinator, job):
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        state = coordinator.get_job(job["id"])
        if state["status"] in {"completed", "failed", "cancelled"}:
            return state
        time.sleep(0.01)
    pytest.fail("Fila não concluiu o pedido")


def blocking():
    entered, release = threading.Event(), threading.Event()
    calls = []

    def respond(prompt, **kwargs):
        calls.append(prompt["pergunta"])
        if len(calls) == 1:
            entered.set()
            assert release.wait(3)
        return "Resposta local de teste"

    return respond, entered, release, calls


def test_fifo_identity_limit_and_model_wait_measurement(tmp_path):
    respond, entered, release, calls = blocking()
    coordinator = make_queue(tmp_path, respond)
    try:
        first = coordinator.submit(message="Explique energia e entropia")
        assert entered.wait(2)
        second = coordinator.submit(message="Explique o teorema de Bayes")
        assert second["status"] == "queued"
        with pytest.raises(ChatBusyError, match="Limite"):
            coordinator.submit(message="Explique a gravitação")
        assert len(calls) == 1
        release.set()
        assert wait(coordinator, first)["status"] == "completed"
        final = wait(coordinator, second)
        assert final["status"] == "completed"
        assert final["timings"]["phases_ms"]["queue_wait"] > 0
        assert calls == ["Explique energia e entropia", "Explique o teorema de Bayes"]
    finally:
        release.set()
        coordinator.shutdown()


def test_other_identity_can_queue_but_cannot_cancel_foreign_job(tmp_path):
    respond, entered, release, calls = blocking()
    coordinator = make_queue(tmp_path, respond, queue_per_identity=1)
    try:
        with bind_principal(Principal("alpha", "user")):
            first = coordinator.submit(message="Explique energia e entropia")
            assert entered.wait(2)
            with pytest.raises(ChatBusyError):
                coordinator.submit(message="Explique a gravitação")
        with bind_principal(Principal("beta", "user")):
            second = coordinator.submit(message="Explique o teorema de Bayes")
            with pytest.raises(ChatNotFoundError):
                coordinator.cancel(first["id"])
            release.set()
            assert wait(coordinator, second)["status"] == "completed"
    finally:
        release.set()
        coordinator.shutdown()


def test_global_limit_even_with_different_identities(tmp_path):
    respond, entered, release, _ = blocking()
    coordinator = make_queue(tmp_path, respond, queue_limit=2)
    try:
        first = coordinator.submit(message="Explique energia e entropia")
        assert entered.wait(2)
        with bind_principal(Principal("beta", "user")):
            coordinator.submit(message="Explique o teorema de Bayes")
        with bind_principal(Principal("gamma", "user")), pytest.raises(ChatBusyError):
            coordinator.submit(message="Explique a gravitação")
        assert coordinator.get_job(first["id"])["status"] == "running"
    finally:
        release.set()
        coordinator.shutdown()


def test_repeated_queued_cancellations_leave_no_executable_backlog(tmp_path):
    respond, entered, release, calls = blocking()
    coordinator = make_queue(tmp_path, respond)
    try:
        coordinator.submit(message="Explique energia e entropia")
        assert entered.wait(2)
        for _ in range(12):
            queued = coordinator.submit(message="Explique o teorema de Bayes")
            assert coordinator.cancel(queued["id"])["status"] == "cancelled"
        survivor = coordinator.submit(message="Explique a gravitação")
        assert len(coordinator._pending) == 1
        release.set()
        assert wait(coordinator, survivor)["status"] == "completed"
        assert calls == ["Explique energia e entropia", "Explique a gravitação"]
    finally:
        release.set()
        coordinator.shutdown()


def test_dispatch_failure_does_not_stall_following_job(tmp_path, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    coordinator = make_queue(tmp_path, lambda *_args, **_kwargs: "Resposta de teste")
    original = coordinator._run
    counter = []

    def run(*args):
        counter.append(1)
        if len(counter) == 1:
            entered.set()
            assert release.wait(3)
            raise RuntimeError("Falha antes de entrar no turno")
        return original(*args)

    monkeypatch.setattr(coordinator, "_run", run)
    try:
        first = coordinator.submit(message="Explique energia e entropia")
        assert entered.wait(2)
        second = coordinator.submit(message="Explique o teorema de Bayes")
        release.set()
        assert wait(coordinator, first)["status"] == "failed"
        assert wait(coordinator, second)["status"] == "completed"
    finally:
        release.set()
        coordinator.shutdown()


def test_shutdown_finishes_queued_jobs_and_rejects_new_admission(tmp_path):
    respond, entered, release, _ = blocking()
    coordinator = make_queue(tmp_path, respond)
    coordinator.submit(message="Explique energia e entropia")
    assert entered.wait(2)
    queued = coordinator.submit(message="Explique o teorema de Bayes")
    try:
        coordinator.shutdown()
        assert coordinator.get_job(queued["id"])["status"] == "cancelled"
        with pytest.raises(ChatBusyError):
            coordinator.submit(message="quem é voce?")
    finally:
        release.set()


def test_queued_conversation_cannot_be_deleted_until_cancelled(tmp_path):
    respond, entered, release, _ = blocking()
    coordinator = make_queue(tmp_path, respond)
    try:
        coordinator.submit(message="Explique energia e entropia")
        assert entered.wait(2)
        queued = coordinator.submit(message="Explique o teorema de Bayes")
        with pytest.raises(ChatBusyError):
            coordinator.delete_conversation(queued["conversation_id"])
        assert coordinator.cancel(queued["id"])["status"] == "cancelled"
        assert coordinator.delete_conversation(queued["conversation_id"])
    finally:
        release.set()
        coordinator.shutdown()


@pytest.mark.parametrize("failure", [RuntimeError, OperationCancelled])
def test_dispatch_failure_or_cancellation_keeps_owner_and_queue(tmp_path, monkeypatch, failure):
    entered, release = threading.Event(), threading.Event()
    coordinator = make_queue(tmp_path, lambda *_args, **_kwargs: "Resposta de teste")
    original = coordinator._run
    counter, events = [], []
    publish = coordinator.event_hub.publish

    def record(event_type, *args, **kwargs):
        events.append((event_type, bound_principal().id))
        return publish(event_type, *args, **kwargs)

    def run(*args):
        counter.append(1)
        if len(counter) == 1:
            entered.set()
            assert release.wait(3)
            raise failure()
        return original(*args)

    monkeypatch.setattr(coordinator, "_run", run)
    monkeypatch.setattr(coordinator.event_hub, "publish", record)
    try:
        with bind_principal(Principal("alpha", "user")):
            first = coordinator.submit(message="Explique energia e entropia")
            assert entered.wait(2)
            second = coordinator.submit(message="Explique o teorema de Bayes")
            release.set()
            expected = "cancelled" if failure is OperationCancelled else "failed"
            assert wait(coordinator, first)["status"] == expected
            assert wait(coordinator, second)["status"] == "completed"
        assert ("chat." + expected, "alpha") in events
        assert not any(owner != "alpha" for name, owner in events if name.startswith("chat."))
    finally:
        release.set()
        coordinator.shutdown()


def test_priority_dispatch_keeps_one_active_job_and_task_quota(tmp_path):
    respond, entered, release, calls = blocking()
    coordinator = make_queue(tmp_path, respond)
    requests = [
        ("active", "TAREFA: Planeje uma aula sobre energia"),
        ("task", "TAREFA: Planeje uma aula sobre calor"),
        ("b", "Explique energia solar"),
        ("c", "Explique energia eólica"),
        ("d", "Explique energia hidráulica"),
    ]
    queued = []
    try:
        for owner, message in requests:
            with bind_principal(Principal(owner, "user")):
                queued.append(coordinator.submit(message=message))
            if owner == "active":
                assert entered.wait(2)
        assert calls == [requests[0][1]]
        assert [entry["priority"] for entry in queued] == [
            "task",
            "task",
            "interactive",
            "interactive",
            "interactive",
        ]
        release.set()
        for (owner, _), entry in zip(requests, queued, strict=True):
            with bind_principal(Principal(owner, "user")):
                assert wait(coordinator, entry)["status"] == "completed"
        assert calls == [requests[i][1] for i in (0, 2, 3, 1, 4)]
        with bind_principal(Principal("b", "user")):
            assert (
                coordinator.get_job(queued[2]["id"])["timings"]["phases_ms"]["queue_schedule"] >= 0
            )
    finally:
        release.set()
        coordinator.shutdown()


def test_cancel_priority_job_removes_it_without_consuming_quota(tmp_path):
    respond, entered, release, calls = blocking()
    coordinator = make_queue(tmp_path, respond)
    try:
        coordinator.submit(message="TAREFA: Planeje uma aula")
        assert entered.wait(2)
        with bind_principal(Principal("cancelled", "user")):
            queued = coordinator.submit(message="Explique energia solar")
            assert coordinator.cancel(queued["id"])["status"] == "cancelled"
        with bind_principal(Principal("survivor", "user")):
            survivor = coordinator.submit(message="Explique energia eólica")
            release.set()
            assert wait(coordinator, survivor)["status"] == "completed"
        assert calls == ["TAREFA: Planeje uma aula", "Explique energia eólica"]
    finally:
        release.set()
        coordinator.shutdown()
