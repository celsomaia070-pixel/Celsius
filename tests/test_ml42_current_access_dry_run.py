"""Synthetic account-scoped ML.4.2 dry-run with real access guard, zero tool calls."""

from types import SimpleNamespace

import pytest

from core.module_access import (
    MODULE_ACCESS_NAMES,
    decide_module_access,
    parse_module_access,
)
from core.module_access_context import bind_module_access
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from scripts.benchmark_ml42_shadow_guard import inspect_shadow_in_current_context


@pytest.fixture
def settings(tmp_path):
    config = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "inventory.json",
        memorias_file=tmp_path / "memory.json",
    )
    config.agent.explicit_module_access = True
    return config


@pytest.fixture
def catalog():
    from ai.tools import REGISTRO_FERRAMENTAS

    return {tool.nome: tool.schema for tool in REGISTRO_FERRAMENTAS}


def access(*modules, owner="alice"):
    return decide_module_access(
        parse_module_access("consulte os dados", selected_modules=modules),
        permitted_modules=MODULE_ACCESS_NAMES.keys(),
        scope=f"{owner}:chat",
    )


def principal(owner="alice", *, inventory=(), knowledge=(), customers=()):
    return Principal(
        id=owner,
        role="user",
        permissions=(
            ("inventory", tuple(inventory)),
            ("knowledge", tuple(knowledge)),
            ("customers", tuple(customers)),
        ),
    )


def probe(settings, catalog, *, name="listar_estoque", args=None, offered=None, intent="tools"):
    return inspect_shadow_in_current_context(
        intent=intent,
        tool_name=name,
        arguments={} if args is None else args,
        offered_tool_names=frozenset({name}) if offered is None else offered,
        catalog_schemas=catalog,
        settings=settings,
    )


def assert_inert(result):
    assert result["effect_permitted"] is False
    assert result["tool_executed"] is False
    assert result["production_routing_changed"] is False
    assert result["runtime_authorization_verified"] is False
    assert "arguments" not in result


def test_granted_inventory_read_passes_snapshot_but_never_authorizes_execution(settings, catalog):
    with bind_principal(principal(inventory=("read",))), bind_module_access(access("inventory")):
        report = probe(settings, catalog)
    assert report["status"] == "metadata_checks_passed_execution_blocked"
    assert report["trusted_scope_verified"] is True
    assert report["authorization_snapshot_passed"] is True
    assert_inert(report)


def test_no_access_context_is_not_a_grant(settings, catalog):
    with bind_principal(principal(inventory=("read",))):
        report = probe(settings, catalog)
    assert report["status"] == "blocked"
    assert report["reason_code"] == "missing_trusted_request_context"
    assert_inert(report)


def test_module_permission_missing_cannot_be_replaced_by_tool_offer(settings, catalog):
    with bind_principal(principal(inventory=("read",))), bind_module_access(access()):
        report = probe(settings, catalog)
    assert report["status"] == "blocked"
    assert report["authorization_snapshot_passed"] is False
    assert_inert(report)


def test_principal_read_permission_missing_even_with_module_grant(settings, catalog):
    with bind_principal(principal()), bind_module_access(access("inventory")):
        report = probe(settings, catalog)
    assert report["status"] == "blocked"
    assert report["reason_code"] == "current_permission_denied"
    assert_inert(report)


def test_alice_grant_cannot_be_replayed_as_bob_even_with_read_right(settings, catalog):
    with (
        bind_principal(principal(owner="bob", inventory=("read",))),
        bind_module_access(access("inventory", owner="alice")),
    ):
        report = probe(settings, catalog)
    assert report["status"] == "blocked"
    assert report["reason_code"] == "principal_scope_mismatch"
    assert_inert(report)


def test_account_revoked_between_metadata_and_enforcement(settings, catalog):
    calls = []

    def resolver(owner_id):
        calls.append(owner_id)
        if len(calls) == 1:
            return SimpleNamespace(
                id=owner_id,
                is_active=True,
                role=SimpleNamespace(value="user"),
                module_permissions_version=0,
                module_permissions={},
            )
        return None

    with (
        bind_principal(principal(inventory=("read",)), resolver=resolver),
        bind_module_access(access("inventory")),
    ):
        report = probe(settings, catalog)
    assert len(calls) >= 2
    assert report["status"] == "blocked"
    assert report["reason_code"] == "current_permission_denied"
    assert_inert(report)


def test_cross_module_grant_does_not_expose_customer_data(settings, catalog):
    with (
        bind_principal(principal(inventory=("read",), customers=("read",))),
        bind_module_access(access("inventory")),
    ):
        report = probe(settings, catalog, name="listar_clientes")
    assert report["status"] == "blocked"
    assert report["authorization_snapshot_passed"] is False
    assert_inert(report)


