"""Offline, audited conversion of legacy grants, with no runtime fallback."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from pathlib import Path

from core.account_permissions import (
    PERMISSIONS_VERSION,
    decode_permissions_record,
    legacy_permissions,
    permission_version,
)
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json, locked_path, read_json


def _digest(value) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode()
    ).hexdigest()


def _inventory(data_dir: Path):
    root = Path(data_dir).resolve()
    rows: list[tuple[Path, dict, str, int | str]] = []
    blocked: list[dict[str, str]] = []
    for path in sorted((root / "users").glob("*.json")):
        path = validate_managed_path(path, data_root=root / "users")
        try:
            record = read_json(path, None)
            if not isinstance(record, dict) or record.get("id") != path.stem:
                raise ValueError("invalid_record")
            if record.get("_deleted"):
                rows.append((path, record, _digest(record), "deleted"))
                continue
            decode_permissions_record(record)
            version = permission_version(record)
            if record.get("role", "user") not in {"admin", "manager", "user", "viewer"}:
                raise ValueError("invalid_role")
            if version == 0:
                legacy_permissions(record)
                backup = root / "account_permissions_v1_backups" / path.name
                if backup.exists():
                    raise ValueError("legacy_record_after_prior_attempt")
                # Validate the ledger before touching any profile in the batch.
                from core.transaction_audit import account_event

                account_event(record, "migrate_permissions_v1")
            rows.append((path, record, _digest(record), version))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            blocked.append({"account_ref": _digest(path.name)[:16], "reason": type(exc).__name__})
    return rows, blocked


def _report(rows, blocked) -> dict:
    return {
        "target_version": PERMISSIONS_VERSION,
        "legacy_accounts": sum(version == 0 for _, _, _, version in rows),
        "current_accounts": sum(version == PERMISSIONS_VERSION for _, _, _, version in rows),
        "deleted_accounts": sum(version == "deleted" for _, _, _, version in rows),
        "blocked_accounts": blocked,
        "plan_digest": _digest([(path.name, digest, version) for path, _, digest, version in rows]),
        "policy": "freeze_existing_known_module_rights; new_accounts_and_modules_default_deny",
    }


def plan_migration(data_dir: Path) -> dict:
    from core.resource_access import SYSTEM, bind_principal

    with bind_principal(SYSTEM):
        return _report(*_inventory(data_dir))


def apply_migration(data_dir: Path, *, expected_digest: str, writers_stopped: bool) -> dict:
    from core.resource_access import SYSTEM, bind_principal
    from core.transaction_audit import account_event

    if not writers_stopped:
        raise ValueError("Pare todos os processos que gravam contas antes da migração.")
    root = Path(data_dir).resolve()
    migrated = 0
    with bind_principal(SYSTEM), locked_path(root / "users" / "permissions-migration"):
        rows, blocked = _inventory(root)
        report = _report(rows, blocked)
        if blocked or report["plan_digest"] != expected_digest:
            raise ValueError("Inventário alterado ou contas inválidas; gere e revise novo plano.")
        for path, original, digest, version in rows:
            if version != 0:
                continue
            with locked_path(path):
                current = read_json(path, None)
                if _digest(current) != digest:
                    raise ValueError("Conta alterada após o plano; migração interrompida.")
                backup = validate_managed_path(
                    root / "account_permissions_v1_backups" / path.name, data_root=root
                )
                if backup.exists():
                    raise ValueError(
                        "Backup anterior detectado; não reimportar permissões legadas."
                    )
                candidate = deepcopy(original)
                candidate["module_permissions"] = legacy_permissions(original)
                candidate["module_permissions_version"] = PERMISSIONS_VERSION
                candidate["_audit"] = account_event(original, "migrate_permissions_v1")
                atomic_write_json(backup, original)
                atomic_write_json(path, candidate)
                migrated += 1
    return {**report, "migrated_accounts": migrated, "state": "applied"}
