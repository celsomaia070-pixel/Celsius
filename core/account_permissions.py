"""Versioned account grants; legacy conversion is an explicit offline operation."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

PERMISSIONS_VERSION = 1
PERMISSION_ACTIONS = ("read", "write", "execute")
# Freeze the legacy boundary. Adding a module must never grant it to old accounts.
PERMISSION_MODULES_V1 = (
    "inventory",
    "knowledge",
    "reports",
    "memory",
    "agenda",
    "customers",
    "suppliers",
    "products_services",
    "cases_deadlines",
    "quotes",
    "finance",
    "notifications",
)


def full_local_permissions() -> dict[str, list[str]]:
    return {module: list(PERMISSION_ACTIONS) for module in PERMISSION_MODULES_V1}


def validate_permissions(values: Any) -> dict[str, list[str]]:
    from core.module_access import MODULE_ACCESS_NAMES

    if not isinstance(values, dict) or any(
        key not in MODULE_ACCESS_NAMES
        or not isinstance(actions, list)
        or any(action not in PERMISSION_ACTIONS for action in actions)
        for key, actions in values.items()
    ):
        raise ValueError("Permissões de módulo inválidas.")
    return {key: list(dict.fromkeys(actions)) for key, actions in values.items()}


def permission_version(record: dict) -> int:
    version = record.get("module_permissions_version", 0)
    if type(version) is not int or version not in (0, PERMISSIONS_VERSION):
        raise ValueError("Versão de permissões não suportada.")
    return version


def legacy_permissions(record: dict) -> dict[str, list[str]]:
    if permission_version(record) != 0:
        raise ValueError("A conta já possui permissões versionadas.")
    if record.get("role", "user") not in {"admin", "manager", "user", "viewer"}:
        raise ValueError("Papel de conta inválido.")
    explicit = validate_permissions(record.get("module_permissions", {}))
    viewer = record.get("role") == "viewer"
    return {
        module: [
            action
            for action in explicit.get(module, list(PERMISSION_ACTIONS))
            if not viewer or action == "read"
        ]
        for module in PERMISSION_MODULES_V1
    }


def decode_permissions_record(record: dict) -> dict:
    result = deepcopy(record)
    result["module_permissions_version"] = permission_version(result)
    result["module_permissions"] = validate_permissions(result.get("module_permissions", {}))
    return result
