"""Regressões de ordenação e paginação HTTP em serviços/base locais isolados."""

from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecord, BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.relationships import RelationshipService
from core.settings import Settings
from core.sqlite_store import connect
from core.suppliers import Supplier, SupplierService
from core.web_api import create_app


@pytest.fixture
def page_context(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "synthetic-page-token"
    records = BusinessRecordService(settings=settings)
    suppliers = SupplierService(settings=settings)
    dates = [
        "30/09/2026 15:00",
        "01/10/2026 15:00",
        "2026-10-02T10:00:00",
        "2026-10-02 10:00:00",
        "31/12/2025 23:59",
        "data desconhecida",
    ]
    with connect(records.data_file) as connection:
        for i, timestamp in enumerate(dates):
            records._insert(
                connection,
                BusinessRecord(
                    f"c{i}",
                    "customers",
                    f"Cliente {i} 100%",
                    {
                        "status": "Ativo" if i % 2 else "Inativo",
                        "tipo": "Empresa",
                        "segmento": "Marília",
                    },
                    timestamp,
                    timestamp,
                ),
            )
        records._insert(connection, BusinessRecord("secret", "quotes", "Outra fonte", {}))
    with connect(suppliers.data_file) as connection:
        for i in range(6):
            suppliers._insert(
                connection,
                Supplier(
                    id=f"s{i}",
                    nome=f"Fornecedor {i} 100%",
                    categoria="Aço",
                    status="Ativo" if i % 2 else "Inativo",
                ),
            )
    service = RelationshipService(
        settings=settings, record_service=records, supplier_service=suppliers
    )
    return settings, service


def headers():
    return {"Authorization": "Bearer synthetic-page-token"}


def test_chronological_order_and_page_parity_preserve_unknown_dates(page_context):
    _, service = page_context
    expected = ["c2", "c3", "c1", "c0", "c4", "c5"]
    assert [r.id for r in service.record_service.list_by_module("customers")] == expected
    pages = [service.list_customers_page(limit=2, offset=n) for n in (0, 2, 4)]
    assert [r["id"] for page in pages for r in page.items] == expected
    assert [page.has_more for page in pages] == [True, True, False]
    assert pages[-1].items[-1]["updated_at"] == "data desconhecida"


def test_iso_fractional_seconds_are_not_lost_in_sort_key(page_context):
    _, service = page_context
    records = service.record_service
    with connect(records.data_file) as connection:
        for name, timestamp in (
            ("earlier", "2026-10-02T10:00:00.100"),
            ("later", "2026-10-02T10:00:00.900"),
        ):
            records._insert(
                connection, BusinessRecord(name, "customers", name, {}, timestamp, timestamp)
            )
    expected = ["later", "earlier", "c2", "c3"]
    assert [r.id for r in records.list_by_module("customers")][:4] == expected
    assert [r["id"] for r in service.list_customers_page(limit=4).items] == expected


def test_missing_customer_type_matches_displayed_legacy_default(page_context):
    settings, service = page_context
    with connect(service.record_service.data_file) as connection:
        service.record_service._insert(
            connection, BusinessRecord("legacy", "customers", "Legado", {})
        )
    assert service.get_customer("legacy")["customer_type"] == "Outro"
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        result = client.get(
            "/api/v1/customers",
            headers=headers(),
            params={"customer_type": "OUTRO", "status": "ATIVO"},
        )
        assert result.status_code == 200
        assert [r["id"] for r in result.json()["items"]] == ["legacy"]


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_http_full_contract_and_opt_in_page_do_not_materialize_full_list(
    page_context,
    monkeypatch,
    kind,
):
    settings, service = page_context
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        original = client.get(f"/api/v1/{kind}", headers=headers()).json()
        assert set(original) == {"ok", "items", "count"} and original["count"] == 6
        monkeypatch.setattr(service, f"list_{kind}", Mock(side_effect=AssertionError("full read")))
        pages = []
        for offset in (0, 2, 4, 6):
            response = client.get(
                f"/api/v1/{kind}", headers=headers(), params={"limit": 2, "offset": offset}
            )
            assert response.status_code == 200
            page = response.json()
            assert page["count"] == len(page["items"]) and page["count"] <= 2
            assert page["offset"] == offset and page["limit"] == 2
            assert page["has_more"] == (offset < 4)
            assert page["next_offset"] == (offset + 2 if offset < 4 else None)
            pages.extend(page["items"])
        assert pages == original["items"]


@pytest.mark.parametrize(
    "kind,filters,expected",
    [
        (
            "customers",
            {"status": "ATIVO", "customer_type": "Empresa", "segment": "MARÍLIA"},
            ["c3", "c1", "c5"],
        ),
        ("suppliers", {"status": "ATIVO", "category": "AÇO"}, ["s1", "s3", "s5"]),
    ],
)
def test_http_structured_filters_and_literal_search(page_context, kind, filters, expected):
    settings, service = page_context
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        response = client.get(
            f"/api/v1/{kind}", headers=headers(), params={"search": "%", **filters}
        )
        assert response.status_code == 200
        page = response.json()
        assert [r["id"] for r in page["items"]] == expected
        assert page["limit"] == 50 and not page["has_more"]
        empty = client.get(f"/api/v1/{kind}", headers=headers(), params={"status": "' OR 1=1 --"})
        assert empty.status_code == 200 and empty.json()["items"] == []


@pytest.mark.parametrize(
    "params",
    [{"limit": 0}, {"limit": 201}, {"offset": -1}, {"limit": "invalid"}, {"offset": 2**63}],
)
@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_http_invalid_page_rejected_before_read(page_context, monkeypatch, kind, params):
    settings, service = page_context
    monkeypatch.setattr(service, f"list_{kind}_page", Mock(side_effect=AssertionError("read")))
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        assert client.get(f"/api/v1/{kind}", headers=headers(), params=params).status_code == 422


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_http_page_requires_account_permission(page_context, monkeypatch, kind):
    settings, service = page_context
    app = create_app(settings=settings, relationship_service=service)
    users = app.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    user = users.register("reader@synthetic.test", "synthetic-password")
    users.update_user(user.id, module_permissions={kind: []})
    token = users.authenticate(user.email, "synthetic-password").access_token
    monkeypatch.setattr(service, f"list_{kind}_page", Mock(side_effect=AssertionError("read")))
    with TestClient(app) as client:
        response = client.get(
            f"/api/v1/{kind}", params={"limit": 2}, headers={"Authorization": f"Bearer {token}"}
        )
        assert response.status_code == 403


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_offset_zero_without_limit_opts_into_page(page_context, monkeypatch, kind):
    settings, service = page_context
    monkeypatch.setattr(service, f"list_{kind}", Mock(side_effect=AssertionError("full read")))
    app = create_app(settings=settings, relationship_service=service)
    with TestClient(app) as client:
        response = client.get(f"/api/v1/{kind}", headers=headers(), params={"offset": 0})
        assert response.status_code == 200
        assert response.json()["offset"] == 0 and response.json()["limit"] == 50


@pytest.mark.parametrize("kind", ["customers", "suppliers"])
def test_new_page_service_requires_current_turn_source(page_context, kind):
    settings, service = page_context
    settings.agent.explicit_module_access = True
    denied = preflight_access("Acesse estoque e liste tudo", settings=settings, scope="test")
    with bind_module_access(denied), pytest.raises(PermissionError):
        getattr(service, f"list_{kind}_page")()
