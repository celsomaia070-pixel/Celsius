"""Default-deny, deliberate legacy migration and positive authorization paths."""

import copy
import json
import multiprocessing
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from core.account_permissions import full_local_permissions
from core.account_permissions_migration import apply_migration, plan_migration
from core.json_persistence import atomic_write_json, read_json
from core.resource_access import (
    LOCAL,
    SYSTEM,
    Principal,
    bind_principal,
    principal_for_user,
    require_module,
)
from core.settings import Settings
from core.users import UserRole, UserService
from core.web_api import create_app


def _observe_revocation_in_process(directory, account_id, ready, release, result):
    users = UserService(directory)
    account = users.get_user(account_id)
    with bind_principal(principal_for_user(account), users.get_user):
        require_module("inventory")
        ready.set()
        if not release.wait(15):
            raise TimeoutError("synthetic revocation wait")
        try:
            require_module("inventory")
        except PermissionError:
            result.put(True)
        else:
            result.put(False)


def legacy_account(tmp_path, *, role="user", grants=None):
    service = UserService(tmp_path)
    account = service.register("synthetic@example.test", "synthetic-password")
    path = tmp_path / "users" / f"{account.id}.json"
    record = read_json(path, None)
    record.pop("module_permissions_version")
    record["role"] = role
    record["module_permissions"] = grants or {}
    atomic_write_json(path, record)
    return service, account.id, path, record


@pytest.mark.parametrize("role", ["admin", "manager", "user", "viewer", "unknown"])
def test_identity_and_role_without_grants_do_not_authorize_data(role):
    principal = Principal("synthetic", role)
    assert not principal.allows("inventory")
    assert not principal.allows("knowledge", "execute")


@pytest.mark.parametrize(
    "principal", [LOCAL, SYSTEM, Principal("synthetic", "admin", (("invented", ("read",)),))]
)
def test_unknown_modules_and_actions_are_denied_even_for_trusted_identity(principal):
    assert not principal.allows("invented")
    assert not principal.allows("inventory", "invented")


def test_trusted_desktop_and_system_keep_explicit_known_rights():
    for principal in (LOCAL, SYSTEM):
        with bind_principal(principal):
            for module in full_local_permissions():
                for action in ("read", "write", "execute"):
                    require_module(module, action)


def test_new_member_and_partial_grant_default_deny(tmp_path):
    service = UserService(tmp_path)
    owner = service.register("admin@synthetic.test", "synthetic-password")
    member = service.register("member@synthetic.test", "synthetic-password")
    assert principal_for_user(owner).allows("inventory", "write")
    assert member.module_permissions_version == 1 and member.module_permissions == {}
    assert not principal_for_user(member).allows("inventory")
    additional_admin = service.register(
        "another-admin@synthetic.test", "synthetic-password", role=UserRole.ADMIN
    )
    assert not principal_for_user(additional_admin).allows("inventory")
    service.update_user(member.id, module_permissions={"inventory": ["read"]})
    permitted = principal_for_user(service.get_user(member.id))
    assert permitted.allows("inventory")
    assert not permitted.allows("inventory", "write")
    assert not permitted.allows("knowledge")
    assert not permitted.allows("notifications")


def test_viewer_ceiling_survives_explicit_write_grant(tmp_path):
    service = UserService(tmp_path)
    account = service.register("viewer@synthetic.test", "synthetic-password")
    account = service.update_user(
        account.id, role=UserRole.VIEWER, module_permissions={"inventory": ["read", "write"]}
    )
    assert principal_for_user(account).allows("inventory")
    assert not principal_for_user(account).allows("inventory", "write")


def test_legacy_account_cannot_gain_permissions_from_login_or_profile_save(tmp_path):
    service, account_id, path, _ = legacy_account(tmp_path)
    assert not principal_for_user(service.get_user(account_id)).allows("inventory")
    service.authenticate("synthetic@example.test", "synthetic-password")
    service.update_sidebar_preferences(account_id, {"show_memories": True})
    assert read_json(path, None)["module_permissions_version"] == 0
    assert not principal_for_user(service.get_user(account_id)).allows("inventory")


@pytest.mark.parametrize("version", [2, True, "1", None, -1])
def test_unknown_or_invalid_schema_does_not_authorize_account(tmp_path, version):
    service, account_id, path, record = legacy_account(tmp_path)
    record["module_permissions_version"] = version
    atomic_write_json(path, record)
    assert service.get_user(account_id) is None
    assert service.has_registered_users()


