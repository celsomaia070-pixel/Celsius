"""E1.2: dados sintéticos, falhas de gravação, migração e recuperação real de arquivos."""

import json
import multiprocessing
import os
import shutil
import sqlite3
import threading
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.conversations import ConversationManager, ConversationVersion
from core.json_persistence import atomic_write_json
from core.operation_control import OperationCancelled, bind_control
from core.sqlite_store import backup_database, connect, db_path_for
from core.suppliers import SupplierService


def _supplier_writer(path, barrier, prefix):
    service = SupplierService(data_file=path)
    barrier.wait(timeout=15)
    for number in range(10):
        service.add(f"{prefix}-{number}")


def _conversation_writer(directory, conversation_id, barrier, prefix):
    manager = ConversationManager(base_dir=directory)
    barrier.wait(timeout=15)
    for number in range(6):
        manager.add_message(conversation_id, "user", f"{prefix}-{number}")


def _interrupt_json_write(path):
    import core.json_persistence as persistence

    def stop_before_replace(*_args):
        os._exit(23)

    persistence.os.replace = stop_before_replace
    persistence.atomic_write_json(path, {"title": "Incomplete write"})


def _run_writers(target, args):
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    processes = [context.Process(target=target, args=(*args, barrier, str(i))) for i in range(2)]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=25)
        assert [process.exitcode for process in processes] == [0, 0]
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)


def test_suppliers_import_once_preserves_original_and_all_fields(tmp_path):
    path = tmp_path / "suppliers.json"
    original = json.dumps(
        {
            "suppliers": [
                {
                    "id": "s1",
                    "nome": "Sintético",
                    "produtos": "Papel",
                    "created_at": "01/01/2026",
                    "status": "Preferencial",
                }
            ]
        }
    ).encode()
    path.write_bytes(original)
    service = SupplierService(data_file=path)
    supplier = service.get("s1")
    assert supplier.produtos == "Papel"
    assert supplier.created_at == "01/01/2026"
    assert supplier.status == "Preferencial"
    assert service.delete("s1")
    assert SupplierService(data_file=path).list_all() == []
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "bad",
    [
        "not-json",
        "[]",
        '{"suppliers":{}}',
        '{"suppliers":[{"id":"good","nome":"Kept"},{}]}',
        '{"suppliers":[{"id":"bad","nome":7}]}',
    ],
)
def test_bad_supplier_migration_rolls_back_schema_and_preserves_json(tmp_path, bad):
    path = tmp_path / "suppliers.json"
    path.write_text(bad, encoding="utf-8")
    with pytest.raises(ValueError):
        SupplierService(data_file=path)
    assert path.read_text(encoding="utf-8") == bad
    with connect(path) as connection:
        assert not connection.execute(
            "SELECT name FROM sqlite_master WHERE name LIKE 'suppliers%'"
        ).fetchall()


