"""Durable device isolation with real SQLite/JSON and synthetic credentials."""

import concurrent.futures
import json
import threading
from contextvars import copy_context

import pytest

from core.device_access import bind_device_guard
from core.resource_access import bind_principal, principal_for_user, require_module
from core.users import UserService


@pytest.fixture
def accounts(tmp_path):
    users = UserService(tmp_path)
    admin = users.register("admin@synthetic.test", "synthetic-password")
    alice = users.register(
        "alice@synthetic.test", "synthetic-password", module_permissions={"inventory": ["read"]}
    )
    bob = users.register("bob@synthetic.test", "synthetic-password")
    return users, admin, alice, bob


def login(users, user):
    return users.authenticate(user.email, "synthetic-password")


def _revoke_process(data_dir, identifier, owner_id, queue):
    users = UserService(data_dir)
    queue.put(users.device_store.revoke(identifier, owner_id))


def test_windows_process_revocation_is_seen_by_existing_service(accounts, tmp_path):
    import multiprocessing

    users, _, alice, _ = accounts
    first, second = login(users, alice), login(users, alice)
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    child = context.Process(
        target=_revoke_process, args=(tmp_path, first.device_id, alice.id, queue)
    )
    child.start()
    child.join(25)
    if child.is_alive():
        child.terminate()
        child.join(5)
        pytest.fail("Device revocation child did not finish")
    assert child.exitcode == 0 and queue.get(timeout=5)
    assert users.validate_token(first.access_token) is None
    with pytest.raises(ValueError):
        users.refresh(first.refresh_token)
    assert users.validate_token(second.access_token) is not None


def pair(users, user, *, purpose="companion", **kwargs):
    code = users.device_store.issue_pairing(user.id, user.auth_version, purpose=purpose, **kwargs)
    return users.device_store.exchange_pairing(code, purpose=purpose, owner_id=user.id)


def test_revoking_one_device_preserves_other_sessions_and_survives_restart(accounts, tmp_path):
    users, _, alice, _ = accounts
    first, second = login(users, alice), login(users, alice)
    assert first.device_id != second.device_id
    fresh = UserService(tmp_path)
    assert fresh.device_store.revoke(first.device_id, alice.id)
    assert users.validate_token(first.access_token) is None
    with pytest.raises(ValueError):
        users.refresh(first.refresh_token)
    assert UserService(tmp_path).validate_token(second.access_token).id == alice.id


def test_refresh_keeps_device_identity_and_cannot_resurrect_revoked_session(accounts):
    users, _, alice, _ = accounts
    tokens = login(users, alice)
    renewed = users.refresh(tokens.refresh_token)
    assert renewed.device_id == tokens.device_id
    users.device_store.revoke(renewed.device_id, alice.id)
    assert users.validate_token(renewed.access_token) is None
    with pytest.raises(ValueError):
        users.refresh(renewed.refresh_token)


def test_concurrent_refresh_is_consumed_once_across_service_instances(accounts, tmp_path):
    users, _, alice, _ = accounts
    tokens = login(users, alice)
    others = [UserService(tmp_path), UserService(tmp_path)]
    barrier = threading.Barrier(2)
    for service in others:
        original = service.device_store.rotate_refresh

        def synchronized(*args, original=original, **kwargs):
            barrier.wait(timeout=10)
            return original(*args, **kwargs)

        service.device_store.rotate_refresh = synchronized

    def refresh(service):
        try:
            return service.refresh(tokens.refresh_token)
        except ValueError:
            return None

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(refresh, others))
    issued = [result for result in results if result is not None]
    assert len(issued) == 1
    assert users.validate_token(issued[0].access_token) is not None


def test_pairing_is_single_use_bound_to_owner_and_purpose(accounts, tmp_path):
    users, _, alice, bob = accounts
    code = users.device_store.issue_pairing(alice.id, alice.auth_version, purpose="companion")
    assert not users.device_store.exchange_pairing(code, purpose="browser", owner_id=alice.id)
    assert not users.device_store.exchange_pairing(code, purpose="companion", owner_id=bob.id)
    other = UserService(tmp_path)
    token = other.device_store.exchange_pairing(code, purpose="companion", owner_id=alice.id)
    assert token
    assert not users.device_store.exchange_pairing(code, purpose="companion", owner_id=alice.id)
    record = users.device_store.validate_credential(token, purpose="companion", owner_id=alice.id)
    assert record and not users.device_store.validate_credential(token, purpose="browser")
    assert users.device_store.revoke(record["id"], alice.id)
    assert not UserService(tmp_path).device_store.validate_credential(token, purpose="companion")


