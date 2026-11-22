"""Paginação Qt: interface livre, última busca, escopo e criação sem sobrescrita."""

import json
import threading
from time import monotonic, sleep
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QTimer

from core.business_records import BusinessRecordService
from core.operation_control import check_control
from core.module_access_context import bind_module_access, preflight_access
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.sqlite_store import connect
from core.suppliers import SupplierService
from ui.dialogs import FornecedoresDialog, ModuloRegistrosDialog
from workers.page_query import PageQuery


def close_query(query, qtbot):
    query.close()
    if query._thread:
        qtbot.waitUntil(lambda: not query._thread.is_alive(), timeout=2000)


def test_worker_preserves_creator_identity_for_later_qt_requests(qapp, qtbot):
    principal = Principal(
        id="synthetic-reader", role="viewer", permissions=(("customers", ("read",)),)
    )
    from core.resource_access import current_principal

    with bind_principal(principal):
        query = PageQuery("customers")
    results = []
    query.ready.connect(results.append)
    try:
        query.request(lambda: current_principal().id)
        qtbot.waitUntil(lambda: bool(results))
        query.request(lambda: current_principal().id)
        qtbot.waitUntil(lambda: len(results) == 2)
        assert results == [principal.id, principal.id]
    finally:
        close_query(query, qtbot)


def test_worker_keeps_only_latest_pending_request_and_qt_continues(qapp, qtbot):
    query = PageQuery("customers")
    entered = threading.Event()
    release = threading.Event()
    results, calls, ticks = [], [], []
    timer = QTimer()
    timer.setInterval(5)
    timer.timeout.connect(lambda: ticks.append(1))
    timer.start()
    query.ready.connect(results.append)

    def blocked():
        entered.set()
        while not release.wait(0.01):
            check_control()
        return "old"

    try:
        query.request(blocked)
        qtbot.waitUntil(entered.is_set)
        qtbot.waitUntil(lambda: len(ticks) >= 3)
        for i in range(20):
            query.request(lambda i=i: calls.append(i) or i)
        release.set()
        qtbot.waitUntil(lambda: bool(results))
        assert results == [19] and calls == [19]
    finally:
        release.set()
        timer.stop()
        close_query(query, qtbot)


def test_access_revoked_before_queued_delivery_hides_result(qapp, qtbot, monkeypatch):
    user = SimpleNamespace(
        id="reader",
        is_active=True,
        role=SimpleNamespace(value="viewer"),
        module_permissions={"customers": ["read"]},
        module_permissions_version=1,
    )
    with bind_principal(Principal(id=user.id, role="viewer"), lambda _id: user):
        query = PageQuery("customers")
    queued = threading.Event()
    original = query._send
    monkeypatch.setattr(query, "_send", lambda *args: (original(*args), queued.set()))
    results, errors = [], []
    query.ready.connect(results.append)
    query.error.connect(errors.append)
    try:
        query.request(lambda: "private-payload")
        assert queued.wait(2)
        user.module_permissions = {"customers": []}
        qtbot.waitUntil(lambda: bool(errors))
        assert not results and errors == ["Acesso a este módulo não autorizado."]
    finally:
        close_query(query, qtbot)


def test_failure_has_no_sensitive_content_and_next_request_recovers(qapp, qtbot, caplog):
    query = PageQuery("customers")
    results, errors = [], []
    query.ready.connect(results.append)
    query.error.connect(errors.append)

    def fail():
        raise ValueError("private-document-and-password")

    try:
        query.request(fail)
        qtbot.waitUntil(lambda: bool(errors))
        assert "private-document" not in errors[0] and "private-document" not in caplog.text
        query.request(lambda: "recovered")
        qtbot.waitUntil(lambda: bool(results))
        assert results == ["recovered"]
    finally:
        close_query(query, qtbot)


