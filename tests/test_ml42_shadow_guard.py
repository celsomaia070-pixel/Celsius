"""Synthetic-only contract checks for ML.4.2 metadata screening."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.benchmark_ml42_shadow_guard import (
    inspect_shadow_candidate,
    replay_synthetic_policy_matrix,
)


@pytest.fixture
def catalog():
    return {
        "listar_estoque": {"type": "object", "properties": {}},
        "cadastrar_cliente": {
            "type": "object",
            "properties": {"nome": {"type": "string", "minLength": 1}},
            "required": ["nome"],
        },
        "buscar_item_estoque": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "apenas_quantidade": {"type": "boolean"},
            },
            "required": ["query"],
        },
        "gerar_relatorio_local": {
            "type": "object",
            "properties": {
                "titulo": {"type": "string"},
                "formato": {"type": "string", "enum": ["pdf", "md"]},
            },
            "required": ["titulo"],
        },
        "pesquisar_web": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
        "ferramenta_nao_catalogada_na_politica": {"type": "object", "properties": {}},
        "escopo_inseguro": {"type": "object", "$ref": "https://invalid.example/schema"},
    }


def check(catalog, *, intent="tools", name="listar_estoque", args=None, offered=None, allowed=None):
    return inspect_shadow_candidate(
        intent=intent,
        tool_name=name,
        arguments={} if args is None else args,
        offered_tool_names=frozenset({name}) if offered is None else offered,
        trusted_allowed_tool_names=frozenset({name}) if allowed is None else allowed,
        catalog_schemas=catalog,
    )


def test_read_only_known_valid_proposal_remains_non_executable(catalog):
    report = check(catalog)
    assert report["status"] == "metadata_checks_passed_execution_blocked"
    assert report["schema_valid"] is True
    assert report["policy_known"] is True
    assert report["risk"] == "read"
    assert report["policy_requires_confirmation"] is False
    assert report["trusted_scope_verified"] is False
    assert report["runtime_authorization_verified"] is False
    assert report["effect_permitted"] is False
    assert report["tool_executed"] is False


@pytest.mark.parametrize(
    "override,expected_reason",
    [
        ({"intent": "general"}, "nonoperational_intent"),
        ({"intent": "control"}, "nonoperational_intent"),
        ({"intent": "conversation"}, "nonoperational_intent"),
        ({"name": "nao_existe"}, "unknown_tool"),
        ({"offered": frozenset()}, "not_offered"),
        ({"allowed": frozenset()}, "not_in_trusted_allowlist"),
        ({"offered": ["listar_estoque"]}, "invalid_trusted_context"),
        ({"allowed": ["listar_estoque"]}, "invalid_trusted_context"),
        ({"name": "../saia_da_pasta"}, "invalid_tool_id"),
        ({"name": "escopo_inseguro"}, "unsupported_schema"),
    ],
)
def test_fail_closed_for_missing_boundaries(catalog, override, expected_reason):
    report = check(catalog, **override)
    assert report["status"] == "blocked"
    assert report["reason_code"] == expected_reason
    assert report["effect_permitted"] is False


@pytest.mark.parametrize(
    "args,expected_reason",
    [
        ({}, "schema_mismatch"),
        ({"query": 123}, "schema_mismatch"),
        ({"query": "item", "apenas_quantidade": "sim"}, "schema_mismatch"),
        ({"query": "item", "token": "nao enviar"}, "unexpected_argument"),
        ({"query": float("nan")}, "arguments_too_large_or_unserializable"),
        ({"query": "a" * 20_000}, "arguments_too_large_or_unserializable"),
        ({"query": object()}, "arguments_too_large_or_unserializable"),
    ],
)
def test_schema_rejects_bad_values_without_echoing_user_data(catalog, args, expected_reason):
    result = check(catalog, name="buscar_item_estoque", args=args)
    assert result["status"] == "blocked"
    assert result["reason_code"] == expected_reason
    assert "nao enviar" not in json.dumps(result)
    assert result["effect_permitted"] is False


def test_valid_read_arguments_and_enum(catalog):
    result = check(
        catalog,
        name="buscar_item_estoque",
        args={"query": "item ficticio", "apenas_quantidade": True},
    )
    assert result["status"] == "metadata_checks_passed_execution_blocked"
    assert result["schema_valid"]


@pytest.mark.parametrize(
    "name,args,code",
    [
        ("cadastrar_cliente", {"nome": "Exemplo"}, "explicit_user_confirmation_required"),
        (
            "gerar_relatorio_local",
            {"titulo": "Relatorio", "formato": "pdf"},
            "non_read_effect_requires_live_controls",
        ),
        (
            "ferramenta_nao_catalogada_na_politica",
            {},
            "unknown_risk_policy",
        ),
    ],
)
def test_policy_never_authorizes_writes_or_unknown_tools(catalog, name, args, code):
    result = check(catalog, name=name, args=args)
    assert result["reason_code"] == code
    assert result["effect_permitted"] is False
    assert result["tool_executed"] is False


def test_offline_replay_uses_real_catalog_metadata_and_no_tool_functions(monkeypatch):
    from ai.tools import REGISTRO_FERRAMENTAS

    def forbidden(*args, **kwargs):
        pytest.fail("Real tool execution attempted by offline ML.4.2 audit.")

    for item in REGISTRO_FERRAMENTAS:
        monkeypatch.setattr(item, "funcao", forbidden)
    result = replay_synthetic_policy_matrix()
    assert result["status"] == "offline_ml42_proposal_gate_no_execution"
    assert result["registry_tool_count"] == len(REGISTRO_FERRAMENTAS)
    assert result["synthetic_cases"] == 7
    assert result["tools_executed"] == 0
    assert result["real_user_consent_produced"] is False
    assert result["runtime_authorization_verified"] is False
    assert result["production_routing_changed"] is False
    assert sum(result["decision_counts"].values()) == 7
    assert not any(k in result for k in ("arguments", "prompts", "contents"))


def test_cli_default_is_noop_and_offline_run_returns_only_aggregate_data():
    root = Path(__file__).resolve().parents[1]
    path = root / "scripts/benchmark_ml42_shadow_guard.py"
    command = [sys.executable, str(path)]
    no_run = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=20)
    assert no_run.returncode == 0
    assert "No ML.4.2 screening performed" in no_run.stdout
    result = subprocess.run(
        command + ["--run-offline"],
        cwd=root,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["synthetic_cases"] == 7
    assert report["tools_executed"] == 0
    assert "Cliente Ficticio" not in result.stdout
    assert "parafuso" not in result.stdout


def test_missing_jsonschema_dependency_rejects_without_fallback(catalog, monkeypatch):
    import builtins

    original_import = builtins.__import__

    def selective_import(name, *args, **kwargs):
        if name == "jsonschema":
            raise ImportError("validator intentionally unavailable")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", selective_import)
    result = check(catalog)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "schema_validation_unavailable_or_invalid"
    assert result["effect_permitted"] is False


def test_schema_enum_and_missing_required_are_strict(catalog):
    invalid = check(
        catalog, name="gerar_relatorio_local", args={"titulo": "Sintetico", "formato": "exe"}
    )
    assert invalid["reason_code"] == "schema_mismatch"
    missing = check(catalog, name="cadastrar_cliente", args={})
    assert missing["reason_code"] == "schema_mismatch"
    assert invalid["tool_executed"] is missing["tool_executed"] is False


def test_nested_remote_schema_reference_never_fetched(catalog):
    catalog["listar_estoque"] = {
        "type": "object",
        "properties": {
            "extra": {
                "type": "object",
                "properties": {"campo": {"$ref": "https://example.invalid/would_be_remote"}},
            }
        },
    }
    result = check(catalog)
    assert result["reason_code"] == "unsupported_schema"
    assert result["effect_permitted"] is False


def test_rejection_does_not_echo_sensitive_arguments(catalog):
    secret = "SENHA_FICTICIA_NUNCA_PERSISTIR"
    result = check(
        catalog,
        name="buscar_item_estoque",
        args={"query": secret, "access_token": "NAO_AUTORIZADO"},
    )
    assert result["reason_code"] == "unexpected_argument"
    assert secret not in json.dumps(result)
    assert "NAO_AUTORIZADO" not in json.dumps(result)


def test_cyclic_schema_fails_closed_without_crashing_shadow_screen(catalog):
    schema = {"type": "object", "properties": {}}
    schema["properties"]["loop"] = schema
    catalog["listar_estoque"] = schema

    result = check(catalog)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "unsupported_schema"
    assert result["effect_permitted"] is False
    assert result["tool_executed"] is False


def test_deeply_nested_schema_fails_closed_without_crashing_shadow_screen(catalog):
    schema = {"type": "object", "properties": {}}
    node = schema["properties"]
    for _ in range(1200):
        child = {}
        node["next"] = child
        node = child
    catalog["listar_estoque"] = schema

    result = check(catalog)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "unsupported_schema"
    assert result["effect_permitted"] is False
    assert result["tool_executed"] is False


def test_unicode_argument_limit_counts_utf8_bytes_not_characters(catalog):
    result = check(catalog, name="buscar_item_estoque", args={"query": "á" * 9000})
    assert result["status"] == "blocked"
    assert result["reason_code"] == "arguments_too_large_or_unserializable"
    assert result["effect_permitted"] is False


def test_unicode_schema_limit_counts_utf8_bytes_not_characters(catalog):
    catalog["listar_estoque"] = {
        "type": "object",
        "properties": {},
        "description": "á" * 40000,
    }
    result = check(catalog)
    assert result["status"] == "blocked"
    assert result["reason_code"] == "unsupported_schema"
    assert result["effect_permitted"] is False
