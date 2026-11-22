"""Falhas reais de persistência, cancelamento e processos; nenhum modelo ou envio externo."""

import json
import multiprocessing
import os
import sqlite3
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.business_records import BusinessRecordService
from core.inventory import InventoryService
from core.operation_control import OperationCancelled, bind_control
from core.resource_access import Principal, bind_principal
from core.sqlite_store import connect, db_path_for
from core.transaction_audit import audit_operation, export_events, read_events
from core.users import UserService


def _events(path):
    return read_events(db_path_for(path), data_root=path.parent)


def _stock(tmp_path):
    path = tmp_path / "stock.json"
    return InventoryService(settings=SimpleNamespace(data_dir=tmp_path, inventory_file=path))


def _database(path):
    with connect(path) as connection:
        connection.execute("CREATE TABLE sample (value INTEGER NOT NULL)")


def _process_write(path, crash):
    from core.sqlite_store import connect
    from core.transaction_audit import audit_operation

    with audit_operation("inventory", "synthetic_write"), connect(Path(path)) as connection:
        connection.execute("INSERT INTO sample VALUES (1)")
        if crash == "before":
            os._exit(23)
    if crash == "after":
        os._exit(24)


def _concurrent_writer(path):
    for _ in range(5):
        _process_write(path, None)


def _join(process):
    try:
        process.start()
        process.join(timeout=20)
        assert not process.is_alive()
        return process.exitcode
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)


def test_inventory_deletion_has_durable_revision_without_returned_record(tmp_path):
    service = _stock(tmp_path)
    item = service.adicionar_item("SECRET product", "SECRET category", 2, 0, 10)
    service.entrada(item.id, 1)
    assert service.remover_item(item.id)
    events = _events(service.data_file)
    assert [event["revision"] for event in events] == [1, 2, 3]
    assert events[-1]["operation"] == "remover_item"
    assert all(event["sqlite_changes"] > 0 for event in events)
    assert "SECRET" not in json.dumps(events)
    assert item.id not in json.dumps(events)


def test_read_and_no_change_do_not_create_events(tmp_path):
    service = _stock(tmp_path)
    service.get_all_items()
    assert not service.remover_item("missing")
    assert _events(service.data_file) == []


def test_audit_failure_rolls_back_quantity_history_and_releases_lock(tmp_path, monkeypatch):
    import core.transaction_audit as audit

    service = _stock(tmp_path)
    item = service.adicionar_item("Synthetic", "Test", 2, 0, 10)
    original = audit.append_transaction

    def fail(*args):
        original(*args)
        raise sqlite3.OperationalError("synthetic audit failure")

    monkeypatch.setattr(audit, "append_transaction", fail)
    with pytest.raises(sqlite3.OperationalError):
        service.entrada(item.id, 4)
    assert service.get_item(item.id).quantidade == 2
    assert service.get_movimentacoes() == []
    assert len(_events(service.data_file)) == 1
    monkeypatch.setattr(audit, "append_transaction", original)
    service.entrada(item.id, 1)
    assert [event["revision"] for event in _events(service.data_file)] == [1, 2]


def test_projection_failure_keeps_committed_journal(tmp_path, monkeypatch):
    from core.audit_log import AuditLogger

    def fail(*args, **kwargs):
        raise OSError("synthetic unavailable projection")

    monkeypatch.setattr(AuditLogger, "record_store_write", fail)
    service = _stock(tmp_path)
    item = service.adicionar_item("Synthetic", "Test", 2, 0, 10)
    assert service.get_item(item.id).quantidade == 2
    assert len(_events(service.data_file)) == 1


@pytest.mark.parametrize("operation", ["save", "delete"])
def test_business_failure_keeps_record_and_ledger_consistent(tmp_path, monkeypatch, operation):
    import core.transaction_audit as audit

    service = BusinessRecordService(settings=SimpleNamespace(data_dir=tmp_path))
    record = service.save_record("agenda", "SECRET meeting", {})

    def fail(*args):
        raise sqlite3.OperationalError("synthetic unavailable journal")

    monkeypatch.setattr(audit, "append_transaction", fail)
    with pytest.raises(sqlite3.OperationalError):
        if operation == "save":
            service.save_record("agenda", "changed", {}, record_id=record.id)
        else:
            service.delete(record.id)
    assert service.get(record.id).title == "SECRET meeting"
    assert len(_events(service.data_file)) == 1


