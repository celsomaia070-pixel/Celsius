"""Explicit offline enrollment of already verifiable account session families."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from core.account_permissions import decode_permissions_record
from core.device_access import DeviceAccessStore
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json, locked_path, read_json
from core.sqlite_store import copy_database, readonly_uri
from core.users import User, UserRole


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def _owner(root, identifier):
    try:
        path = validate_managed_path(
            root / "users" / f"{identifier}.json", data_root=root / "users"
        )
        record = read_json(path, None)
        if not record or record.get("id") != identifier or record.get("_deleted"):
            return None
        record.pop("_audit", None)
        record = decode_permissions_record(record)
        record["role"] = UserRole(record.get("role", "user"))
        return User(**record)
    except (OSError, ValueError, TypeError):
        return None


def _inventory(data_dir):
    root = Path(data_dir).resolve()
    tokens = read_json(root / "auth_tokens.json", {})
    if not isinstance(tokens, dict):
        raise ValueError("Cadastro de sessões inválido.")
    registry = {}
    database = root / "device_access.db"
    if database.exists():
        with closing(sqlite3.connect(readonly_uri(database), uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("Versão do cadastro de dispositivos não suportada.")
            registry = {row["id"]: dict(row) for row in connection.execute("SELECT * FROM devices")}
    profiles = {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted((root / "users").glob("*.json"))
    }
    groups: dict[str, list[tuple[str, dict[str, Any]]]] = {}
    invalid = 0
    for key, row in tokens.items():
        if not isinstance(row, dict) or not re.fullmatch(
            r"[a-f0-9]{24}", str(row.get("session_id") or "")
        ):
            invalid += 1
            continue
        groups.setdefault(row["session_id"], []).append((key, row))
    eligible, current, rejected = {}, 0, invalid
    now = time.time()
    for identifier, records in groups.items():
        if all(
            type(row.get("device_version")) is int and row["device_version"] == 1
            for _, row in records
        ):
            current += 1
            continue
        if any(
            type(row.get("device_version", 0)) is not int or row.get("device_version", 0) != 0
            for _, row in records
        ):
            rejected += 1
            continue
        first = records[0][1]
        user = _owner(root, first.get("user_id"))
        if (
            not user
            or not user.is_active
            or any(
                row.get("user_id") != user.id
                or type(row.get("auth_version", 0)) is not int
                or row.get("auth_version", 0) != user.auth_version
                or row.get("type") not in {"access", "refresh"}
                for _, row in records
            )
        ):
            rejected += 1
            continue
        refresh = [(key, row) for key, row in records if row.get("type") == "refresh"]
        if len(refresh) != 1:
            rejected += 1
            continue
        key, row = refresh[0]
        try:
            expiry = datetime.fromisoformat(row["expires_at"])
            if expiry.tzinfo is None or expiry.timestamp() <= now:
                raise ValueError("Expired")
        except (ValueError, TypeError, KeyError):
            rejected += 1
            continue
        digest = (
            key.removeprefix("sha256:")
            if key.startswith("sha256:")
            else hashlib.sha256(key.encode()).hexdigest()
        )
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            rejected += 1
            continue
        existing = registry.get(identifier)
        if existing and not (
            existing["owner_id"] == user.id
            and existing["auth_version"] == user.auth_version
            and existing["purpose"] == "account"
            and existing["refresh_hash"] == digest
            and existing["revoked_at"] == 0
            and existing["expires_at"] > now
        ):
            rejected += 1
            continue
        eligible[identifier] = {
            "user": user,
            "digest": digest,
            "expires_at": expiry.timestamp(),
            "existing": bool(existing),
            "keys": [key for key, _ in records],
        }
    report = {
        "target_version": 1,
        "eligible_legacy_sessions": len(eligible),
        "current_sessions": current,
        "requiring_login": rejected,
        "plan_digest": _hash({"tokens": tokens, "profiles": profiles, "registry": registry}),
        "policy": "enroll_verified_session_families; never_restore_revoked_devices",
    }
    return report, tokens, eligible


def plan_migration(data_dir):
    return _inventory(data_dir)[0]


def apply_migration(data_dir, *, expected_digest, writers_stopped):
    if not writers_stopped:
        raise ValueError("Pare os escritores Celsius antes da migração de sessões.")
    root = Path(data_dir).resolve()
    with locked_path(root / "auth_tokens.json"):
        report, tokens, eligible = _inventory(root)
        if report["plan_digest"] != expected_digest:
            raise ValueError("Sessões ou perfis alterados após o plano; revise novamente.")
        if not eligible:
            return {**report, "state": "already_current", "migrated_sessions": 0}
        backup_root = root / "device_identity_backups" / secrets.token_hex(8)
        atomic_write_json(
            validate_managed_path(backup_root / "auth_tokens.json", data_root=root), tokens
        )
        database = root / "device_access.db"
        if database.exists():
            copy_database(database, backup_root / "device_access.db", data_root=root)
        store = DeviceAccessStore(
            root,
            owner_resolver=lambda identifier: _owner(root, identifier),
            local_allowed=lambda: False,
        )
        for identifier, candidate in eligible.items():
            if not candidate["existing"]:
                store.register_account(
                    candidate["user"],
                    identifier=identifier,
                    refresh_digest=candidate["digest"],
                    expires_at=candidate["expires_at"],
                    label="Sessão anterior verificada",
                )
            for key in candidate["keys"]:
                tokens[key]["device_version"] = 1
        normalized = {
            (
                key
                if key.startswith("sha256:")
                else "sha256:" + hashlib.sha256(key.encode()).hexdigest()
            ): value
            for key, value in tokens.items()
        }
        atomic_write_json(root / "auth_tokens.json", normalized)
        return {
            **report,
            "state": "applied",
            "migrated_sessions": len(eligible),
            "private_backups_created": True,
        }
