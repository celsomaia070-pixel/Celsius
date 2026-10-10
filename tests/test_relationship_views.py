"""Contrato web: busca exibida, indicadores globais, snapshot, limites e escopo."""

import json
import sqlite3
from contextlib import contextmanager
from threading import Event
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecord, BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.operation_control import OperationCancelled, bind_control
from core.relationships import RelationshipService
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.sqlite_store import connect
from core.suppliers import SupplierService
from core.web_api import create_app


@pytest.fixture(params=["customers", "suppliers"])
def view_context(request, tmp_path):
    kind = request.param
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "synthetic-view-token"
    records = BusinessRecordService(settings=settings)
    suppliers = SupplierService(settings=settings)
    statuses = ["Ativo", "missing", "Inativo", "inativo", "", None]
    with connect(records.data_file) as connection:
        for i, status in enumerate(statuses):
            fields = {
                "telefone": "apenas-telefone" if not i else "",
                "observacoes": "Marília 100% A_B O'Brien" if not i else "",
                "contato": "Contato X" if i % 2 else "",
                "segmento": "Aço" if i % 2 else "",
            }
            if status != "missing":
                fields["status"] = status
            records._insert(
                connection,
                BusinessRecord(
                    f"c{i}",
                    "customers",
                    f"Cliente {i}",
                    fields,
                    "01/10/2026 15:00",
                    f"0{6 - i}/10/2026 15:00",
                ),
            )
        records._insert(connection, BusinessRecord("other", "quotes", "Outra fonte privada", {}))
    with connect(suppliers.data_file) as connection:
        for i, status in enumerate(statuses):
            values = {
                "id": f"s{i}",
                "nome": f"Fornecedor {i}",
                "telefone": "apenas-telefone" if not i else "",
                "observacoes": "Marília 100% A_B O'Brien" if not i else "",
                "contato": "Contato X" if i % 2 else "",
                "categoria": "Aço" if i % 2 else "",
                "created_at": "01/10/2026 15:00",
                "updated_at": "06/10/2026 15:00",
            }
            if status != "missing":
                values["status"] = status
            connection.execute("INSERT INTO suppliers VALUES (?, ?)", (f"s{i}", json.dumps(values)))
    service = RelationshipService(
        settings=settings, record_service=records, supplier_service=suppliers
    )
    return settings, service, kind


def expected_metrics(items, kind):
    return {
        "total": len(items),
        "active": sum((item["status"] or "Ativo") != "Inativo" for item in items),
        "contactable": sum(
            bool(item["phone"] or item["email"] or item["contact"]) for item in items
        ),
        "profiled": sum(
            bool(item["segment" if kind == "customers" else "category"]) for item in items
        ),
    }


def expected_matches(items, search, status):
    def matches(item):
        text = " ".join("" if value is None else str(value) for value in item.values()).lower()
        return search.strip().lower() in text and (not status or item["status"] == status)

    return [item for item in items if matches(item)]


@pytest.mark.parametrize(
    "search",
    ["", "APENAS-TELEFONE", "MARÍLIA", "AÇO", "%", "_", "O'Brien", "06/10/2026", "payload"],
)
def test_view_matches_displayed_search_and_global_metrics(view_context, search):
    _, service, kind = view_context
    items = getattr(service, f"list_{kind}")()
    expected = expected_matches(items, search, "")
    view = getattr(service, f"list_{kind}_view")(search, limit=2, count_matches=True)
    assert view.page.items == expected[:2]
    assert view.page.has_more == (len(expected) > 2)
    assert view.filtered_count == len(expected)
    assert view.metrics == expected_metrics(items, kind)


@pytest.mark.parametrize("status", ["Ativo", "Inativo", "inativo", "ATIVO", "' OR 1=1 --"])
def test_view_status_is_literal_and_missing_defaults_match_web(view_context, status):
    _, service, kind = view_context
    items = getattr(service, f"list_{kind}")()
    expected = expected_matches(items, "", status)
    view = getattr(service, f"list_{kind}_view")(status=status, limit=200)
    assert view.page.items == expected
    assert view.filtered_count == len(expected)
    assert view.metrics == expected_metrics(items, kind)


def test_view_search_keeps_id_default_type_and_terms_between_displayed_fields(view_context):
    _, service, kind = view_context
    items = getattr(service, f"list_{kind}")()
    item = items[0]
    names = list(item)
    end = names.index("document") if kind == "customers" else names.index("contact")
    search = " ".join(str(item[key]) for key in names[:end])
    assert search
    view = getattr(service, f"list_{kind}_view")(search)
    assert view.page.items == expected_matches(items, search, "")
    if kind == "customers":
        assert getattr(service, f"list_{kind}_view")(
            "Outro", count_matches=True
        ).filtered_count == len(items)


