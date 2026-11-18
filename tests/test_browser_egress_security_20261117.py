"""Browser egress regression checks: real source, no live browser or network."""

from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest


@pytest.fixture
def browser_class():
    # tests/conftest.py mocks ai.browser to avoid loading a heavy browser.
    # Load the real Python source under an independent module name instead.
    path = Path(__file__).resolve().parents[1] / "ai" / "browser.py"
    spec = importlib.util.spec_from_file_location("_security_browser_under_test", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.BrowserAgent


@pytest.mark.asyncio
async def test_browser_config_blocks_service_workers_and_websockets(monkeypatch, browser_class):
    context = SimpleNamespace(
        route=AsyncMock(),
        route_web_socket=AsyncMock(),
        new_page=AsyncMock(return_value=object()),
    )
    browser = SimpleNamespace(new_context=AsyncMock(return_value=context))
    engine = SimpleNamespace(chromium=SimpleNamespace(launch=AsyncMock(return_value=browser)))
    driver = SimpleNamespace(start=AsyncMock(return_value=engine))

    package = types.ModuleType("playwright")
    package.__path__ = []
    api = types.ModuleType("playwright.async_api")
    api.Error = RuntimeError
    api.async_playwright = lambda: driver
    monkeypatch.setitem(sys.modules, "playwright", package)
    monkeypatch.setitem(sys.modules, "playwright.async_api", api)

    agent = browser_class()
    await agent.start()
    assert browser.new_context.await_args.kwargs["service_workers"] == "block"
    context.route.assert_awaited_once()
    context.route_web_socket.assert_awaited_once()
    assert context.route_web_socket.await_args.args[0] == "**/*"


@pytest.mark.asyncio
async def test_browser_websocket_blocker_closes_socket(browser_class):
    route = SimpleNamespace(close=AsyncMock())
    await browser_class._block_outbound_websocket(route)
    route.close.assert_awaited_once_with(code=1008, reason="External WebSockets disabled")


@pytest.mark.asyncio
async def test_browser_rejects_private_network_resources(browser_class):
    route = SimpleNamespace(
        request=SimpleNamespace(url="http://127.0.0.1/private"),
        abort=AsyncMock(),
        continue_=AsyncMock(),
    )
    await browser_class._guard_outbound_request(route)
    route.abort.assert_awaited_once_with("blockedbyclient")
    route.continue_.assert_not_awaited()