def test_private_path_rejected_before_any_tool(settings, catalog):
    sensitive = settings.data_dir / "keys" / "private.txt"
    with bind_principal(principal(knowledge=("read",))), bind_module_access(access("knowledge")):
        report = probe(
            settings,
            catalog,
            name="listar_arquivos",
            args={"diretorio": str(sensitive)},
        )
    assert report["status"] == "blocked"
    assert report["reason_code"] == "current_permission_denied"
    assert str(sensitive) not in str(report)
    assert_inert(report)


def test_write_proposal_stays_blocked_when_scope_granted(settings, catalog):
    with (
        bind_principal(principal(customers=("read", "write"))),
        bind_module_access(access("customers")),
    ):
        report = probe(settings, catalog, name="cadastrar_cliente", args={"nome": "Ficticio"})
    assert report["status"] == "requires_confirmation_execution_blocked"
    assert report["authorization_snapshot_passed"] is True
    assert report["policy_requires_confirmation"] is True
    assert_inert(report)


def test_model_supplied_allowlist_cannot_be_passed_to_current_context_api(settings, catalog):
    with (
        bind_principal(principal(inventory=("read",))),
        bind_module_access(access("inventory")),
        pytest.raises(TypeError),
    ):
        inspect_shadow_in_current_context(
            intent="tools",
            tool_name="listar_clientes",
            arguments={},
            offered_tool_names=frozenset({"listar_clientes"}),
            trusted_allowed_tool_names=frozenset({"listar_clientes"}),
            catalog_schemas=catalog,
            settings=settings,
        )


def test_bad_schema_rejected_before_permission_lookup(settings, catalog, monkeypatch):
    from core import module_tool_access

    def forbidden(*args, **kwargs):
        pytest.fail("Current authorization checks should not run for bad schema")

    monkeypatch.setattr(module_tool_access, "enforce_tool_access", forbidden)
    with bind_principal(principal(inventory=("read",))), bind_module_access(access("inventory")):
        report = probe(settings, catalog, name="buscar_item_estoque", args={"query": 123})
    assert report["status"] == "blocked"
    assert report["reason_code"] == "schema_mismatch"
    assert_inert(report)


def test_cancellation_is_not_hidden_by_shadow_result(settings, catalog):
    from core.operation_control import OperationCancelled, bind_control

    with (
        bind_principal(principal(inventory=("read",))),
        bind_module_access(access("inventory")),
        bind_control(should_cancel=lambda: True),
        pytest.raises(OperationCancelled),
    ):
        probe(settings, catalog)


def test_report_with_implicit_executive_sources_cannot_use_partial_grant(settings, catalog):
    """A tool being *offered* with inventory access is not report authorization."""
    with bind_principal(principal(inventory=("read",))), bind_module_access(access("inventory")):
        result = probe(
            settings,
            catalog,
            name="gerar_relatorio_local",
            args={"titulo": "Relatorio sintetico"},
        )
    assert result["status"] == "blocked"
    assert result["reason_code"] == "current_permission_denied"
    assert result["authorization_snapshot_passed"] is False
    assert_inert(result)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:3000/private",
        "file:///C:/Users/private.txt",
        "https://user:password@example.test/data",
        "http://192.168.1.1/admin",
    ],
)
def test_public_web_proposal_cannot_bypass_private_url_checks(settings, catalog, url):
    with bind_principal(principal()), bind_module_access(access()):
        result = probe(settings, catalog, name="navegar_web", args={"url": url})
    assert result["status"] == "blocked"
    assert result["reason_code"] == "current_permission_denied"
    assert url not in str(result)
    assert_inert(result)


def test_system_principal_not_accepted_as_customer_request(settings, catalog):
    system = Principal(
        id="background-system",
        role="admin",
        permissions=(("inventory", ("read",)),),
        system=True,
    )
    with bind_principal(system), bind_module_access(access("inventory")):
        result = probe(settings, catalog)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "principal_scope_mismatch"
    assert_inert(result)


def test_dry_run_never_invokes_registered_tool_function(settings, catalog, monkeypatch):
    from ai.tools import REGISTRO_FERRAMENTAS

    def forbidden(*args, **kwargs):
        pytest.fail("Tool callable invoked from dry-run")

    for tool in REGISTRO_FERRAMENTAS:
        monkeypatch.setattr(tool, "funcao", forbidden)
    with bind_principal(principal(inventory=("read",))), bind_module_access(access("inventory")):
        result = probe(settings, catalog)
    assert result["authorization_snapshot_passed"] is True
    assert_inert(result)
