"""Consulta limitada em bases sintéticas: Unicode, páginas, filtros e autorização."""

import json
import sqlite3
import threading
from unittest.mock import Mock

import pytest

from core.business_records import BusinessRecord, BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.operation_control import OperationCancelled, bind_control
from core.query_page import controlled_query
from core.relationships import RelationshipService
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.sqlite_store import connect
from core.suppliers import Supplier, SupplierService


@pytest.fixture
def service(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    records = BusinessRecordService(settings=settings)
    suppliers = SupplierService(settings=settings)
    with connect(records.data_file) as connection:
        for i in range(123):
            fields = {
                "status": "Inativo" if i % 2 else "Ativo",
                "segmento": "Aço" if i % 3 else "Serviços",
                "tipo": "Empresa",
                "observacoes": "Marília 100% A_B O'Brien" if i == 7 else "",
            }
            records._insert(
                connection,
                BusinessRecord(
                    f"c{i:04}",
                    "customers",
                    f"Cliente {i:04}",
                    fields,
                    "09/10/2026 23:00",
                    "09/10/2026 23:00",
                ),
            )
        records._insert(connection, BusinessRecord("other", "quotes", "Segredo Marília", {}))
        records._insert(
            connection,
            BusinessRecord(
                "legacy",
                "customers",
                "Legado",
                {},
                "09/10/2026 23:00",
                "09/10/2026 23:00",
            ),
        )
    with connect(suppliers.data_file) as connection:
        for i in range(123):
            suppliers._insert(
                connection,
                Supplier(
                    id=f"s{i:04}",
                    nome=f"Fornecedor {i:04}",
                    status="Inativo" if i % 2 else "Ativo",
                    categoria="Aço" if i % 3 else "Serviços",
                    produtos="Marília 100% A_B O'Brien" if i == 7 else "",
                    telefone="exclusivo-telefone",
                ),
            )
    return RelationshipService(
        settings=settings, record_service=records, supplier_service=suppliers
    )


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_pages_preserve_order_and_have_no_duplicates_or_missing_rows(service, kind):
    store = service.record_service if kind == "customers" else service.supplier_service
    all_items = store.search("customers", "") if kind == "customers" else store.search("")
    pages = [
        store.search_page("customers", limit=50, offset=offset)
        if kind == "customers"
        else store.search_page(limit=50, offset=offset)
        for offset in (0, 50, 100)
    ]
    assert [item.id for page in pages for item in page.items] == [item.id for item in all_items]
    assert [page.has_more for page in pages] == [True, True, False]


@pytest.mark.parametrize(
    "term",
    [
        "MARÍLIA",
        "aço",
        "SERVIÇOS",
        "%",
        "_",
        "O'Brien",
        "payload",
        "observacoes",
        "exclusivo-telefone",
    ],
)
@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_sql_search_matches_python_unicode_and_literal_contains(service, term, kind):
    if kind == "customers":
        expected = service.record_service.search("customers", term)
        page = service.record_service.search_page("customers", term, limit=200)
    else:
        expected = service.supplier_service.search(term)
        page = service.supplier_service.search_page(term, limit=200)
    assert [item.id for item in page.items] == [item.id for item in expected]
    assert not page.has_more


def test_customer_exact_filters_and_default_legacy_status(service):
    page = service.record_service.search_page(
        "customers", field_filters={"status": "ATIVO"}, limit=200
    )
    assert len(page.items) == 63
    assert page.items[-1].id == "legacy"
    assert all(item.fields.get("status", "Ativo") == "Ativo" for item in page.items)
    combined = service.record_service.search_page(
        "customers",
        "Marília",
        field_filters={"status": "Inativo", "segmento": "AÇO"},
    )
    assert [item.id for item in combined.items] == ["c0007"]
    assert (
        service.record_service.search_page("customers", field_filters={"status": "Ativ"}).items
        == []
    )


def test_supplier_filters_preserve_unicode_and_parameterize_sql(service):
    page = service.supplier_service.search_page("MARÍLIA", status="inativo", category="AÇO")
    assert [item.id for item in page.items] == ["s0007"]
    assert service.supplier_service.search_page(status="' OR 1=1 --").items == []
    assert service.supplier_service.search_page(category="Aç").items == []


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_materialization_is_limited_to_page_not_entire_database(service, monkeypatch, kind):
    cls = BusinessRecord if kind == "customers" else Supplier
    original = cls.from_dict
    deserialize = Mock(side_effect=original)
    monkeypatch.setattr(cls, "from_dict", deserialize)
    if kind == "customers":
        page = service.record_service.search_page("customers", limit=3, offset=50)
    else:
        page = service.supplier_service.search_page(limit=3, offset=50)
    assert len(page.items) == 3 and page.has_more
    assert deserialize.call_count == 3


def test_formatting_discloses_more_results_and_empty_page_is_not_empty_database(service):
    first = service.format_customers(limit=2)
    assert "registros 1 a 2" in first and "lista acima é parcial" in first
    assert "nesta página" in service.format_customers(offset=200)
    assert "nesta página" in service.format_suppliers(offset=200)
    assert "Segredo" not in service.format_customers()


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_page_cannot_read_ungranted_module_or_bypass_account(service, kind):
    service.settings.agent.explicit_module_access = True
    decision = preflight_access(
        "Acesse estoque e liste tudo", settings=service.settings, scope="test"
    )
    with bind_module_access(decision), pytest.raises(PermissionError):
        if kind == "customers":
            service.record_service.search_page("customers")
        else:
            service.supplier_service.search_page()
    denied = Principal("limited", "user", permissions=(("customers", ()), ("suppliers", ())))
    with bind_principal(denied), pytest.raises(PermissionError):
        if kind == "customers":
            service.record_service.search_page("customers")
        else:
            service.supplier_service.search_page()


def test_waiting_page_lock_is_cancelled_and_lock_remains_usable(service):
    store = service.record_service
    cancel = threading.Event()
    started = threading.Event()
    failures = []

    def reader():
        with bind_control(cancel.is_set):
            started.set()
            try:
                store.search_page("customers")
            except BaseException as exc:
                failures.append(exc)

    with store._lock:
        thread = threading.Thread(target=reader)
        thread.start()
        assert started.wait(1)
        cancel.set()
        thread.join(1)
        assert not thread.is_alive()
    assert len(failures) == 1 and isinstance(failures[0], OperationCancelled)
    assert store.search_page("customers", limit=1).items


def test_sql_progress_cancel_preserves_exception_and_clears_handler(monkeypatch, tmp_path):
    calls = 0

    def control():
        nonlocal calls
        calls += 1
        if calls == 3:
            raise OperationCancelled()

    monkeypatch.setattr("core.query_page.check_control", control)
    with connect(tmp_path / "query.json") as connection:
        with pytest.raises(OperationCancelled), controlled_query(connection):
            connection.execute(
                "WITH RECURSIVE n(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM n WHERE x<10000) "
                "SELECT sum(x) FROM n"
            ).fetchone()
        assert connection.execute("SELECT 1").fetchone()[0] == 1
        with pytest.raises(sqlite3.OperationalError), controlled_query(connection):
            connection.execute("SELECT * FROM nonexistent_table")


def test_page_failure_does_not_keep_lock_or_write_data(service):
    with connect(service.record_service.data_file) as connection:
        payload = connection.execute(
            "SELECT payload FROM business_records WHERE id='c0000'"
        ).fetchone()[0]
        bad = json.loads(payload)
        bad.pop("title")
        connection.execute(
            "UPDATE business_records SET payload=? WHERE id='c0000'", (json.dumps(bad),)
        )
    with pytest.raises(TypeError):
        service.record_service.search_page("customers", limit=1)
    with connect(service.record_service.data_file) as connection:
        connection.execute("UPDATE business_records SET payload=? WHERE id='c0000'", (payload,))
    assert service.record_service.search_page("customers", limit=1).items[0].id == "c0000"


def test_benchmark_only_uses_temporary_data_and_no_model_or_network(tmp_path, monkeypatch):
    import socket
    import sys

    from scripts.benchmark_relationship_pages import run_benchmark

    def forbidden(*args, **kwargs):
        pytest.fail("benchmark tentou abrir conexão externa")

    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(socket.socket, "connect_ex", forbidden)
    monkeypatch.setitem(sys.modules, "llama_cpp", None)
    original = tmp_path / "data" / "business_records.json"
    original.parent.mkdir()
    original.write_bytes(b"synthetic-preserved-database")
    report = run_benchmark(tmp_path, rows=100, samples=1)
    assert len(report["cases"]) == 6
    assert all(case["ids_match"] for case in report["cases"].values())
    assert all(case["result_count"] <= 50 for case in report["cases"].values())
    assert original.read_bytes() == b"synthetic-preserved-database"
    assert not list((tmp_path / ".tmp").glob("celsius-pages-*"))
