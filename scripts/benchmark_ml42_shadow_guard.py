"""ML.4.2: offline-only deterministic proposal screening; never executes tools.

Supplied catalog, candidate offering and *trusted* tool grants are data from
separate upstream boundaries, not authorization created by an LLM proposal.
This screening cannot replace live principal, consent, path or mode checks.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.tool_approval import SENSITIVE_TOOLS  # noqa: E402
from core.tool_policy import Risk, assess_tool  # noqa: E402

_ID = re.compile(r"[a-z][a-z0-9_]{0,79}\Z")
_MAX_ARGUMENT_BYTES = 16_384
_MAX_SCHEMA_BYTES = 65_536
_UNSAFE_SCHEMA_KEYS = frozenset({"$ref", "$dynamicRef", "$recursiveRef", "$id", "$schema"})


def _contains_unsafe_schema_keyword(value: object) -> bool:
    """Reject unsafe keywords, cycles and excessive nesting without recursion."""
    pending = [(value, 0)]
    seen: set[int] = set()
    while pending:
        current, depth = pending.pop()
        if not isinstance(current, (dict, list)):
            continue
        # Shared container identities are also refused conservatively; registry
        # schemas are expected to be plain JSON trees, not Python object graphs.
        if depth > 64 or id(current) in seen:
            return True
        seen.add(id(current))
        if isinstance(current, dict):
            if _UNSAFE_SCHEMA_KEYS & current.keys():
                return True
            children = current.values()
        else:
            children = current
        pending.extend((child, depth + 1) for child in children)
    return False


def _bounded_json(value: object, maximum: int) -> bool:
    try:
        payload = json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")
        return len(payload) <= maximum
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        return False


def inspect_shadow_candidate(
    *,
    intent: str,
    tool_name: str,
    arguments: object,
    offered_tool_names: frozenset[str],
    trusted_allowed_tool_names: frozenset[str],
    catalog_schemas: Mapping[str, dict],
) -> dict:
    """Metadata-only screening; a passing result still forbids effects.

    The trusted_allowed_tool_names argument must come from a validated
    authorization context; do not populate it from the proposed LLM payload.
    """
    report = {
        "tool_id": tool_name if isinstance(tool_name, str) and _ID.fullmatch(tool_name) else None,
        "status": "blocked",
        "reason_code": "invalid_candidate",
        "schema_valid": False,
        "policy_known": False,
        "risk": "unknown",
        "policy_requires_confirmation": True,
        "trusted_scope_verified": False,
        "runtime_authorization_verified": False,
        "context_and_path_validation_verified": False,
        "effect_permitted": False,
        "tool_executed": False,
        "production_routing_changed": False,
    }

    def reject(reason: str) -> dict:
        return report | {"reason_code": reason}

    if not isinstance(catalog_schemas, Mapping):
        return reject("invalid_catalog")
    if not isinstance(tool_name, str) or not _ID.fullmatch(tool_name):
        return reject("invalid_tool_id")
    if (
        not isinstance(offered_tool_names, frozenset)
        or not isinstance(trusted_allowed_tool_names, frozenset)
        or not all(
            isinstance(item, str) and _ID.fullmatch(item)
            for item in offered_tool_names | trusted_allowed_tool_names
        )
    ):
        return reject("invalid_trusted_context")
    if not isinstance(intent, str) or intent not in {"tools", "task"}:
        return reject("nonoperational_intent")
    if tool_name not in catalog_schemas:
        return reject("unknown_tool")
    if tool_name not in offered_tool_names:
        return reject("not_offered")
    if tool_name not in trusted_allowed_tool_names:
        return reject("not_in_trusted_allowlist")
    if not isinstance(arguments, dict) or not all(isinstance(k, str) for k in arguments):
        return reject("invalid_arguments")
    if not _bounded_json(arguments, _MAX_ARGUMENT_BYTES):
        return reject("arguments_too_large_or_unserializable")

    schema = catalog_schemas[tool_name]
    if (
        not isinstance(schema, dict)
        or schema.get("type") != "object"
        or not isinstance(schema.get("properties"), dict)
        or _contains_unsafe_schema_keyword(schema)
        or not _bounded_json(schema, _MAX_SCHEMA_BYTES)
    ):
        return reject("unsupported_schema")
    if set(arguments) - set(schema["properties"]):
        return reject("unexpected_argument")
    try:
        from jsonschema import Draft7Validator

        Draft7Validator.check_schema(schema)
        if not Draft7Validator(schema).is_valid(arguments):
            return reject("schema_mismatch")
    except Exception:
        # An unavailable validator or malformed schema fails closed.
        return reject("schema_validation_unavailable_or_invalid")

    policy = assess_tool(tool_name, arguments)
    if not policy.policy_known or policy.risk is Risk.UNKNOWN:
        return reject("unknown_risk_policy")
    report.update(
        schema_valid=True,
        policy_known=True,
        risk=policy.risk.value,
        policy_requires_confirmation=(policy.requires_confirmation or tool_name in SENSITIVE_TOOLS),
    )
    # There is never an executable verdict. Writes, derived files, external
    # effects and sensitive operations require further controls/consent.
    if report["policy_requires_confirmation"]:
        return report | {
            "status": "requires_confirmation_execution_blocked",
            "reason_code": "explicit_user_confirmation_required",
        }
    if policy.risk is not Risk.READ:
        return report | {
            "status": "further_controls_required_execution_blocked",
            "reason_code": "non_read_effect_requires_live_controls",
        }
    return report | {
        "status": "metadata_checks_passed_execution_blocked",
        "reason_code": "needs_live_authorization_and_context_checks",
    }


def inspect_shadow_in_current_context(
    *,
    intent: str,
    tool_name: str,
    arguments: object,
    offered_tool_names: frozenset[str],
    catalog_schemas: Mapping[str, dict],
    settings: object,
) -> dict:
    """Offline-only permission-snapshot probe using the application's guards.

    This function deliberately has NO caller-provided trusted allowlist.
    It reads the request-scoped binding and the currently revalidated
    principal, then calls the existing pre-execution policy/path guard.
    It never invokes a tool callable and can never approve execution.
    A successful snapshot must be rechecked immediately before a real
    action; TOCTOU and one-time user confirmation remain outside this probe.
    """
    from core.module_access_context import current_access
    from core.module_tool_access import enforce_tool_access, tool_available
    from core.operation_control import OperationCancelled, OperationTimeoutError
    from core.resource_access import current_principal

    def blocked(reason: str, base: dict | None = None) -> dict:
        result = (
            dict(base)
            if base is not None
            else {
                "tool_id": None,
                "schema_valid": False,
                "policy_known": False,
                "risk": "unknown",
                "policy_requires_confirmation": True,
                "trusted_scope_verified": False,
                "runtime_authorization_verified": False,
                "context_and_path_validation_verified": False,
                "effect_permitted": False,
                "tool_executed": False,
                "production_routing_changed": False,
            }
        )
        result.update(
            status="blocked",
            reason_code=reason,
            authorization_snapshot_passed=False,
            runtime_authorization_verified=False,
            context_and_path_validation_verified=False,
            effect_permitted=False,
            tool_executed=False,
            production_routing_changed=False,
        )
        return result

    decision = current_access()
    if decision is None or not decision.grant.scope or decision.denial:
        return blocked("missing_trusted_request_context")
    try:
        principal = current_principal()
    except PermissionError:
        return blocked("current_permission_denied")
    if principal.system or (
        principal.id != "local" and not decision.grant.scope.startswith(principal.id + ":")
    ):
        return blocked("principal_scope_mismatch")

    scope_matches = True
    allowed = (
        frozenset({tool_name})
        if isinstance(tool_name, str) and tool_available(tool_name)
        else frozenset()
    )
    result = inspect_shadow_candidate(
        intent=intent,
        tool_name=tool_name,
        arguments=arguments,
        offered_tool_names=offered_tool_names,
        trusted_allowed_tool_names=allowed,
        catalog_schemas=catalog_schemas,
    )
    result["trusted_scope_verified"] = scope_matches
    result["authorization_snapshot_passed"] = False
    if result["status"] == "blocked":
        return result
    try:
        # This guard checks current principal, granted module, mode and path.
        # No tool's registered function is called, and no consent is created.
        enforce_tool_access(tool_name, arguments, settings=settings)
    except (OperationCancelled, OperationTimeoutError):
        raise
    except (PermissionError, ValueError, OSError):
        return blocked("current_permission_denied", result)
    except Exception:
        # Never treat an unexpected policy-check failure as authorization.
        return blocked("current_preflight_unavailable", result)

    result["authorization_snapshot_passed"] = True
    # A passing snapshot is not a capability token or permission to run.
    return result


def replay_synthetic_policy_matrix() -> dict:
    """Read registry *schemas* only, exercise proposals without running functions."""
    from ai.tools import REGISTRO_FERRAMENTAS

    catalog = {tool.nome: tool.schema for tool in REGISTRO_FERRAMENTAS}
    cases = (
        ("tools", "listar_estoque", {}, frozenset({"listar_estoque"})),
        ("tools", "listar_documentos_rag", {}, frozenset()),
        (
            "task",
            "cadastrar_cliente",
            {"nome": "Cliente Ficticio"},
            frozenset({"cadastrar_cliente"}),
        ),
        ("tools", "buscar_item_estoque", {}, frozenset({"buscar_item_estoque"})),
        (
            "tools",
            "buscar_item_estoque",
            {"query": "parafuso", "senha": "x"},
            frozenset({"buscar_item_estoque"}),
        ),
        ("general", "listar_estoque", {}, frozenset({"listar_estoque"})),
        ("tools", "unknown_made_up", {}, frozenset({"unknown_made_up"})),
    )
    results = []
    for intent, name, args, allowed in cases:
        result = inspect_shadow_candidate(
            intent=intent,
            tool_name=name,
            arguments=args,
            offered_tool_names=frozenset({name}),
            trusted_allowed_tool_names=allowed,
            catalog_schemas=catalog,
        )
        results.append(result)
    return {
        "status": "offline_ml42_proposal_gate_no_execution",
        "registry_tool_count": len(catalog),
        "synthetic_cases": len(results),
        "decision_counts": dict(sorted(Counter(item["status"] for item in results).items())),
        "reason_counts": dict(sorted(Counter(item["reason_code"] for item in results).items())),
        "tools_executed": 0,
        "private_data_accessed": False,
        "real_user_consent_produced": False,
        "production_routing_changed": False,
        "runtime_authorization_verified": False,
        "independent_acceptance_verified": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-offline", action="store_true")
    args = parser.parse_args(argv)
    if not args.run_offline:
        print("No ML.4.2 screening performed. Use --run-offline for synthetic-only checks.")
        return 0
    print(json.dumps(replay_synthetic_policy_matrix(), ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
