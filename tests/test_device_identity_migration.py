import pytest

from core.device_identity_migration import apply_migration, plan_migration
from core.json_persistence import atomic_write_json, read_json
from core.users import UserService


@pytest.fixture
def legacy(tmp_path):
    service = UserService(tmp_path)
    user = service.register("owner@synthetic.test", "synthetic-password")
    tokens = service.authenticate(user.email, "synthetic-password")
    records = read_json(service._tokens_file, {})
    for record in records.values():
        record.pop("device_version", None)
    atomic_write_json(service._tokens_file, records)
    return service, user, tokens


def test_dry_run_is_read_only_and_does_not_expose_credentials(legacy):
    users, _, tokens = legacy
    original = users._tokens_file.read_bytes()
    plan = plan_migration(users._data_dir)
    assert plan["eligible_legacy_sessions"] == 1
    assert users._tokens_file.read_bytes() == original
    assert tokens.access_token not in str(plan) and tokens.refresh_token not in str(plan)


def test_verified_legacy_session_remains_valid_after_enrollment(legacy):
    users, user, tokens = legacy
    users.device_store.path.unlink()
    profile = users._users_file(user.id).read_bytes()
    plan = plan_migration(users._data_dir)
    result = apply_migration(
        users._data_dir, expected_digest=plan["plan_digest"], writers_stopped=True
    )
    assert result["migrated_sessions"] == 1
    fresh = UserService(users._data_dir)
    assert fresh.validate_token(tokens.access_token).id == user.id
    assert fresh.refresh(tokens.refresh_token).device_id == tokens.device_id
    assert users._users_file(user.id).read_bytes() == profile
    repeated = plan_migration(users._data_dir)
    assert (
        apply_migration(
            users._data_dir, expected_digest=repeated["plan_digest"], writers_stopped=True
        )["state"]
        == "already_current"
    )


def test_revoked_device_is_never_reenrolled_from_old_writer_records(legacy):
    users, user, tokens = legacy
    users.device_store.revoke(tokens.device_id, user.id)
    plan = plan_migration(users._data_dir)
    assert plan["eligible_legacy_sessions"] == 0 and plan["requiring_login"] == 1
    apply_migration(users._data_dir, expected_digest=plan["plan_digest"], writers_stopped=True)
    assert UserService(users._data_dir).validate_token(tokens.access_token) is None


def test_stop_and_fresh_inventory_are_required(legacy):
    users, _, _ = legacy
    plan = plan_migration(users._data_dir)
    with pytest.raises(ValueError):
        apply_migration(users._data_dir, expected_digest=plan["plan_digest"], writers_stopped=False)
    records = read_json(users._tokens_file, {})
    records.pop(next(iter(records)))
    atomic_write_json(users._tokens_file, records)
    with pytest.raises(ValueError):
        apply_migration(users._data_dir, expected_digest=plan["plan_digest"], writers_stopped=True)


def test_unknown_device_without_verified_session_is_not_assigned(legacy):
    users, _, _ = legacy
    records = read_json(users._tokens_file, {})
    for record in records.values():
        record.pop("session_id", None)
    atomic_write_json(users._tokens_file, records)
    plan = plan_migration(users._data_dir)
    assert plan["eligible_legacy_sessions"] == 0


def test_backup_failure_preserves_legacy_tokens(legacy, monkeypatch):
    import core.device_identity_migration as migration

    users, _, _ = legacy
    original = users._tokens_file.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("Synthetic backup failure")

    monkeypatch.setattr(migration, "copy_database", fail)
    with pytest.raises(OSError):
        apply_migration(
            users._data_dir,
            expected_digest=plan_migration(users._data_dir)["plan_digest"],
            writers_stopped=True,
        )
    assert users._tokens_file.read_bytes() == original
