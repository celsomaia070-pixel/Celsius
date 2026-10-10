"""Cliente desconectado, escopo e prazos de leituras HTTP sem esperar worker no loop."""

import asyncio
from threading import Event
from time import sleep
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from core.module_access_context import bind_module_access, preflight_access
from core.module_tool_access import require_sources
from core.operation_control import check_control
from core.resource_access import Principal, bind_principal, current_principal
from core.settings import Settings
from core.web_api.read_control import controlled_read


class RequestStub:
    def __init__(self):
        self.disconnected = False

    async def is_disconnected(self):
        return self.disconnected


def slow_reader(entered, stopped):
    def read():
        entered.set()
        try:
            while True:
                check_control()
                sleep(0.005)
        finally:
            stopped.set()

    return read


async def test_success_preserves_request_principal_in_worker():
    principal = Principal("reader", "viewer")
    with bind_principal(principal):
        result = await controlled_read(RequestStub(), lambda: current_principal().id)
    assert result == principal.id
    assert current_principal().id != principal.id


async def test_client_already_disconnected_does_not_start_reader():
    request = RequestStub()
    request.disconnected = True
    read = Mock(side_effect=AssertionError("must not read"))
    with pytest.raises(HTTPException) as exc:
        await controlled_read(request, read)
    assert exc.value.status_code == 499
    read.assert_not_called()


async def test_disconnect_stops_cooperative_worker_and_does_not_block_loop():
    request = RequestStub()
    entered, stopped = Event(), Event()
    task = asyncio.create_task(controlled_read(request, slow_reader(entered, stopped)))
    assert await asyncio.to_thread(entered.wait, 1)
    request.disconnected = True
    with pytest.raises(HTTPException) as exc:
        await asyncio.wait_for(task, 1)
    assert exc.value.status_code == 499
    assert await asyncio.to_thread(stopped.wait, 1)


async def test_cancelling_await_stops_worker():
    entered, stopped = Event(), Event()
    task = asyncio.create_task(controlled_read(RequestStub(), slow_reader(entered, stopped)))
    assert await asyncio.to_thread(entered.wait, 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await asyncio.to_thread(stopped.wait, 1)


async def test_expired_deadline_does_not_start_read_and_is_human_error():
    read = Mock(side_effect=AssertionError("must not read"))
    with pytest.raises(HTTPException) as exc:
        await controlled_read(RequestStub(), read, timeout_seconds=0)
    assert exc.value.status_code == 408 and "limite de tempo" in exc.value.detail
    read.assert_not_called()


async def test_timeout_during_read_stops_worker():
    entered, stopped = Event(), Event()
    with pytest.raises(HTTPException) as exc:
        await controlled_read(RequestStub(), slow_reader(entered, stopped), timeout_seconds=0.03)
    assert exc.value.status_code == 408
    assert entered.is_set() and stopped.is_set()


async def test_account_denial_preserved_in_threadpool():
    principal = Principal("reader", "viewer", permissions=(("customers", ()),))
    with bind_principal(principal), pytest.raises(HTTPException) as exc:
        await controlled_read(RequestStub(), lambda: require_sources("customers"))
    assert exc.value.status_code == 403


async def test_turn_module_grant_preserved_in_threadpool(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path)
    settings.agent.explicit_module_access = True
    decision = preflight_access("Acesse estoque e consulte tudo", settings=settings, scope="test")
    with bind_module_access(decision), pytest.raises(HTTPException) as exc:
        await controlled_read(RequestStub(), lambda: require_sources("customers"))
    assert exc.value.status_code == 403


async def test_error_does_not_expose_payload_or_credentials(caplog):
    def read():
        raise ValueError("private-document-password")

    with pytest.raises(HTTPException) as exc:
        await controlled_read(RequestStub(), read)
    assert exc.value.status_code == 500
    assert "private-document" not in exc.value.detail and "private-document" not in caplog.text


async def test_disconnect_after_read_discards_result():
    request = RequestStub()

    def read():
        request.disconnected = True
        return "private-result"

    with pytest.raises(HTTPException) as exc:
        await controlled_read(request, read)
    assert exc.value.status_code == 499


async def test_deadline_also_bounds_threadpool_queue_wait(monkeypatch):
    queued, abandoned = Event(), Event()
    read = Mock(side_effect=AssertionError("must not read"))

    async def pool(*_args):
        queued.set()
        try:
            await asyncio.Event().wait()
        finally:
            abandoned.set()

    monkeypatch.setattr("core.web_api.read_control.run_in_threadpool", pool)
    with pytest.raises(HTTPException) as exc:
        await asyncio.wait_for(controlled_read(RequestStub(), read, timeout_seconds=0.03), 1)
    await asyncio.sleep(0)
    assert exc.value.status_code == 408 and queued.is_set() and abandoned.is_set()
    read.assert_not_called()


async def test_disconnect_releases_threadpool_queue_wait(monkeypatch):
    request = RequestStub()
    queued, abandoned = Event(), Event()
    read = Mock(side_effect=AssertionError("must not read"))

    async def pool(*_args):
        queued.set()
        try:
            await asyncio.Event().wait()
        finally:
            abandoned.set()

    monkeypatch.setattr("core.web_api.read_control.run_in_threadpool", pool)
    task = asyncio.create_task(controlled_read(request, read))
    assert await asyncio.to_thread(queued.wait, 1)
    request.disconnected = True
    with pytest.raises(HTTPException) as exc:
        await asyncio.wait_for(task, 1)
    await asyncio.sleep(0)
    assert exc.value.status_code == 499 and abandoned.is_set()
    read.assert_not_called()