def test_credentials_are_not_stored_or_listed_in_plaintext(accounts, tmp_path):
    users, _, alice, _ = accounts
    tokens = login(users, alice)
    code = users.device_store.issue_pairing(alice.id, alice.auth_version, purpose="browser")
    token = users.device_store.exchange_pairing(code, purpose="browser")
    listed = json.dumps(users.device_store.list_devices(alice.id))
    persisted = b"".join(path.read_bytes() for path in tmp_path.glob("device_access.db*"))
    for secret in (tokens.access_token, tokens.refresh_token, code, token):
        assert secret not in listed
        assert secret.encode() not in persisted
    assert "token_hash" not in listed and "refresh_hash" not in listed


def test_account_boundary_and_admin_control_are_explicit(accounts):
    users, admin, alice, bob = accounts
    tokens = login(users, alice)
    assert not users.device_store.revoke(tokens.device_id, bob.id)
    assert not users.device_store.rename(tokens.device_id, bob.id, "Hijack")
    assert users.device_store.list_devices(bob.id) == []
    with pytest.raises(PermissionError):
        users.device_store.list_devices(bob.id, all_accounts=True)
    assert users.device_store.rename(tokens.device_id, alice.id, "Notebook sintético")
    assert (
        users.device_store.list_devices(admin.id, all_accounts=True)[0]["label"]
        == "Notebook sintético"
    )
    assert users.device_store.revoke(tokens.device_id, admin.id)


@pytest.mark.parametrize("action", ["password", "deactivate", "delete"])
def test_account_changes_invalidate_devices_and_unconsumed_pairing_codes(accounts, action):
    users, _, alice, _ = accounts
    token = pair(users, alice)
    code = users.device_store.issue_pairing(alice.id, alice.auth_version, purpose="browser")
    if action == "password":
        users.change_password(alice.id, "synthetic-password", "synthetic-new-password")
    elif action == "deactivate":
        users.update_user(alice.id, is_active=False)
    else:
        users.delete_user(alice.id)
    assert not users.device_store.validate_credential(token, purpose="companion")
    assert not users.device_store.exchange_pairing(code, purpose="browser")


def test_expiration_uses_persistent_wall_clock(accounts):
    users, _, alice, _ = accounts
    now = [1000.0]
    users.device_store.clock = lambda: now[0]
    code = users.device_store.issue_pairing(alice.id, alice.auth_version, purpose="browser", ttl=2)
    now[0] += 3
    assert not users.device_store.exchange_pairing(code, purpose="browser")
    token = pair(users, alice, purpose="browser", session_ttl=5)
    assert users.device_store.validate_credential(token, purpose="browser")
    now[0] += 6
    assert not users.device_store.validate_credential(token, purpose="browser")


def test_bootstrap_device_does_not_become_an_account_after_first_registration(tmp_path):
    users = UserService(tmp_path)
    code = users.device_store.issue_pairing("local", 0, purpose="companion")
    token = users.device_store.exchange_pairing(code, purpose="companion")
    assert users.device_store.validate_credential(token, purpose="companion")
    users.register("admin@synthetic.test", "synthetic-password")
    assert not users.device_store.validate_credential(token, purpose="companion")
    with pytest.raises(PermissionError):
        users.device_store.issue_pairing("local", 0, purpose="companion")


def test_copied_job_context_rechecks_device_before_effect(accounts):
    from core.operation_control import check_control

    users, _, alice, _ = accounts
    tokens = login(users, alice)
    with (
        bind_device_guard(users.device_guard(tokens.access_token)),
        bind_principal(principal_for_user(alice), users.get_user),
    ):
        context = copy_context()
        require_module("inventory")
    users.device_store.revoke(tokens.device_id, alice.id)
    with pytest.raises(PermissionError):
        context.run(require_module, "inventory")
    with pytest.raises(PermissionError):
        context.run(check_control)


@pytest.mark.parametrize("version", [None, True, "1", 2, -1])
def test_legacy_or_unknown_device_version_does_not_gain_runtime_access(accounts, version):
    from core.json_persistence import atomic_write_json, read_json

    users, _, alice, _ = accounts
    tokens = login(users, alice)
    rows = read_json(users._tokens_file, {})
    for row in rows.values():
        if version is None:
            row.pop("device_version", None)
        else:
            row["device_version"] = version
    atomic_write_json(users._tokens_file, rows)
    assert users.validate_token(tokens.access_token) is None
    with pytest.raises(ValueError):
        users.refresh(tokens.refresh_token)


def test_future_registry_schema_does_not_allow_credentials(accounts):
    from core.sqlite_store import connect

    users, _, alice, _ = accounts
    tokens = login(users, alice)
    with connect(users.device_store.path) as connection:
        connection.execute("PRAGMA user_version=2")
    assert users.validate_token(tokens.access_token) is None