@pytest.mark.parametrize("role", ["admin", "manager", "user", "viewer"])
def test_offline_migration_freezes_effective_legacy_rights_and_keeps_denials(tmp_path, role):
    service, account_id, path, before = legacy_account(
        tmp_path, role=role, grants={"inventory": [], "knowledge": ["read"]}
    )
    plan = plan_migration(tmp_path)
    assert plan["legacy_accounts"] == 1 and plan["blocked_accounts"] == []
    assert read_json(path, None) == before
    assert "synthetic@example" not in json.dumps(plan)
    assert "password_hash" not in json.dumps(plan)
    result = apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)
    assert result["migrated_accounts"] == 1
    updated = service.get_user(account_id)
    assert updated.module_permissions_version == 1
    principal = principal_for_user(updated)
    assert not principal.allows("inventory")
    assert principal.allows("knowledge") and not principal.allows("knowledge", "write")
    assert principal.allows("agenda")
    assert principal.allows("agenda", "write") == (role != "viewer")
    assert not principal.allows("new_module")
    after = read_json(path, None)
    assert after["password_hash"] == before["password_hash"]
    assert after["_audit"]["events"][-1]["operation"] == "migrate_permissions_v1"
    assert read_json(tmp_path / "account_permissions_v1_backups" / path.name, None) == before
    after_plan = plan_migration(tmp_path)
    assert after_plan["legacy_accounts"] == 0 and after_plan["current_accounts"] == 1
    assert (
        apply_migration(tmp_path, expected_digest=after_plan["plan_digest"], writers_stopped=True)[
            "migrated_accounts"
        ]
        == 0
    )
    assert read_json(path, None) == after


def test_migration_requires_stopped_writers_and_unchanged_plan(tmp_path):
    _, _, path, record = legacy_account(tmp_path)
    plan = plan_migration(tmp_path)
    with pytest.raises(ValueError):
        apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=False)
    changed = copy.deepcopy(record)
    changed["module_permissions"] = {"inventory": []}
    atomic_write_json(path, changed)
    with pytest.raises(ValueError):
        apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)
    assert read_json(path, None) == changed
    assert not (tmp_path / "account_permissions_v1_backups").exists()


def test_failed_migration_keeps_account_denied_and_refuses_legacy_reimport(tmp_path, monkeypatch):
    import core.account_permissions_migration as migration

    service, account_id, path, before = legacy_account(tmp_path)
    plan = plan_migration(tmp_path)
    write = migration.atomic_write_json

    def fail_profile(target, value):
        if target == path:
            raise OSError("synthetic persistence failure")
        return write(target, value)

    monkeypatch.setattr(migration, "atomic_write_json", fail_profile)
    with pytest.raises(OSError):
        apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)
    assert read_json(path, None) == before
    assert not principal_for_user(service.get_user(account_id)).allows("inventory")
    assert plan_migration(tmp_path)["blocked_accounts"]


def test_downgraded_profile_cannot_reacquire_revoked_permissions(tmp_path):
    service, account_id, path, before = legacy_account(tmp_path)
    plan = plan_migration(tmp_path)
    apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)
    service.update_user(account_id, module_permissions={})
    atomic_write_json(path, before)
    assert not principal_for_user(service.get_user(account_id)).allows("inventory")
    assert plan_migration(tmp_path)["blocked_accounts"]


def test_held_identity_revalidates_revocation_from_another_service(tmp_path):
    first = UserService(tmp_path)
    user = first.register("admin@synthetic.test", "synthetic-password")
    second = UserService(tmp_path)
    with bind_principal(principal_for_user(user), first.get_user):
        require_module("inventory")
        second.update_user(user.id, module_permissions={"knowledge": ["read"]})
        with pytest.raises(PermissionError):
            require_module("inventory")
        require_module("knowledge")