def test_supplier_failure_is_reported_without_changing_other_rows(tmp_path):
    service = SupplierService(data_file=tmp_path / "suppliers.json")
    supplier = service.add("Kept")
    with connect(service.data_file) as connection:
        connection.execute(
            "CREATE TRIGGER reject_update BEFORE UPDATE ON suppliers "
            "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        service.update(supplier.id, "Must not survive")
    assert service.get(supplier.id).nome == "Kept"
    assert service.add("Other").nome == "Other"


def test_supplier_cancel_rolls_back_and_releases_resources(tmp_path, monkeypatch):
    service = SupplierService(data_file=tmp_path / "suppliers.json")
    cancel = threading.Event()
    insert = service._insert

    def cancel_after_insert(connection, supplier):
        insert(connection, supplier)
        cancel.set()

    monkeypatch.setattr(service, "_insert", cancel_after_insert)
    with bind_control(cancel.is_set), pytest.raises(OperationCancelled):
        service.add("Cancelled")
    assert service.list_all() == []
    monkeypatch.setattr(service, "_insert", insert)
    assert service.add("After cancellation").nome == "After cancellation"


def test_supplier_instances_observe_wal_and_return_detached_values(tmp_path):
    path = tmp_path / "suppliers.json"
    first, second = SupplierService(data_file=path), SupplierService(data_file=path)
    supplier = first.add("First")
    second.add("Second")
    first.update(supplier.id, "Updated")
    detached = second.get(supplier.id)
    assert detached.nome == "Updated"
    detached.nome = "Only in memory"
    assert first.get(supplier.id).nome == "Updated"
    assert len(first.list_all()) == 2


def test_two_supplier_processes_do_not_lose_writes(tmp_path):
    path = tmp_path / "suppliers.json"
    _run_writers(_supplier_writer, (path,))
    assert len(SupplierService(data_file=path).list_all()) == 20


def test_supplier_backup_restore_preserves_identity_and_fields(tmp_path):
    source = tmp_path / "source" / "suppliers.json"
    source.parent.mkdir()
    source.write_text('{"suppliers":[{"id":"s1","nome":"Kept","documento":"synthetic"}]}')
    service = SupplierService(data_file=source)
    service.add("New", prazo_pagamento="30 dias")
    records_path = source.parent / "business_records.json"
    records = BusinessRecordService(data_file=records_path)
    linked = records.save_record("quotes", "Synthetic relationship", {"fornecedor_id": "s1"})
    backup = backup_database(db_path_for(source))
    records_backup = backup_database(db_path_for(records_path))
    restored = tmp_path / "restore" / "suppliers.json"
    restored.parent.mkdir()
    shutil.copy2(source, restored)
    shutil.copy2(backup, db_path_for(restored))
    restored_records_path = restored.parent / "business_records.json"
    shutil.copy2(records_backup, db_path_for(restored_records_path))
    reopened = SupplierService(data_file=restored)
    reopened_records = BusinessRecordService(data_file=restored_records_path)
    assert reopened.get(reopened_records.get(linked.id).fields["fornecedor_id"]).id == "s1"
    assert [item.to_dict() for item in reopened.list_all()] == [
        item.to_dict() for item in service.list_all()
    ]
    with connect(restored) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_backup_retention_is_per_database_and_names_do_not_collide(tmp_path):
    sources = [tmp_path / f"{name}.json" for name in ("suppliers", "business_records")]
    for source in sources:
        with connect(source) as connection:
            connection.execute("CREATE TABLE synthetic (value TEXT)")
            connection.execute("INSERT INTO synthetic VALUES ('Kept')")
    first = backup_database(db_path_for(sources[0]), keep=2)
    second = backup_database(db_path_for(sources[0]), keep=2)
    assert first != second and first.exists() and second.exists()
    for _ in range(3):
        backup_database(db_path_for(sources[1]), keep=1)
    assert first.exists() and second.exists()
    assert len(list((tmp_path / "backups").glob("business_records-*.db"))) == 1


def test_failed_database_backup_does_not_prune_or_expose_partial_file(tmp_path, monkeypatch):
    source = tmp_path / "suppliers.json"
    service = SupplierService(data_file=source)
    service.add("Kept")
    first = backup_database(db_path_for(source), keep=1)

    def fail(*_args):
        raise OSError("synthetic disk failure")

    with monkeypatch.context() as patch:
        patch.setattr("core.sqlite_store.os.replace", fail)
        with pytest.raises(OSError):
            backup_database(db_path_for(source), keep=1)
    assert first.exists()
    assert len(list(first.parent.glob("*.db"))) == 1
    assert not list(first.parent.glob("*.tmp"))
    assert service.list_all()[0].nome == "Kept"


def test_shutdown_registers_supplier_and_business_backups(tmp_path, monkeypatch):
    import core.app_context as runtime
    from core.settings import Settings

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    SupplierService(settings=settings).add("Kept")
    BusinessRecordService(settings=settings).save_record("customers", "Kept", {})
    monkeypatch.setattr(runtime, "_SKIP_BACKUP_UNDER_PYTEST", False)
    runtime.CelsiusAppContext(settings=settings)._backup_databases()
    assert len(list((settings.data_dir / "backups").glob("suppliers-*.db"))) == 1
    assert len(list((settings.data_dir / "backups").glob("business_records-*.db"))) == 1


def test_web_reports_legacy_conflict_without_private_content(tmp_path):
    from fastapi.testclient import TestClient

    from core.relationships import RelationshipService
    from core.settings import Settings
    from core.web_api import create_app

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "synthetic-token"
    suppliers = SupplierService(settings=settings)
    records = BusinessRecordService(settings=settings)
    relationships = RelationshipService(
        settings=settings, record_service=records, supplier_service=suppliers
    )
    app = create_app(settings=settings, relationship_service=relationships)
    suppliers.data_file.write_text("PRIVATE synthetic change")
    with TestClient(app) as client:
        response = client.get(
            "/api/v1/suppliers", headers={"Authorization": "Bearer synthetic-token"}
        )
    assert response.status_code == 409
    assert response.json()["code"] == "legacy_storage_conflict"
    assert "legado mudou" in response.json()["error"]
    assert "PRIVATE" not in response.text


@pytest.mark.parametrize("kind", ["suppliers", "business_records"])
def test_changed_legacy_blocks_reads_writes_and_reopening_without_overwriting(tmp_path, kind):
    path = tmp_path / f"{kind}.json"
    if kind == "suppliers":
        service = SupplierService(data_file=path)
        saved = service.add("Kept")
        operations = (
            service.list_all,
            lambda: service.add("Forbidden"),
            lambda: SupplierService(data_file=path),
        )
    else:
        service = BusinessRecordService(data_file=path)
        saved = service.save_record("customers", "Kept", {})
        operations = (
            lambda: service.get(saved.id),
            lambda: service.delete(saved.id),
            lambda: BusinessRecordService(data_file=path),
        )
    path.write_text("PRIVATE synthetic legacy change", encoding="utf-8")
    for operation in operations:
        with pytest.raises(RuntimeError, match="legado.*mudou") as caught:
            operation()
        assert "PRIVATE" not in str(caught.value)
    with connect(path) as connection:
        assert connection.execute(f"SELECT id FROM {kind}").fetchall()[0][0] == saved.id
        assert connection.execute(f"SELECT COUNT(*) FROM {kind}").fetchone()[0] == 1
    assert path.read_text(encoding="utf-8") == "PRIVATE synthetic legacy change"


def test_backup_rotation_is_numeric_and_ignores_unrelated_files(tmp_path):
    tracker = ConversationVersion("synthetic", tmp_path)
    unexpected = tracker.version_dir / "v-not-a-version.json"
    unexpected.write_text("Preserve")
    for version in range(1, 13):
        tracker.save_backup({"id": "synthetic", "version": version}, version)
    assert tracker.version_history() == [8, 9, 10, 11, 12]
    assert tracker.latest_version() == 12
    assert tracker.load_version(12)["version"] == 12
    assert unexpected.read_text() == "Preserve"


@pytest.mark.parametrize("failure", ["fsync", "replace"])
def test_backup_failure_preserves_previous_backup_and_releases_lock(tmp_path, monkeypatch, failure):
    tracker = ConversationVersion("synthetic", tmp_path)
    path = tracker.save_backup({"title": "Kept"}, 1)
    original = path.read_bytes()
    with monkeypatch.context() as patch:

        def fail(*_args):
            raise OSError("synthetic write failure")

        patch.setattr(f"core.json_persistence.os.{failure}", fail)
        with pytest.raises(OSError):
            tracker.save_backup({"title": "Lost"}, 1)
    assert path.read_bytes() == original
    assert not list(tracker.version_dir.glob("*.tmp"))
    assert tracker.save_backup({"title": "After failure"}, 2).is_file()


def test_interrupted_process_keeps_last_committed_json(tmp_path):
    path = tmp_path / "backup.json"
    atomic_write_json(path, {"title": "Kept"})
    context = multiprocessing.get_context("spawn")
    process = context.Process(target=_interrupt_json_write, args=(path,))
    process.start()
    try:
        process.join(timeout=15)
        assert process.exitcode == 23
        assert json.loads(path.read_text())["title"] == "Kept"
        atomic_write_json(path, {"title": "Recovered"})
        assert json.loads(path.read_text())["title"] == "Recovered"
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)


