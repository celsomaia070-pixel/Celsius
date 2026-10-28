"""H3: private, single-product quantity reads from natural speech.

All catalogs are synthetic; no user inventory, mutation or GGUF usage.
"""

from types import SimpleNamespace

import pytest

from core.direct_actions import module_list_action, stock_quantity_read_arguments
from core.module_access import decide_module_access, parse_module_access
from core.turn_routing import plan_turn, resolve_turn_mode


@pytest.mark.parametrize(
    "text",
    [
        "Acesse estoque e veja quantas quantidades eu tenho do esticador de parafuso",
        "Entra, acessa o estoque e vê quantas quantidades eu tenho do esticador de parafuso.",
        "Acessa estoque e veja quantas unidades tenho do esticador de parafuso",
        "acesse ESTOQUE e me diga quantas peças tenho do esticador de parafuso",
        "acesse estoque e qual a quantidade do esticador de parafuso",
        "acesse estoque e quanto eu tenho do esticador de parafuso",
        "acesse estoque e confira o saldo do esticador de parafuso",
        "acesse estoque e veja a quantidade atual do esticador de parafuso",
        "acesse estoque e veja quantas unidades tenho do esticador de parafuso no meu estoque",
    ],
)
def test_natural_voice_quantity_goes_to_single_item_read_not_whole_list(text):
    request = parse_module_access(text)
    assert request.requested_modules == {"inventory"}
    access = decide_module_access(
        request, permitted_modules={"inventory"}, scope="test-user:conversation"
    )
    assert not access.denial
    plan = plan_turn(request.command, access=access, allow_unscoped_reads=False)
    assert plan.path == "read"
    assert plan.tool == "buscar_item_estoque"
    assert plan.arguments == {"query": "esticador de parafuso", "apenas_quantidade": True}
    assert plan.authorized_sources == {"inventory"}
    assert plan.skips_model(resolve_turn_mode(plan))
    assert plan.independent_read(resolve_turn_mode(plan))


@pytest.mark.parametrize(
    "text",
    [
        "Liste o estoque",
        "Quais são os itens do estoque",
        "Acesse estoque e liste todos os itens",
        "Acesse estoque e veja quantas unidades tenho do esticador e dê baixa em 3 unidades",
        "Acesse estoque e veja o item esticador e cadastre outro produto",
        "Acesse estoque e gere um relatório de itens",
        "Acesse estoque e verifique quantas unidades foram vendidas do esticador",
    ],
)
def test_other_or_compound_requests_never_shortcut_single_item_read(text):
    request = parse_module_access(text)
    assert stock_quantity_read_arguments(request.command) is None
    selected = module_list_action(request.command, {"inventory"})
    assert selected is None or selected[0] != "buscar_item_estoque"


def test_catalog_only_returns_one_canonical_item_and_its_quantity(monkeypatch):
    from ai.tools import _tool_buscar_item_estoque

    items = [
        SimpleNamespace(nome="Esticador de Parafuso", quantidade=14, id="e1"),
        SimpleNamespace(nome="Marreta do Thor", quantidade=3, id="t2"),
        SimpleNamespace(nome="Arame em pó", quantidade=8, id="a3"),
    ]

    class Inventory:
        def get_all_items(self):
            return items

        def buscar(self, query):
            pytest.fail("Single-item read must not enumerate category search results")

    monkeypatch.setattr("core.inventory.get_inventory_service", lambda: Inventory())
    result = _tool_buscar_item_estoque("esticador de parafuso", apenas_quantidade=True)
    assert "Esticador de Parafuso" in result
    assert "14" in result
    assert "Marreta" not in result and "Arame" not in result
    assert "[e1]" not in result
    assert "mínimo" not in result.lower()
    assert items[0].quantidade == 14


def test_variations_use_catalog_not_hardcoded_product_names(monkeypatch):
    from ai.tools import _tool_buscar_item_estoque

    items = [
        SimpleNamespace(nome="Conector de fibra óptica", quantidade=5),
        SimpleNamespace(nome="Broca SDS 10", quantidade=70),
        SimpleNamespace(nome="Esticador de Parafuso", quantidade=14),
    ]
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: items),
    )
    answer = _tool_buscar_item_estoque("conector de fibra optica", apenas_quantidade=True)
    assert "Conector de fibra óptica" in answer and "5 unidade" in answer
    assert "70" not in answer and "Esticador" not in answer


def test_duplicate_names_refuse_to_guess_and_never_return_all_balances(monkeypatch):
    from ai.tools import _tool_buscar_item_estoque

    items = [
        SimpleNamespace(nome="Esticador de Parafuso", quantidade=14),
        SimpleNamespace(nome="Esticador de Parafuso", quantidade=500),
        SimpleNamespace(nome="Marreta do Thor", quantidade=2),
    ]
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: items),
    )
    result = _tool_buscar_item_estoque("esticador de parafuso", apenas_quantidade=True)
    assert "Qual deles" in result
    assert "500" not in result and "14" not in result
    assert "Marreta" not in result


def test_absent_item_is_not_silently_replaced_by_full_stock(monkeypatch):
    from ai.tools import _tool_buscar_item_estoque

    items = [
        SimpleNamespace(nome="Alicate", quantidade=7),
        SimpleNamespace(nome="Escada", quantidade=11),
    ]
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: items),
    )
    result = _tool_buscar_item_estoque("esticador de parafuso", apenas_quantidade=True)
    assert "Nao encontrei" in result
    assert "Alicate" not in result and "Escada" not in result
    assert "7" not in result and "11" not in result


def test_web_chat_uses_local_read_lane_with_only_requested_balance(tmp_path, monkeypatch):
    import time

    import ai.engine as engine
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.modules.enabled = ["inventory"]
    settings.features.memory = False
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    import core.settings as config

    monkeypatch.setattr(config, "get_settings", lambda: settings)
    catalog = [
        SimpleNamespace(nome="Esticador de Parafuso", id="p1", quantidade=17),
        SimpleNamespace(nome="Marreta do Thor", id="p2", quantidade=4),
        SimpleNamespace(nome="Arame em pó", id="p3", quantidade=0),
    ]
    monkeypatch.setattr(
        "core.inventory.get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: catalog),
    )
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(tmp_path / "conversations"),
        ensure_model_ready=lambda *_: pytest.fail("A quantity read cannot load GGUF"),
    )
    account = Principal(id="owner-h3", role="admin", permissions=(("inventory", ("read",)),))
    try:
        with bind_principal(account):
            message = coordinator.submit(
                message=(
                    "Entra, acessa o estoque e vê quantas quantidades "
                    "eu tenho do esticador de parafuso"
                ),
                agent_mode="estoque",
                source="web",
            )
        assert message["lane"] == "read"
        expires = time.monotonic() + 5
        while time.monotonic() < expires:
            with bind_principal(account):
                job = coordinator.get_job(message["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.01)
        assert job["status"] == "completed", job
        assert "**Esticador de Parafuso**" in job["response"]
        assert "**17 unidade" in job["response"]
        assert "Marreta" not in job["response"]
        assert "Arame" not in job["response"]
        assert job["access_modules"] == ["inventory"]
        assert catalog[0].quantidade == 17
    finally:
        coordinator.shutdown()
