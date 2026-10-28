"""The default singleton path must connect local services to the web event hub."""

from types import SimpleNamespace

import pytest

import core.web_api.app as web
from core.settings import Settings
from core.web_api.events import EventHub


@pytest.mark.parametrize("name", ["document", "relationship", "operations"])
@pytest.mark.parametrize("injected", [False, True])
@pytest.mark.parametrize("already_bound", [False, True])
def test_service_hub_is_bound_after_default_resolution(
    tmp_path, monkeypatch, name, injected, already_bound
):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.decision.enabled = False
    hub, configured_hub = EventHub(), EventHub() if already_bound else None
    services = {
        "document": SimpleNamespace(event_hub=None),
        "relationship": SimpleNamespace(event_hub=None),
        "operations": SimpleNamespace(event_hub=None),
    }
    services[name].event_hub = configured_hub
    monkeypatch.setattr(web, "get_settings", lambda: cfg)
    for key, getter in (
        ("document", "get_document_library_service"),
        ("relationship", "get_relationship_service"),
        ("operations", "get_operations_service"),
    ):
        monkeypatch.setattr(web, getter, lambda key=key: services[key])
    coordinator = SimpleNamespace(memory_service=object())
    workflow = SimpleNamespace(
        event_hub=hub,
        operations_service=services["operations"],
        relationship_service=services["relationship"],
    )
    kwargs = {name + "_service": services[name]} if injected else {}
    app = web.create_app(
        settings=cfg,
        event_hub=hub,
        chat_coordinator=coordinator,
        memory_service=object(),
        agenda_service=object(),
        workflow_service=workflow,
        **kwargs,
    )

    service = getattr(app.state, name + "_service")
    assert service is services[name]
    assert service.event_hub is (configured_hub if already_bound else hub)