def test_view_limits_mapping_to_page_and_does_not_use_full_list(view_context, monkeypatch):
    _, service, kind = view_context
    items = getattr(service, f"list_{kind}")()
    monkeypatch.setattr(
        service, f"list_{kind}", Mock(side_effect=AssertionError("full collection"))
    )
    store = service.record_service if kind == "customers" else service.supplier_service
    monkeypatch.setattr(store, "search", Mock(side_effect=AssertionError("full collection")))
    name = "_customer_item" if kind == "customers" else "_supplier_item"
    mapper = Mock(wraps=getattr(service, name))
    monkeypatch.setattr(service, name, mapper)
    view = getattr(service, f"list_{kind}_view")(limit=2, offset=2)
    assert view.page.items == items[2:4] and mapper.call_count == 2
    assert view.metrics["total"] == 6 and view.filtered_count == 6


def test_empty_and_outside_page_do_not_invent_totals(view_context):
    _, service, kind = view_context
    call = getattr(service, f"list_{kind}_view")
    view = call(offset=8, limit=2)
    assert view.page.items == [] and not view.page.has_more
    assert view.metrics["total"] == 6 and view.filtered_count == 6
    view = call("absent")
    assert view.page.items == [] and view.filtered_count is None and view.metrics["total"] == 6
    assert call("absent", count_matches=True).filtered_count == 0
    store = service.record_service if kind == "customers" else service.supplier_service
    with connect(store.data_file) as connection:
        connection.execute(
            "DELETE FROM business_records WHERE module_id='customers'"
            if kind == "customers"
            else "DELETE FROM suppliers"
        )
    view = call()
    assert not view.page.items and not view.page.has_more and view.filtered_count == 0
    assert view.metrics == dict.fromkeys(("total", "active", "contactable", "profiled"), 0)


def test_view_checks_turn_source_and_account_before_query(view_context, monkeypatch):
    settings, service, kind = view_context
    settings.agent.explicit_module_access = True
    monkeypatch.setattr(
        "core.relationship_views._read_view", Mock(side_effect=AssertionError("private read"))
    )
    decision = preflight_access("Acesse estoque e liste tudo", settings=settings, scope="test")
    with bind_module_access(decision), pytest.raises(PermissionError):
        getattr(service, f"list_{kind}_view")()
    principal = Principal("reader", "viewer", permissions=((kind, ()),))
    with bind_principal(principal), pytest.raises(PermissionError):
        getattr(service, f"list_{kind}_view")()


def intercept_statistics(monkeypatch, kind, action):
    module = "core.business_records" if kind == "customers" else "core.suppliers"

    @contextmanager
    def wrapped(path):
        with connect(path) as connection:

            class Proxy:
                def __getattr__(self, name):
                    return getattr(connection, name)

                def execute(self, sql, arguments=()):
                    cursor = connection.execute(sql, arguments)
                    if " AS filtered_count " not in sql:
                        return cursor

                    class Cursor:
                        def fetchone(self):
                            value = cursor.fetchone()
                            action()
                            return value

                    return Cursor()

            yield Proxy()

    monkeypatch.setattr(f"{module}.connect", wrapped)


def test_view_snapshot_survives_external_writer_between_metrics_and_page(view_context, monkeypatch):
    _, service, kind = view_context
    expected = getattr(service, f"list_{kind}")()
    store = service.record_service if kind == "customers" else service.supplier_service

    def write():
        with connect(store.data_file) as connection:
            if kind == "customers":
                store._insert(
                    connection,
                    BusinessRecord(
                        "writer", kind, "AAAA nova linha", {}, "2030-01-01", "2030-01-01"
                    ),
                )
            else:
                connection.execute(
                    "INSERT INTO suppliers VALUES (?, ?)",
                    ("writer", json.dumps({"id": "writer", "nome": "AAAA nova linha"})),
                )

    with monkeypatch.context() as scoped:
        intercept_statistics(scoped, kind, write)
        view = getattr(service, f"list_{kind}_view")(limit=2)
    assert view.metrics == expected_metrics(expected, kind)
    assert view.filtered_count == 6 and view.page.items == expected[:2]
    assert getattr(service, f"list_{kind}_view")().metrics["total"] == 7