def test_private_permissions_are_applied_before_content_and_replace(tmp_path, monkeypatch):
    observed = []

    def restrict(path):
        observed.append((Path(path).suffix, Path(path).stat().st_size))
        return True

    monkeypatch.setattr("core.json_persistence.restrict_private_file", restrict)
    path = tmp_path / "backup.json"
    atomic_write_json(path, {"title": "Private synthetic title"})
    assert observed == [(".tmp", 0)]
    assert json.loads(path.read_text())["title"] == "Private synthetic title"


def test_main_write_failure_keeps_old_versions_and_does_not_reuse_failed_version(
    tmp_path, monkeypatch
):
    manager = ConversationManager(base_dir=tmp_path)
    conversation = manager.create()
    for _ in range(4):
        conversation = manager.save(conversation)
    with monkeypatch.context() as patch:

        def fail(*_args):
            raise OSError("synthetic failure")

        patch.setattr(manager, "_write", fail)
        with pytest.raises(OSError):
            manager.save(conversation)
    assert manager.load(conversation["id"])["version"] == 5
    assert manager.load_version(conversation["id"], 1) is not None
    assert manager.save(conversation)["version"] == 7
    assert manager.get_version_history(conversation["id"]) == [3, 4, 5, 6, 7]


def test_two_conversation_processes_preserve_messages_and_versions(tmp_path):
    manager = ConversationManager(base_dir=tmp_path)
    conversation = manager.create()
    _run_writers(_conversation_writer, (tmp_path, conversation["id"]))
    reloaded = manager.load(conversation["id"])
    assert len(reloaded["messages"]) == 12
    assert reloaded["version"] == 13
    assert manager.get_version_history(conversation["id"]) == [9, 10, 11, 12, 13]


