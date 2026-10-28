"""Explicit one-time inventory consent across chat turns, synthetic only."""

import time
from types import SimpleNamespace

import pytest

import ai.engine as engine
import ai.tools as tools
from ai.tool_result import ToolResult
from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.module_access import MODULE_ACCESS_NAMES, decide_module_access, parse_module_access
from core.module_access_context import (
    bind_agent_mode,
    bind_module_access,
    preflight_access,
)
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.tool_approval import get_tool_approval_store
from core.web_api.events import EventHub


@pytest.fixture
def setup(tmp_path, monkeypatch):
    import core.settings as config

    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "stock.json",
    )
    settings.agent.explicit_module_access = True
    settings.modules.enabled = list(MODULE_ACCESS_NAMES.keys() - {"memory"})
    monkeypatch.setattr(config, "get_settings", lambda: settings)
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    monkeypatch.setattr(tools, "get_settings", lambda: settings)
    return SimpleNamespace(
        settings=settings,
        alice=Principal(id="alice", role="admin", permissions=(("inventory", ("read", "write")),)),
        bob=Principal(id="bob", role="admin", permissions=(("inventory", ("read", "write")),)),
        manager=ConversationManager(tmp_path / "conversations"),
    )


def pending_for(setup, *, user=None, conversation=None, quantity=8, name="saida_estoque"):
    user = user or setup.alice
    with bind_principal(user):
        conv = conversation or setup.manager.create()["id"]
        scope = f"{user.id}:{conv}"
        decision = decide_module_access(
            parse_module_access("acesse ESTOQUE e de baixa em 8 unidades"),
            permitted_modules=MODULE_ACCESS_NAMES,
            scope=scope,
        )
        with bind_module_access(decision), bind_agent_mode("estoque"):
            approval = get_tool_approval_store(setup.settings).request(
                name,
                {"item_id": "fake-warehouse-id", "quantidade": quantity},
                scope=scope,
            )
    return conv, approval


def test_plain_authorize_binds_one_scoped_operation_not_old_history(setup):
    conv, pending = pending_for(setup)
    with bind_principal(setup.alice):
        decision = preflight_access("Autorizar.", settings=setup.settings, scope=conv)
        assert not decision.denial
        assert decision.request.command == f"AUTORIZAR {pending.code}"
        assert decision.grant.modules == {"inventory"}
        assert decision.grant.attached_paths == frozenset()
        assert decision.grant.scope == conv


@pytest.mark.parametrize(
    ("spoken", "prefix"),
    [
        ("Autorizo.", "AUTORIZAR"),
        ("Confirmo.", "AUTORIZAR"),
        ("Poderia autorizar?", "NO"),
        ("Cancelo.", "CANCELAR"),
        ("Recuso.", "CANCELAR"),
    ],
)
def test_natural_short_control_never_uses_llm_to_guess(setup, spoken, prefix):
    conv, pending = pending_for(setup)
    with bind_principal(setup.alice):
        result = preflight_access(spoken, settings=setup.settings, scope=conv)
    if prefix == "NO":
        assert result.request.command == spoken
    else:
        assert result.request.command == f"{prefix} {pending.code}"


def test_wrong_account_or_conversation_cannot_consume_pending(setup):
    conv, _ = pending_for(setup)
    with bind_principal(setup.bob):
        decision = preflight_access("Autorizar", settings=setup.settings, scope=conv)
        assert decision.denial
    with bind_principal(setup.alice):
        second = setup.manager.create()["id"]
        decision = preflight_access("Autorizar", settings=setup.settings, scope=second)
        assert decision.denial


def test_two_simultaneous_approvals_require_exact_code(setup):
    conv, first = pending_for(setup)
    _, second = pending_for(setup, conversation=conv, quantity=5)
    with bind_principal(setup.alice):
        ambiguous = preflight_access("Autorizar", settings=setup.settings, scope=conv)
        assert "varias movimentacoes" in ambiguous.denial
        explicit = preflight_access(f"AUTORIZAR {second.code}", settings=setup.settings, scope=conv)
        assert explicit.request.command == f"AUTORIZAR {second.code}"
        assert explicit.grant.modules == {"inventory"}
        assert first.code != second.code