def test_business_delete_records_module_and_revision(tmp_path):
    service = BusinessRecordService(settings=SimpleNamespace(data_dir=tmp_path))
    record = service.save_record("customers", "Synthetic", {})
    assert service.delete(record.id)
    event = _events(service.data_file)[-1]
    assert (event["source"], event["operation"], event["revision"]) == ("customers", "delete", 2)


@pytest.mark.parametrize("crash,exit_code,count", [("before", 23, 0), ("after", 24, 1)])
def test_process_crash_cannot_separate_data_and_event(tmp_path, crash, exit_code, count):
    path = tmp_path / "sample.db"
    _database(path)
    process = multiprocessing.get_context("spawn").Process(
        target=_process_write, args=(path, crash)
    )
    assert _join(process) == exit_code
    with connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM sample").fetchone()[0] == count
    assert len(_events(path)) == count


def test_two_processes_get_unique_revisions(tmp_path):
    path = tmp_path / "sample.db"
    _database(path)
    context = multiprocessing.get_context("spawn")
    processes = [context.Process(target=_concurrent_writer, args=(path,)) for _ in range(2)]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=20)
        assert [process.exitcode for process in processes] == [0, 0]
        assert [event["revision"] for event in _events(path)] == list(range(1, 11))
        with connect(path) as connection:
            assert connection.execute("SELECT count(*) FROM sample").fetchone()[0] == 10
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)


def test_explicit_commit_is_audited_once(tmp_path):
    path = tmp_path / "sample.db"
    _database(path)
    with audit_operation("inventory", "write"), connect(path) as connection:
        connection.execute("INSERT INTO sample VALUES (1)")
        connection.commit()
        connection.execute("INSERT INTO sample VALUES (2)")
    assert [event["revision"] for event in _events(path)] == [1, 2]


@pytest.mark.parametrize("escape", ["sql", "script", "cursor_script"])
def test_implicit_or_sql_commit_cannot_bypass_journal(tmp_path, escape):
    path = tmp_path / "sample.db"
    _database(path)
    with (
        pytest.raises((RuntimeError, sqlite3.DatabaseError)),
        audit_operation("inventory", "write"),
        connect(path) as connection,
    ):
        connection.execute("INSERT INTO sample VALUES (1)")
        if escape == "sql":
            connection.execute("COMMIT")
        elif escape == "cursor_script":
            connection.cursor().executescript("INSERT INTO sample VALUES (2);")
        else:
            connection.executescript("INSERT INTO sample VALUES (2);")
    assert _events(path) == []
    with connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM sample").fetchone()[0] == 0


@pytest.mark.parametrize("reason", ["exception", "cancel", "revocation"])
def test_failure_before_commit_keeps_data_and_event_absent(tmp_path, reason):
    path = tmp_path / "sample.db"
    _database(path)
    cancelled = threading.Event()
    identity = [Principal(permissions=(("inventory", ("read", "write")),))]
    with (
        bind_principal(
            identity[0],
            lambda _: SimpleNamespace(
                id=identity[0].id,
                role=SimpleNamespace(value="admin"),
                is_active=True,
                module_permissions={key: list(actions) for key, actions in identity[0].permissions},
                module_permissions_version=1,
            ),
        ),
        bind_control(cancelled.is_set),
        pytest.raises((ValueError, OperationCancelled, PermissionError)),
        audit_operation("inventory", "write"),
        connect(path) as connection,
    ):
        connection.execute("INSERT INTO sample VALUES (1)")
        if reason == "exception":
            raise ValueError("synthetic failure")
        if reason == "cancel":
            cancelled.set()
        else:
            identity[0] = Principal(permissions=(("inventory", ("read",)),))
    assert _events(path) == []


def test_account_state_and_event_rollback_together(tmp_path, monkeypatch):
    import core.users as users

    service = UserService(tmp_path)
    account = service.register("SECRET@synthetic.test", "synthetic-password")
    path = service._users_file(account.id)
    original = path.read_bytes()

    def fail(*args, **kwargs):
        raise OSError("synthetic atomic write failure")

    monkeypatch.setattr(users, "atomic_write_json", fail)
    with pytest.raises(OSError):
        service.update_user(account.id, module_permissions={"inventory": []})
    assert path.read_bytes() == original
    assert (
        service.get_user(account.id).module_permissions
        == json.loads(original)["module_permissions"]
    )
    events = read_events(path, data_root=tmp_path)
    assert len(events) == 1 and "SECRET" not in json.dumps(events)
    assert "_audit" not in account.to_public_dict()