def test_cancellation_after_metrics_releases_snapshot_and_lock(view_context, monkeypatch):
    _, service, kind = view_context
    cancel = Event()
    with monkeypatch.context() as scoped:
        intercept_statistics(scoped, kind, cancel.set)
        with bind_control(cancel.is_set), pytest.raises(OperationCancelled):
            getattr(service, f"list_{kind}_view")()
    assert getattr(service, f"list_{kind}_view")().metrics["total"] == 6


def test_sql_failure_releases_transaction_and_lock_without_reporting_empty_success(view_context):
    _, service, kind = view_context
    store = service.record_service if kind == "customers" else service.supplier_service
    table = "business_records" if kind == "customers" else "suppliers"
    record_id = "c0" if kind == "customers" else "s0"
    with connect(store.data_file) as connection:
        original = connection.execute(
            f"SELECT payload FROM {table} WHERE id=?", (record_id,)
        ).fetchone()[0]
        connection.execute(f"UPDATE {table} SET payload=? WHERE id=?", ("invalid-json", record_id))
    with pytest.raises(sqlite3.OperationalError):
        getattr(service, f"list_{kind}_view")()
    with connect(store.data_file) as connection:
        connection.execute(f"UPDATE {table} SET payload=? WHERE id=?", (original, record_id))
    assert getattr(service, f"list_{kind}_view")().metrics["total"] == 6


def test_http_view_is_opt_in_and_old_response_remains_compatible(view_context):
    settings, service, kind = view_context
    app = create_app(settings=settings, relationship_service=service)
    headers = {"Authorization": "Bearer synthetic-view-token"}
    with TestClient(app) as client:
        old = client.get(f"/api/v1/{kind}", headers=headers).json()
        assert set(old) == {"ok", "items", "count"} and old["count"] == 6
        response = client.get(
            f"/api/v1/{kind}/view",
            headers=headers,
            params={"limit": 2, "search": "apenas-telefone"},
        )
        assert response.status_code == 200
        view = response.json()
        assert view["count"] == len(view["items"]) == 1
        assert view["metrics"]["total"] == 6 and view["filtered_count"] is None
        assert not view["has_more"] and view["next_offset"] is None
        counted = client.get(
            f"/api/v1/{kind}/view",
            headers=headers,
            params={"limit": 2, "search": "apenas-telefone", "count_matches": True},
        ).json()
        assert counted["items"] == view["items"] and counted["metrics"] == view["metrics"]
        assert counted["filtered_count"] == 1


def test_optional_matching_count_does_not_change_results_or_global_metrics(view_context):
    _, service, kind = view_context
    call = getattr(service, f"list_{kind}_view")
    default = call("Contato", status="Ativo", limit=2)
    counted = call("Contato", status="Ativo", limit=2, count_matches=True)
    assert default.page == counted.page and default.metrics == counted.metrics
    assert default.filtered_count is None and counted.filtered_count == 1


@pytest.mark.parametrize("params", [{"limit": 0}, {"limit": 201}, {"offset": -1}])
def test_http_view_validation_before_private_read(view_context, monkeypatch, params):
    settings, service, kind = view_context
    monkeypatch.setattr(
        service, f"list_{kind}_view", Mock(side_effect=AssertionError("private read"))
    )
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        response = client.get(
            f"/api/v1/{kind}/view",
            headers={"Authorization": "Bearer synthetic-view-token"},
            params=params,
        )
        assert response.status_code == 422


def test_http_view_account_denial_does_not_reach_service(view_context, monkeypatch):
    settings, service, kind = view_context
    app = create_app(settings=settings, relationship_service=service)
    users = app.state.user_service
    users.register("admin@view.synthetic", "synthetic-password")
    user = users.register("reader@view.synthetic", "synthetic-password")
    users.update_user(user.id, module_permissions={kind: []})
    token = users.authenticate(user.email, "synthetic-password").access_token
    read = Mock(side_effect=AssertionError("private read"))
    monkeypatch.setattr(service, f"list_{kind}_view", read)
    with TestClient(app) as client:
        response = client.get(
            f"/api/v1/{kind}/view",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert response.status_code == 403
        read.assert_not_called()


def test_denied_source_does_not_initialize_lazy_supplier_service(view_context, monkeypatch):
    settings, existing, _kind = view_context
    service = RelationshipService(settings=settings, record_service=existing.record_service)
    factory = Mock(side_effect=AssertionError("lazy private database"))
    monkeypatch.setattr("core.relationships.SupplierService", factory)
    principal = Principal("reader", "viewer", permissions=(("suppliers", ()),))
    with bind_principal(principal), pytest.raises(PermissionError):
        service.list_suppliers_view()
    factory.assert_not_called()