def test_worker_does_not_query_module_outside_current_grant(qapp, qtbot, tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path)
    settings.agent.explicit_module_access = True
    decision = preflight_access("Acesse estoque e liste tudo", settings=settings, scope="test")
    with bind_module_access(decision):
        query = PageQuery("customers")
    errors = []
    query.error.connect(errors.append)
    read = Mock(side_effect=AssertionError("ungranted source"))
    try:
        query.request(read)
        qtbot.waitUntil(lambda: bool(errors))
        read.assert_not_called()
    finally:
        close_query(query, qtbot)


def test_expired_request_does_not_start_read(qapp, qtbot, monkeypatch):
    import workers.page_query as page_worker

    query = PageQuery("customers")
    errors = []
    query.error.connect(errors.append)
    read = Mock(side_effect=AssertionError("expired read"))
    monkeypatch.setattr(page_worker, "monotonic", lambda: monotonic() - 31)
    try:
        query.request(read)
        qtbot.waitUntil(lambda: bool(errors))
        read.assert_not_called()
        assert errors == ["A leitura excedeu o limite de tempo. Tente novamente."]
    finally:
        close_query(query, qtbot)


def test_supplier_selection_waiting_on_lock_yields_to_latest_request(qapp, qtbot, tmp_path):
    store = SupplierService(data_file=tmp_path / "suppliers.json")
    record = store.add("Fornecedor sintético")
    query = PageQuery("suppliers")
    entered = threading.Event()
    results = []
    query.ready.connect(results.append)

    def selection():
        entered.set()
        return store.get(record.id)

    try:
        with store._lock:
            query.request(selection)
            qtbot.waitUntil(entered.is_set)
            query.request(lambda: "latest")
            qtbot.waitUntil(lambda: bool(results), timeout=1000)
            assert results == ["latest"]
        assert store.get(record.id).id == record.id
    finally:
        close_query(query, qtbot)


@pytest.fixture(params=["customers", "suppliers"])
def dialog_context(request, tmp_path, qtbot):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    kind = request.param
    store = (
        BusinessRecordService(settings=settings)
        if kind == "customers"
        else SupplierService(settings=settings)
    )
    with connect(store.data_file) as connection:
        if kind == "customers":
            connection.executemany(
                "INSERT INTO business_records VALUES (?, ?, ?)",
                (
                    (
                        f"r{i:04}",
                        kind,
                        json.dumps(
                            {
                                "id": f"r{i:04}",
                                "module_id": kind,
                                "title": f"Cliente {i:04}",
                                "fields": {"nome": f"Cliente {i:04}"},
                                "created_at": "10/10/2026 15:00",
                                "updated_at": "10/10/2026 15:00",
                            }
                        ),
                    )
                    for i in range(123)
                ),
            )
        else:
            connection.executemany(
                "INSERT INTO suppliers VALUES (?, ?)",
                (
                    (f"r{i:04}", json.dumps({"id": f"r{i:04}", "nome": f"Fornecedor {i:04}"}))
                    for i in range(123)
                ),
            )
    dialog = (
        ModuloRegistrosDialog(kind, record_service=store)
        if kind == "customers"
        else FornecedoresDialog(supplier_service=store)
    )
    qtbot.addWidget(dialog)
    listing = dialog.list_records if kind == "customers" else dialog.list_suppliers
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled(), timeout=3000)
    yield dialog, store, listing, kind
    dialog.close()
    if dialog._page_query._thread:
        qtbot.waitUntil(lambda: not dialog._page_query._thread.is_alive(), timeout=2000)


def test_dialog_pages_and_search_do_not_call_full_search(dialog_context, qtbot, monkeypatch):
    dialog, store, listing, _kind = dialog_context
    monkeypatch.setattr(store, "search", Mock(side_effect=AssertionError("full collection")))
    assert listing.count() == 50 and dialog.btn_page_next.isEnabled()
    dialog._move_page(1)
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
    assert listing.count() == 50 and "51 a 100" in dialog.page_status.text()
    dialog._move_page(1)
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
    assert listing.count() == 23 and not dialog.btn_page_next.isEnabled()
    dialog.input_search.setText("0122")
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
    assert listing.count() == 1 and dialog._page_offset == 0