def test_deleted_account_keeps_only_metadata_and_cannot_be_resurrected(tmp_path):
    service = UserService(tmp_path)
    account = service.register("SECRET@synthetic.test", "synthetic-password")
    stale = UserService(tmp_path)
    assert service.delete_user(account.id)
    raw = json.loads(service._users_file(account.id).read_text())
    assert set(raw) == {"id", "_deleted", "_audit"}
    assert raw["_audit"]["events"][-1]["operation"] == "delete_user"
    assert UserService(tmp_path).get_user(account.id) is None
    with pytest.raises(ValueError, match="removida"):
        stale.update_sidebar_preferences(account.id, {"sidebar_visible": {}})
    with pytest.raises(ValueError):
        service.register("other@synthetic.test", "synthetic-password")


def test_password_revocation_survives_token_cleanup_failure(tmp_path, monkeypatch):
    service = UserService(tmp_path)
    account = service.register("synthetic@test.local", "synthetic-password")
    tokens = service.authenticate(account.email, "synthetic-password")
    other = UserService(tmp_path)

    def fail():
        raise OSError("synthetic token cleanup failure")

    monkeypatch.setattr(service, "_save_tokens", fail)
    service.change_password(account.id, "synthetic-password", "new-synthetic-password")
    assert other.validate_token(tokens.access_token) is None
    with pytest.raises(ValueError, match="invalido"):
        other.refresh(tokens.refresh_token)
    assert other.authenticate(account.email, "new-synthetic-password").access_token
    ledger = read_events(service._users_file(account.id), data_root=tmp_path)
    assert any(event["operation"] == "change_password" for event in ledger)


def test_reactivation_does_not_revalidate_old_session(tmp_path):
    service = UserService(tmp_path)
    account = service.register("synthetic@test.local", "synthetic-password")
    token = service.authenticate(account.email, "synthetic-password").access_token
    service.update_user(account.id, is_active=False)
    service.update_user(account.id, is_active=True)
    assert UserService(tmp_path).validate_token(token) is None


def test_export_is_paginated_private_and_never_overwrites(tmp_path):
    path = tmp_path / "sample.db"
    _database(path)
    for _ in range(3):
        _process_write(path, None)
    destination = tmp_path / "page.json"
    result = export_events(path, destination, data_root=tmp_path, after=1, limit=1)
    assert result["count"] == 1 and result["last_revision"] == 2
    assert json.loads(destination.read_text())["events"][0]["revision"] == 2
    with pytest.raises(FileExistsError):
        export_events(path, destination, data_root=tmp_path)
    assert len(_events(path)) == 3
    with pytest.raises(ValueError):
        read_events(path, data_root=tmp_path, limit=10001)
    with bind_principal(Principal(id="viewer", role="viewer")), pytest.raises(PermissionError):
        read_events(path, data_root=tmp_path)


def test_memory_cache_matches_database_after_failed_audit(tmp_path, monkeypatch):
    import core.transaction_audit as audit
    from core.memory import MemoryService
    from core.settings import Settings

    settings = Settings(
        base_dir=tmp_path, data_dir=tmp_path, memorias_file=tmp_path / "memory.json"
    )
    service = MemoryService(settings)
    service.add("Synthetic saved fact")
    previous = service.get_all()

    def fail(*args):
        raise sqlite3.OperationalError("synthetic failure")

    monkeypatch.setattr(audit, "append_transaction", fail)
    with pytest.raises(sqlite3.OperationalError):
        service.clear()
    assert service.get_all() == previous
    assert MemoryService(settings).get_all() == previous
    assert len(_events(settings.memorias_file)) == 1