def test_expired_confirmation_not_reused(setup):
    conv, pending = pending_for(setup)
    with bind_principal(setup.alice):
        assert get_tool_approval_store(setup.settings).cancel(pending.code, scope=f"alice:{conv}")
        denied = preflight_access("Autorizar", settings=setup.settings, scope=conv)
        assert denied.denial


def test_revoked_permission_stops_control_at_preflight(setup, monkeypatch):
    conv, _ = pending_for(setup)
    setup.settings.features.inventory = False
    with bind_principal(setup.alice):
        denied = preflight_access("Autorizar", settings=setup.settings, scope=conv)
    assert denied.denial
    assert denied.grant.modules == frozenset()


def test_short_confirmation_executes_exactly_once_through_chat_coordinator(setup, monkeypatch):
    effects = []

    def fake_tool(tool, args, **kwargs):
        effects.append((tool, dict(args)))
        return ToolResult.success(tool, "Movimentacao ficticia realizada.")

    monkeypatch.setattr(tools, "executar_ferramenta", fake_tool)
    coordinator = ChatCoordinator(
        settings=setup.settings,
        event_hub=EventHub(),
        conversation_manager=setup.manager,
        ensure_model_ready=lambda _status: pytest.fail("Approval loaded an LLM"),
    )
    try:
        conv, pending = pending_for(setup)
        with bind_principal(setup.alice):
            message = coordinator.submit(
                message="Autorizar.",
                conversation_id=conv,
                agent_mode="estoque",
            )
        end = time.monotonic() + 3
        while time.monotonic() < end:
            with bind_principal(setup.alice):
                result = coordinator.get_job(message["id"])
            if result["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(0.01)
        assert result["status"] == "completed", result
        assert "ficticia realizada" in result["response"]
        assert effects == [("saida_estoque", {"item_id": "fake-warehouse-id", "quantidade": 8})]
        with bind_principal(setup.alice):
            duplicated = coordinator.submit(
                message="Autorizar.",
                conversation_id=conv,
                agent_mode="estoque",
            )
        end = time.monotonic() + 3
        while time.monotonic() < end:
            with bind_principal(setup.alice):
                result2 = coordinator.get_job(duplicated["id"])
            if result2["status"] in ("completed", "failed", "cancelled"):
                break
            time.sleep(0.01)
        assert "Nao ha uma movimentacao" in result2["response"]
        assert len(effects) == 1
    finally:
        coordinator.shutdown()


@pytest.mark.parametrize(
    ("spoken", "tool", "expected"),
    [
        ("Autorizo a saída do estoque.", "saida_estoque", "AUTORIZAR"),
        ("Confirmo a baixa do estoque.", "saida_estoque", "AUTORIZAR"),
        ("Recuso a saída do estoque.", "saida_estoque", "CANCELAR"),
        ("Autorizo a entrada do estoque.", "entrada_estoque", "AUTORIZAR"),
    ],
)
def test_voice_control_matches_only_the_named_inventory_movement(setup, spoken, tool, expected):
    conv, pending = pending_for(setup, name=tool)
    with bind_principal(setup.alice):
        found = preflight_access(spoken, settings=setup.settings, scope=conv)
    assert not found.denial
    assert found.request.command == f"{expected} {pending.code}"


def test_voice_direction_cannot_approve_a_different_movement(setup):
    conv, _ = pending_for(setup, name="entrada_estoque")
    with bind_principal(setup.alice):
        result = preflight_access(
            "Autorizo a saída do estoque", settings=setup.settings, scope=conv
        )
    assert result.denial


def test_work_task_code_stays_on_original_authorization_route(setup):
    conv, _ = pending_for(setup)
    with bind_principal(setup.alice):
        result = preflight_access("AUTORIZAR TASKAB12", settings=setup.settings, scope=conv)
    assert result.request.command == "AUTORIZAR TASKAB12"
    assert not result.denial
    assert result.grant.modules == frozenset()


def test_bare_cancelar_keeps_existing_whatsapp_control_routing(setup):
    conv, _ = pending_for(setup)
    with bind_principal(setup.alice):
        result = preflight_access("CANCELAR", settings=setup.settings, scope=conv)
    assert result.request.command == "CANCELAR"
    assert not result.denial
    assert result.grant.modules == frozenset()