def test_http_explicit_grants_allow_read_and_no_self_escalation(tmp_path):
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    settings.voice.enabled = False
    app = create_app(settings=settings)
    users = app.state.user_service
    admin = users.register("admin@synthetic.test", "synthetic-password")
    member = users.register("member@synthetic.test", "synthetic-password")
    headers = {
        role: {
            "Authorization": "Bearer "
            + users.authenticate(user.email, "synthetic-password").access_token
        }
        for role, user in (("admin", admin), ("member", member))
    }
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/inventory",
            headers=headers["admin"],
            json={"name": "Synthetic item", "quantity": 7},
        )
        assert created.status_code == 201
        assert client.get("/api/v1/inventory", headers=headers["member"]).status_code == 403
        assert (
            client.put(
                f"/api/v1/auth/users/{member.id}",
                headers=headers["member"],
                json={"module_permissions": full_local_permissions()},
            ).status_code
            == 403
        )
        grant = client.put(
            f"/api/v1/auth/users/{member.id}",
            headers=headers["admin"],
            json={"module_permissions": {"inventory": ["read"]}},
        )
        assert grant.status_code == 200 and grant.json()["module_permissions_version"] == 1
        read = client.get("/api/v1/inventory", headers=headers["member"])
        assert read.status_code == 200 and read.json()["count"] == 1
        assert (
            client.post(
                "/api/v1/inventory", headers=headers["member"], json={"name": "Must not write"}
            ).status_code
            == 403
        )
        assert client.get("/api/v1/inventory", headers=headers["admin"]).json()["count"] == 1
        assert client.get("/api/v1/agenda", headers=headers["member"]).status_code == 403
        assert (
            client.post(
                "/api/v1/auth/register",
                headers=headers["member"],
                json={
                    "email": "intruder@synthetic.test",
                    "password": "synthetic-password",
                    "module_permissions": full_local_permissions(),
                },
            ).status_code
            == 403
        )


def test_new_module_does_not_automatically_expand_trusted_grants(monkeypatch):
    from core.module_access import MODULE_ACCESS_NAMES

    monkeypatch.setitem(MODULE_ACCESS_NAMES, "future_module", "FUTURE")
    assert not LOCAL.allows("future_module")
    assert not SYSTEM.allows("future_module")
    assert Principal("explicit", "user", (("future_module", ("read",)),)).allows("future_module")


def test_real_process_revalidates_revocation_with_cached_service(tmp_path):
    users = UserService(tmp_path)
    account = users.register("owner@synthetic.test", "synthetic-password")
    context = multiprocessing.get_context("spawn")
    ready, release = context.Event(), context.Event()
    result = context.Queue()
    process = context.Process(
        target=_observe_revocation_in_process,
        args=(tmp_path, account.id, ready, release, result),
    )
    process.start()
    try:
        assert ready.wait(15)
        users.update_user(account.id, module_permissions={})
        release.set()
        assert result.get(timeout=15) is True
        process.join(15)
        assert process.exitcode == 0
    finally:
        release.set()
        if process.is_alive():
            process.terminate()
            process.join(5)


def test_invalid_batch_is_rejected_before_any_account_is_written(tmp_path):
    _, _, path, before = legacy_account(tmp_path)
    invalid = copy.deepcopy(before)
    invalid["id"] = "invalid"
    invalid["module_permissions_version"] = 99
    atomic_write_json(tmp_path / "users" / "invalid.json", invalid)
    plan = plan_migration(tmp_path)
    assert plan["blocked_accounts"]
    with pytest.raises(ValueError):
        apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)
    assert read_json(path, None) == before
    assert not (tmp_path / "account_permissions_v1_backups").exists()


def test_migration_does_not_import_model_runtime(tmp_path, monkeypatch):
    import sys

    legacy_account(tmp_path)
    monkeypatch.setitem(sys.modules, "core.llama_cpp", None)
    monkeypatch.setitem(sys.modules, "core.embeddings", None)
    plan = plan_migration(tmp_path)
    assert (
        apply_migration(tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True)[
            "migrated_accounts"
        ]
        == 1
    )


def test_new_member_can_chat_without_business_data_grants(tmp_path):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.features.memory = False
    settings.voice.enabled = False
    hub = EventHub()
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=hub,
        responder=lambda *_args, **_kwargs: "Synthetic general explanation",
        ensure_model_ready=lambda *_args: None,
    )
    app = create_app(settings=settings, chat_coordinator=coordinator, event_hub=hub)
    users = app.state.user_service
    users.register("owner@synthetic.test", "synthetic-password")
    member = users.register("member@synthetic.test", "synthetic-password")
    token = users.authenticate(member.email, "synthetic-password").access_token
    headers = {"Authorization": "Bearer " + token}
    with TestClient(app) as client:
        accepted = client.post(
            "/api/v1/chat/messages",
            headers=headers,
            json={"message": "Explique um conceito geral de engenharia"},
        )
        assert accepted.status_code == 202
        job = accepted.json()["job"]
        deadline = time.monotonic() + 4
        while job["status"] not in {"completed", "failed", "cancelled"}:
            assert time.monotonic() < deadline
            time.sleep(0.01)
            job = client.get(f"/api/v1/chat/jobs/{job['id']}", headers=headers).json()["job"]
        assert job["status"] == "completed" and job["response"] == "Synthetic general explanation"
        assert client.get("/api/v1/inventory", headers=headers).status_code == 403