def test_conversation_backup_restores_in_isolated_directory(tmp_path):
    original = ConversationManager(base_dir=tmp_path / "source")
    conversation = original.create(title="Synthetic title")
    original.add_message(conversation["id"], "user", "Synthetic question")
    original.add_message(conversation["id"], "assistant", "Synthetic answer")
    snapshot = original.load_version(conversation["id"], 3)
    restored = ConversationManager(base_dir=tmp_path / "restored")
    restored.save(snapshot)
    reloaded = restored.load(conversation["id"])
    assert reloaded["id"] == conversation["id"]
    assert reloaded["messages"] == snapshot["messages"]
    assert reloaded["title"] == snapshot["title"]


@pytest.mark.parametrize("conversation_id", ["../escape", "..", "a/b", "C:\\outside"])
def test_backup_and_manager_reject_path_traversal(tmp_path, conversation_id):
    with pytest.raises(ValueError):
        ConversationVersion(conversation_id, tmp_path)
    manager = ConversationManager(base_dir=tmp_path)
    with pytest.raises(ValueError):
        manager.load(conversation_id)


def test_corrupted_backup_is_not_reported_as_restored(tmp_path):
    tracker = ConversationVersion("synthetic", tmp_path)
    path = tracker.save_backup({"title": "Kept"}, 1)
    path.write_text("Broken JSON")
    with pytest.raises(ValueError):
        tracker.load_version(1)
    assert path.read_text() == "Broken JSON"
