"""E4.4a: orçamentos com itens Decimal reconciliáveis, mantendo legado."""

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.modules import MODULE_QUOTES
from core.quote_lines import QuoteLinesError, calculate_lines, quote_snapshot
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.workflows import BusinessWorkflowService, WorkflowError


@pytest.fixture
def quote_ctx(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "quote-test-token"
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    service = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=object(),
        relationship_service=object(),
    )
    return settings, records, service


def _lines():
    return [
        {"description": "Serviço técnico", "quantity": "3", "unit_price": "1.200,45"},
        {"description": "Peça", "quantity": "0,125", "unit_price": "10,10"},
    ]


def test_decimal_line_totals_use_round_half_up_and_exact_strings():
    lines, amount = calculate_lines(_lines())
    assert lines[0]["line_total"] == "3601.35"
    assert lines[1]["line_total"] == "1.26"
    assert amount == "3602.61"
    assert Decimal(amount) == Decimal("3602.61")


@pytest.mark.parametrize(
    "lines",
    [
        [],
        [{"description": "A", "quantity": "0", "unit_price": "1.00"}],
        [{"description": "A", "quantity": "1.0001", "unit_price": "1.00"}],
        [{"description": "A", "quantity": "-2", "unit_price": "1.00"}],
        [{"description": "A", "quantity": "1", "unit_price": "NaN"}],
        [{"description": "A", "quantity": "1", "unit_price": "Infinity"}],
        [{"description": "A", "quantity": "1", "unit_price": "0.001"}],
        [{"description": "A", "quantity": "1", "unit_price": "-5.00"}],
        [{"description": "A", "quantity": "1", "unit_price": "1e5"}],
        [{"description": "A", "quantity": "1", "unit_price": 1.5}],
        [{"description": "A", "quantity": "1", "unit_price": "1000000001"}],
        [{"description": "A", "quantity": "1", "unit_price": "1.00", "line_total": "0.00"}],
        [{"description": "", "quantity": "1", "unit_price": "1.00"}],
        [{"description": "A", "quantity": "1", "unit_price": "1.00"}] * 101,
    ],
)
def test_invalid_lines_are_rejected_without_rounding_silently(lines):
    with pytest.raises(QuoteLinesError):
        calculate_lines(lines)


def test_legacy_quote_remains_unmodified_and_preview_refuses_fake_reconciliation(quote_ctx):
    _, records, service = quote_ctx
    old = service.save_quote(
        {
            "titulo": "Orçamento anterior",
            "itens": "2 lâmpadas e visita",
            "valor": "1.250,50",
        }
    )
    raw = records.get(old["id"])
    assert "itens_estruturados" not in raw.fields
    assert old["reconciled"] is False
    assert old["value_number"] == 1250.5
    assert old["items"] == "2 lâmpadas e visita"
    with pytest.raises(WorkflowError, match="legado"):
        service.preview_quote(old["id"])
    updated = service.save_quote(
        {"status": "Enviado", "titulo": old["title"], "valor": old["value"]},
        old["id"],
    )
    assert updated["reconciled"] is False
    assert records.get(old["id"]).fields["itens"] == "2 lâmpadas e visita"


def test_structured_quote_total_round_trip_update_and_preview(quote_ctx):
    _, records, service = quote_ctx
    saved = service.save_quote(
        {
            "titulo": "Proposta com itens",
            "cliente": "Cliente sintético",
            "line_items": _lines(),
            "status": "Rascunho",
        }
    )
    assert saved["total_exact"] == "3602.61"
    assert saved["value"] == "3602.61"
    assert saved["reconciled"] is True
    assert saved["line_items"][1]["line_total"] == "1.26"
    assert quote_snapshot(records.get(saved["id"]).fields)[1] == "3602.61"
    preview = service.preview_quote(saved["id"])
    assert preview["reconciled"] is True
    assert preview["total_exact"] == "3602.61"
    assert preview["line_items"] == saved["line_items"]
    assert preview["number"] == saved["number"]

    update = service.save_quote(
        {
            "titulo": saved["title"],
            "valor": saved["value"],
            "status": "Aprovado",
            "revision": saved["revision"],
        },
        saved["id"],
    )
    assert update["reconciled"] is True
    assert update["total_exact"] == "3602.61"
    assert update["line_items"] == saved["line_items"]