def test_new_clears_current_record_and_does_not_overwrite(dialog_context, qtbot):
    dialog, store, listing, kind = dialog_context
    listing.setCurrentRow(0)
    original_id = listing.currentItem().data(256)
    dialog._clear_form()
    assert listing.currentItem() is None
    if kind == "customers":
        dialog.inputs["nome"].setText("Novo sintético")
        dialog._save_record()
    else:
        dialog.input_nome.setText("Novo sintético")
        dialog._save_supplier()
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
    assert store.get(original_id) is not None
    rows = store.list_by_module(kind) if kind == "customers" else store.list_all()
    assert len(rows) == 124
    assert listing.currentItem() is not None
    assert "Novo sintético" in listing.currentItem().text()


def test_search_burst_is_debounced(dialog_context, qtbot, monkeypatch):
    dialog, store, _listing, _kind = dialog_context
    page = Mock(wraps=store.search_page)
    monkeypatch.setattr(store, "search_page", page)
    for term in ("0", "01", "012", "0122"):
        dialog.input_search.setText(term)
    qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
    assert page.call_count == 1


def test_selection_uses_page_cache_without_gui_database_get(dialog_context, monkeypatch):
    dialog, store, listing, _kind = dialog_context
    monkeypatch.setattr(store, "get", Mock(side_effect=AssertionError("GUI database read")))
    listing.setCurrentRow(0)
    assert dialog.selected_page_record() is not None


def test_lazy_service_creation_runs_outside_qt_thread(qapp, qtbot, tmp_path, monkeypatch):
    import ui.dialogs as dialogs

    store = SupplierService(data_file=tmp_path / "suppliers.json")
    gui_thread = threading.get_ident()
    called = []

    def factory():
        called.append(threading.get_ident())
        return store

    monkeypatch.setattr(dialogs, "get_supplier_service", factory)
    dialog = FornecedoresDialog()
    qtbot.addWidget(dialog)
    try:
        qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
        assert called and called[0] != gui_thread
    finally:
        dialog.close()


def test_viewer_cannot_write_after_creator_context_exits(qapp, qtbot, tmp_path):
    from core.users import UserRole

    user = SimpleNamespace(
        id="reader",
        is_active=True,
        role=UserRole.VIEWER,
        module_permissions={"suppliers": ["read"]},
        module_permissions_version=1,
    )
    store = SupplierService(data_file=tmp_path / "suppliers.json")
    with bind_principal(Principal(id=user.id, role="viewer"), lambda _id: user):
        dialog = FornecedoresDialog(supplier_service=store)
    qtbot.addWidget(dialog)
    try:
        qtbot.waitUntil(lambda: dialog.btn_page_refresh.isEnabled())
        assert not dialog.btn_new.isEnabled() and not dialog.btn_save.isEnabled()
        dialog.input_nome.setText("Não autorizado")
        with pytest.raises(PermissionError):
            dialog._save_supplier()
        assert store.list_all() == []
    finally:
        dialog.close()


def test_closing_dialog_cancels_inflight_read(dialog_context, qtbot, monkeypatch):
    dialog, store, _listing, _kind = dialog_context
    entered = threading.Event()

    def blocked(*_args, **_kwargs):
        entered.set()
        while True:
            check_control()
            sleep(0.01)

    monkeypatch.setattr(store, "search_page", blocked)
    dialog.refresh_records()
    qtbot.waitUntil(entered.is_set)
    dialog.close()
    qtbot.waitUntil(lambda: not dialog._page_query._thread.is_alive(), timeout=1000)
    assert not dialog._visible_records


def test_scoped_selection_cannot_deserialize_another_module(tmp_path, monkeypatch):
    from core.business_records import BusinessRecord

    store = BusinessRecordService(data_file=tmp_path / "records.json")
    row = store.save_record("agenda", "Outra fonte", {})
    monkeypatch.setattr(
        BusinessRecord, "from_dict", Mock(side_effect=AssertionError("private read"))
    )
    assert store.get_for_module("customers", row.id) is None
