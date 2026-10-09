"""Regressões do estoque: histórico durável, transação, WAL e escritores concorrentes."""

import json
import multiprocessing
import os
import shutil
import sqlite3
import threading

import pytest

from core.inventory import InventoryService
from core.operation_control import OperationCancelled, bind_control
from core.sqlite_store import backup_database, connect


def _concurrent_entries(path, item_id, count):
    service = InventoryService(data_file=path)
    for _ in range(count):
        service.entrada(item_id, 1)


@pytest.fixture
def stock(tmp_path):
    return InventoryService(data_file=tmp_path / "inventory.json")


def test_history_over_200_survives_restart_and_item_deletion(stock):
    item = stock.adicionar_item("Peça sintética", "Teste", 0, 0, 500)
    for _ in range(205):
        stock.entrada(item.id, 1)
    stock.saida(item.id, 2)
    assert stock.remover_item(item.id)
    reopened = InventoryService(data_file=stock.data_file)
    history = reopened.get_movimentacoes(item.id)
    assert len(history) == 206
    assert history[0].quantidade_anterior == 0
    assert history[-1].quantidade_nova == 203
    assert reopened.get_item(item.id) is None


def test_movement_failure_rolls_back_quantity_history_and_notifications(stock):
    item = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    events = []
    stock.add_listener(lambda *args: events.append(args))
    with connect(stock.data_file) as conn:
        conn.execute(
            "CREATE TRIGGER reject_move BEFORE INSERT ON inventory_movements "
            "BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        stock.entrada(item.id, 3)
    assert stock.get_item(item.id).quantidade == 5
    assert stock.get_movimentacoes() == []
    assert events == []
    with connect(stock.data_file) as conn:
        conn.execute("DROP TRIGGER reject_move")
    assert stock.entrada(item.id, 1).quantidade_nova == 6


def test_cancel_before_commit_rolls_back_and_releases_lock(stock, monkeypatch):
    item = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    cancel = threading.Event()
    save = stock._save_unlocked

    def cancelled_save(*args, **kwargs):
        save(*args, **kwargs)
        cancel.set()

    monkeypatch.setattr(stock, "_save_unlocked", cancelled_save)
    with bind_control(cancel.is_set), pytest.raises(OperationCancelled):
        stock.entrada(item.id, 3)
    monkeypatch.setattr(stock, "_save_unlocked", save)
    assert stock.get_item(item.id).quantidade == 5
    assert stock.get_movimentacoes() == []
    assert stock.entrada(item.id, 1).quantidade_nova == 6


def test_wal_update_is_visible_while_main_database_stat_is_unchanged(stock):
    item = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    assert stock.get_item(item.id).quantidade == 5
    writer = InventoryService(data_file=stock.data_file)
    with connect(stock.data_file) as keeper:
        keeper.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        stat = stock._db_path.stat()
        before = (stat.st_mtime_ns, stat.st_size)
        writer.entrada(item.id, 2)
        stat = stock._db_path.stat()
        assert (stat.st_mtime_ns, stat.st_size) == before
        assert stock.get_item(item.id).quantidade == 7


def test_raw_sql_writer_also_invalidates_cache(stock):
    item = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    assert stock.get_item(item.id).quantidade == 5
    with connect(stock.data_file) as conn:
        conn.execute("UPDATE inventory_items SET quantidade = 8 WHERE id = ?", (item.id,))
    assert stock.get_item(item.id).quantidade == 8


def test_atomic_database_replacement_invalidates_equal_revision_cache(stock, tmp_path):
    old = stock.adicionar_item("Antes", "Teste", 5, 1, 20)
    assert stock.get_item(old.id).nome == "Antes"
    replacement = InventoryService(data_file=tmp_path / "replacement.json")
    new = replacement.adicionar_item("Depois", "Teste", 5, 1, 20)
    os.replace(replacement._db_path, stock._db_path)
    assert stock.get_item(old.id) is None
    assert stock.get_item(new.id).nome == "Depois"


def test_mutation_does_not_rewrite_unrelated_rows(stock):
    selected = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    other = stock.adicionar_item("Outra peça", "Teste", 9, 1, 20)
    with connect(stock.data_file) as conn:
        conn.execute(
            "CREATE TRIGGER protect_other_delete BEFORE DELETE ON inventory_items "
            f"WHEN OLD.id = '{other.id}' BEGIN SELECT RAISE(ABORT, 'unrelated deletion'); END"
        )
        conn.execute(
            "CREATE TRIGGER protect_other_update BEFORE UPDATE ON inventory_items "
            f"WHEN OLD.id = '{other.id}' BEGIN SELECT RAISE(ABORT, 'unrelated update'); END"
        )
    assert stock.entrada(selected.id, 2).quantidade_nova == 7
    assert stock.get_item(other.id).quantidade == 9


def test_two_processes_do_not_lose_stock_entries(stock):
    item = stock.adicionar_item("Peça", "Teste", 0, 0, 200)
    context = multiprocessing.get_context("spawn")
    processes = [
        context.Process(target=_concurrent_entries, args=(stock.data_file, item.id, 15))
        for _ in range(2)
    ]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=15)
            assert process.exitcode == 0
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)
    assert stock.get_item(item.id).quantidade == 30
    assert len(stock.get_movimentacoes(item.id)) == 30


def test_legacy_items_are_not_resurrected_after_last_deletion(tmp_path):
    path = tmp_path / "inventory.json"
    legacy = {"items": [{"id": "legacy", "nome": "Peça", "quantidade": 5}], "movimentacoes": []}
    path.write_text(json.dumps(legacy), encoding="utf-8")
    stock = InventoryService(data_file=path)
    assert stock.remover_item("legacy")
    assert InventoryService(data_file=path).get_all_items() == []
    assert json.loads(path.read_text(encoding="utf-8")) == legacy


def test_invalid_legacy_file_is_not_silently_replaced(tmp_path):
    path = tmp_path / "inventory.json"
    path.write_text("not-json", encoding="utf-8")
    stock = InventoryService(data_file=path)
    with pytest.raises(RuntimeError):
        stock.adicionar_item("Peça", "Teste", 1, 0, 20)
    assert path.read_text(encoding="utf-8") == "not-json"
    with connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0] == 0


def test_legacy_migration_rolls_back_partial_import(tmp_path):
    path = tmp_path / "inventory.json"
    original = json.dumps(
        {
            "items": [
                {"id": "valid", "nome": "Peça", "quantidade": 5},
                {"id": "invalid", "quantidade": "invalid-number"},
            ]
        }
    )
    path.write_text(original, encoding="utf-8")
    service = InventoryService(data_file=path)
    with pytest.raises(RuntimeError):
        service.get_all_items()
    with connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM inventory_items").fetchone()[0] == 0
        assert (
            conn.execute("SELECT value FROM inventory_meta WHERE key='legacy_imported'").fetchone()
            is None
        )
    assert path.read_text(encoding="utf-8") == original


def test_backup_restore_retains_balance_and_history(stock, tmp_path):
    item = stock.adicionar_item("Peça", "Teste", 5, 1, 20)
    stock.entrada(item.id, 2)
    backup = backup_database(stock._db_path)
    restored_path = tmp_path / "restored.json"
    shutil.copyfile(backup, restored_path.with_suffix(".db"))
    restored = InventoryService(data_file=restored_path)
    assert restored.get_item(item.id).quantidade == 7
    assert len(restored.get_movimentacoes(item.id)) == 1