def test_mismatch_rejected_before_any_write_and_tampering_detected(quote_ctx):
    _, records, service = quote_ctx
    before = len(service.list_quotes())
    with pytest.raises(WorkflowError, match="diverge"):
        service.save_quote(
            {
                "titulo": "Total divergente",
                "valor": "0.01",
                "line_items": _lines(),
            }
        )
    assert len(service.list_quotes()) == before
    good = service.save_quote({"titulo": "Original", "line_items": _lines()})
    fields = dict(records.get(good["id"]).fields)
    fields["valor"] = "3602.60"
    records.save_record(MODULE_QUOTES, "Original", fields, record_id=good["id"])
    with pytest.raises(WorkflowError, match="Total armazenado"):
        service.preview_quote(good["id"])


def test_http_legacy_structured_and_reconciled_preview(quote_ctx):
    settings, records, service = quote_ctx
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    headers = {"Authorization": "Bearer quote-test-token"}
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/quotes",
            headers=headers,
            json={"title": "Itens reais", "line_items": _lines(), "customer": "Exemplo"},
        )
        assert response.status_code == 201, response.text
        quote = response.json()["item"]
        assert quote["total_exact"] == "3602.61"
        result = client.get(f"/api/v1/quotes/{quote['id']}/preview", headers=headers)
        assert result.status_code == 200, result.text
        assert result.json()["preview"]["total_exact"] == quote["value"]
        assert result.json()["preview"]["line_items"] == quote["line_items"]

        failure = client.post(
            "/api/v1/quotes",
            headers=headers,
            json={"title": "Errado", "value": "1.00", "line_items": _lines()},
        )
        assert failure.status_code == 400
        bad_shape = client.post(
            "/api/v1/quotes",
            headers=headers,
            json={"title": "Forma errada", "line_items": [{"description": "A"}]},
        )
        assert bad_shape.status_code == 422
        missing = client.get("/api/v1/quotes/no-such-id/preview", headers=headers)
        assert missing.status_code == 404
    assert records.get(quote["id"]).fields["valor"] == "3602.61"


def test_preview_respects_module_source_grant_and_account(quote_ctx):
    settings, _, service = quote_ctx
    created = service.save_quote({"titulo": "Protegido", "line_items": _lines()})
    with bind_principal(Principal("allowed", "user", (("quotes", ("read", "write", "execute")),))):
        denied = preflight_access("veja a proposta", settings=settings, scope="quote-preview")
        with bind_module_access(denied), pytest.raises(PermissionError):
            service.preview_quote(created["id"])
        allowed = preflight_access(
            "acesse orcamentos e veja a proposta", settings=settings, scope="quote-preview"
        )
        with bind_module_access(allowed):
            assert service.preview_quote(created["id"])["total_exact"] == "3602.61"
    with (
        bind_principal(Principal("denied", "viewer", permissions=(("quotes", ()),))),
        pytest.raises(PermissionError),
    ):
        service.preview_quote(created["id"])


def test_update_structured_quote_recalculates_without_using_previous_total(quote_ctx):
    _, records, service = quote_ctx
    quote = service.save_quote({"titulo": "Valores", "line_items": _lines()})
    new_lines = [{"description": "Peça nova", "quantity": "2", "unit_price": "1.01"}]
    updated = service.save_quote(
        {"titulo": quote["title"], "line_items": new_lines, "revision": quote["revision"]},
        quote["id"],
    )
    assert updated["total_exact"] == "2.02"
    assert service.preview_quote(quote["id"])["total_exact"] == "2.02"
    assert records.get(quote["id"]).fields["valor"] == "2.02"


def test_approved_sales_report_uses_exact_decimal_for_reconciled_totals(quote_ctx):
    _, _, service = quote_ctx
    for amount in ("0.10", "0.20", "0.30"):
        service.save_quote(
            {
                "titulo": f"Proposta {amount}",
                "status": "Aprovado",
                "line_items": [{"description": "Item", "quantity": "1", "unit_price": amount}],
            }
        )
    body, indicator = service._report_content("Orcamentos", "")
    assert "Valor aprovado: R$ 0.60" in body
    assert indicator == "R$ 0.60 aprovados"


def test_invalid_stored_subtotal_is_never_reported_as_reconciled(quote_ctx):
    _, records, service = quote_ctx
    created = service.save_quote({"titulo": "Soma", "line_items": _lines()})
    record = records.get(created["id"])
    import json

    fields = dict(record.fields)
    items = json.loads(fields["itens_estruturados"])
    items[0]["line_total"] = "0.00"
    fields["itens_estruturados"] = json.dumps(items)
    records.save_record(MODULE_QUOTES, record.title, fields, record_id=record.id)
    with pytest.raises(WorkflowError, match="Itens estruturados armazenados invalidos"):
        service.preview_quote(created["id"])
