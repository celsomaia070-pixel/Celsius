"""Offline privacy upgrade preserves legacy rows and fails without partial schema."""

import sqlite3

import pytest

from core.memory_scope_migration import apply_migration, plan_migration
from core.sqlite_store import _MIGRATION_STEPS, connect, init_schema


@pytest.fixture
def legacy(tmp_path):
    memory_file = tmp_path / "memory.json"
    with sqlite3.connect(memory_file.with_suffix(".db")) as connection:
        for version, script in _MIGRATION_STEPS:
            if version <= 4:
                connection.executescript(script)
        connection.execute("PRAGMA user_version=4")
        connection.execute(
            "INSERT INTO memories(texto, origem, conversation_id) VALUES (?, ?, ?)",
            ("Synthetic private legacy", "conversa", "unknown-owner"),
        )
    return memory_file


def test_plan_is_read_only_and_contains_no_text_or_inferred_owner(legacy):
    before = legacy.with_suffix(".db").read_bytes()
    plan = plan_migration(legacy)
    assert plan["memory_rows"] == plan["unassigned_rows"] == 1
    assert "Synthetic" not in str(plan)
    assert legacy.with_suffix(".db").read_bytes() == before


def test_offline_upgrade_requires_stop_and_fresh_digest(legacy, tmp_path):
    plan = plan_migration(legacy)
    with pytest.raises(ValueError):
        apply_migration(
            legacy, data_dir=tmp_path, expected_digest=plan["plan_digest"], writers_stopped=False
        )
    with sqlite3.connect(legacy.with_suffix(".db")) as connection:
        connection.execute("UPDATE memories SET texto='Synthetic changed'")
    with pytest.raises(ValueError):
        apply_migration(
            legacy, data_dir=tmp_path, expected_digest=plan["plan_digest"], writers_stopped=True
        )
    assert not list((tmp_path / "privacy_scope_backups").glob("*.db"))


def test_upgrade_is_repeatable_and_preserves_unassigned_rows_and_backup(legacy, tmp_path):
    result = apply_migration(
        legacy,
        data_dir=tmp_path,
        expected_digest=plan_migration(legacy)["plan_digest"],
        writers_stopped=True,
    )
    assert result["state"] == "applied" and result["private_database_backup_created"]
    backups = list((tmp_path / "privacy_scope_backups").glob("*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 4
        assert (
            connection.execute("SELECT texto FROM memories").fetchone()[0]
            == "Synthetic private legacy"
        )
    with connect(legacy) as connection:
        row = connection.execute(
            "SELECT texto, origem, conversation_id, scope_version, scope, owner_id FROM memories"
        ).fetchone()
        assert tuple(row) == (
            "Synthetic private legacy",
            "conversa",
            "unknown-owner",
            0,
            "legacy",
            "",
        )
    repeated = apply_migration(
        legacy,
        data_dir=tmp_path,
        expected_digest=plan_migration(legacy)["plan_digest"],
        writers_stopped=True,
    )
    assert repeated["state"] == "already_current"
    assert len(list((tmp_path / "privacy_scope_backups").glob("*.db"))) == 1


def test_backup_failure_does_not_change_schema(legacy, tmp_path, monkeypatch):
    import core.memory_scope_migration as migration

    def fail(*args, **kwargs):
        raise OSError("Synthetic backup failure")

    monkeypatch.setattr(migration, "copy_database", fail)
    with pytest.raises(OSError):
        apply_migration(
            legacy,
            data_dir=tmp_path,
            expected_digest=plan_migration(legacy)["plan_digest"],
            writers_stopped=True,
        )
    assert plan_migration(legacy)["current_schema"] == 4


def test_failed_schema_migration_rolls_back_columns_and_version(legacy, monkeypatch):
    import core.sqlite_store as store

    steps = list(store._MIGRATION_STEPS)
    steps[-1] = (5, steps[-1][1] + "ALTER TABLE memories ADD COLUMN owner_id TEXT;")
    monkeypatch.setattr(store, "_MIGRATION_STEPS", tuple(steps))
    with pytest.raises(sqlite3.OperationalError), connect(legacy) as connection:
        init_schema(connection)
    with sqlite3.connect(legacy.with_suffix(".db")) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 4
        assert "scope_version" not in {
            row[1] for row in connection.execute("PRAGMA table_info(memories)")
        }
        assert (
            connection.execute("SELECT texto FROM memories").fetchone()[0]
            == "Synthetic private legacy"
        )