def test_generated_report_needs_only_its_source_grant(tmp_path):
    from core.module_access import MODULE_ACCESS_NAMES, decide_module_access, parse_module_access
    from core.module_access_context import bind_module_access

    service = BusinessRecordService(settings=SimpleNamespace(data_dir=tmp_path))
    decision = decide_module_access(
        parse_module_access("Acesse estoque e gere um relatório"),
        permitted_modules=MODULE_ACCESS_NAMES.keys(),
        scope="synthetic",
    )
    with bind_module_access(decision):
        service.save_generated_report("Synthetic", {"fonte_dados": "Estoque"})
    assert _events(service.data_file)[-1]["source"] == "reports"


def test_corrupt_account_ledger_refuses_write_without_erasing_previous_data(tmp_path):
    from core.json_persistence import atomic_write_json

    service = UserService(tmp_path)
    account = service.register("synthetic@test.local", "synthetic-password")
    path = service._users_file(account.id)
    raw = json.loads(path.read_text())
    raw["_audit"]["revision"] = 999
    atomic_write_json(path, raw)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="auditoria"):
        service.change_password(account.id, "synthetic-password", "new-synthetic-password")
    assert path.read_bytes() == before


@pytest.mark.parametrize("escape", ["savepoint", "isolation_level", "autocommit"])
def test_other_implicit_commits_cannot_bypass_audit(tmp_path, escape):
    path = tmp_path / "sample.db"
    _database(path)
    with (
        pytest.raises((RuntimeError, sqlite3.DatabaseError)),
        audit_operation("inventory", "write"),
        connect(path) as connection,
    ):
        if escape == "savepoint":
            connection.execute("SAVEPOINT outermost")
            connection.execute("INSERT INTO sample VALUES (1)")
            connection.execute("RELEASE outermost")
        elif escape == "isolation_level":
            connection.isolation_level = None
        else:
            connection.autocommit = True
    assert _events(path) == []


def test_projection_rotation_preserves_history_and_supports_existing_logger(tmp_path):
    from core.audit_log import AuditLogger
    from core.store_audit import rotate_projection

    path, archive = tmp_path / "audit.log", tmp_path / "archive/first.log"
    logger = AuditLogger(path)
    logger.record_store_write(
        actor="local", source="inventory", operation="save", outcome="returned"
    )
    original = path.read_bytes()
    result = rotate_projection(path, archive, data_root=tmp_path)
    assert archive.read_bytes() == original and result["bytes"] == len(original)
    assert path.read_bytes() == b""
    logger.record_store_write(
        actor="local", source="inventory", operation="delete", outcome="returned"
    )
    assert json.loads(path.read_text())["operation"] == "delete"
    with pytest.raises(FileExistsError):
        rotate_projection(path, archive, data_root=tmp_path)


@pytest.mark.parametrize("failure", ["privacy", "after_archive"])
def test_failed_rotation_never_loses_original_log(tmp_path, monkeypatch, failure):
    import core.store_audit as audit

    path, archive = tmp_path / "audit.log", tmp_path / "archive.log"
    path.write_bytes(b"synthetic historical evidence\n")
    original = path.read_bytes()
    replace = audit.os.replace

    def fail_replace(source, destination):
        if Path(destination) == path:
            raise OSError("synthetic interrupted rotation")
        replace(source, destination)

    if failure == "privacy":
        monkeypatch.setattr(audit, "restrict_private_file", lambda _: False)
    else:
        monkeypatch.setattr(audit.os, "replace", fail_replace)
    with pytest.raises(OSError):
        audit.rotate_projection(path, archive, data_root=tmp_path)
    assert path.read_bytes() == original
    if archive.exists():
        assert archive.read_bytes() == original


def test_rotation_cannot_target_business_data(tmp_path):
    from core.store_audit import rotate_projection

    with pytest.raises(ValueError):
        rotate_projection(
            tmp_path / "users/account.json", tmp_path / "archive.log", data_root=tmp_path
        )


def test_binding_audit_invalidates_previously_allowed_commit_statement(tmp_path):
    from core.transaction_audit import current_operation

    path = tmp_path / "sample.db"
    _database(path)
    with pytest.raises(sqlite3.DatabaseError), connect(path) as connection:
        connection.execute("BEGIN")
        connection.execute("COMMIT")
        with audit_operation("inventory", "write"):
            connection.set_audit_operation(current_operation())
        connection.execute("INSERT INTO sample VALUES (1)")
        connection.execute("COMMIT")
    with connect(path) as connection:
        assert connection.execute("SELECT count(*) FROM sample").fetchone()[0] == 0
