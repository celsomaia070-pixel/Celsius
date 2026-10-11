"""E4.4b — revisões otimistas com CAS dentro da transação SQLite."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.workflows import BusinessWorkflowService, QuoteConflictError


def service_at(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "quotes-cas-token"
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    return (
        settings,
        records,
        BusinessWorkflowService(
            settings=settings,
            record_service=records,
            operations_service=object(),
            relationship_service=object(),
        ),
    )


def lines():
    return [{"description": "Peça A", "quantity": "0.125", "unit_price": "10.10"}]


def test_revision_on_structured_quote_and_stale_update(tmp_path):
    settings, records, service = service_at(tmp_path)
    created = service.save_quote({"titulo": "Proposta CAS", "line_items": lines()})
    assert created["revision"] == 1
    with pytest.raises(QuoteConflictError, match="Versao"):
        service.save_quote({"titulo": "Inseguro", "valor": "1.26"}, created["id"])
    edited = service.save_quote(
        {"titulo": "Editado", "valor": "1.26", "revision": created["revision"]}, created["id"]
    )
    assert edited["revision"] == 2
    assert service.preview_quote(created["id"])["revision"] == 2
    with pytest.raises(QuoteConflictError, match="alterado"):
        service.save_quote({"titulo": "Stale", "valor": "1.26", "revision": 1}, created["id"])
    assert service.list_quotes()[0]["title"] == "Editado"
    assert service.list_quotes()[0]["revision"] == 2


def test_legacy_quote_without_revision_still_editable(tmp_path):
    _, records, service = service_at(tmp_path)
    old = service.save_quote({"titulo": "Legado", "itens": "peça manual", "valor": "12,00"})
    assert old["revision"] == 1
    updated = service.save_quote({"titulo": "Legado novo", "valor": "15,00"}, old["id"])
    assert updated["revision"] == 2
    assert updated["reconciled"] is False
    assert records.get(old["id"]).fields["itens"] == "peça manual"


def test_concurrent_structured_edit_only_one_wins_without_lost_update(tmp_path, monkeypatch):
    _, records1, service1 = service_at(tmp_path)
    _, records2, service2 = service_at(tmp_path)
    item = service1.save_quote({"titulo": "Concorrente", "line_items": lines()})
    barrier = Barrier(2, timeout=10)

    for service in (service1, service2):
        original = service._record

        def synchronized(record_id, module_id, label, original=original):
            result = original(record_id, module_id, label)
            barrier.wait()
            return result

        monkeypatch.setattr(service, "_record", synchronized)

    def update(service, suffix):
        try:
            return service.save_quote(
                {"titulo": suffix, "revision": item["revision"], "valor": item["value"]},
                item["id"],
            )
        except QuoteConflictError as exc:
            return exc

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(update, service1, "Editor A")
        b = pool.submit(update, service2, "Editor B")
        results = [a.result(timeout=15), b.result(timeout=15)]
    assert sum(isinstance(result, QuoteConflictError) for result in results) == 1
    final = BusinessWorkflowService(
        settings=service1.settings, record_service=records1
    ).list_quotes()[0]
    assert final["revision"] == 2
    assert final["title"] in ("Editor A", "Editor B")
    assert final["reconciled"] is True


def test_http_patch_requires_revision_for_structured_returns_409(tmp_path):
    settings, records, service = service_at(tmp_path)
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    headers = {"Authorization": "Bearer quotes-cas-token"}
    with TestClient(app) as client:
        post = client.post(
            "/api/v1/quotes",
            headers=headers,
            json={"title": "API concorrente", "line_items": lines()},
        )
        assert post.status_code == 201, post.text
        record = post.json()["item"]
        wrong = client.patch(
            f"/api/v1/quotes/{record['id']}",
            headers=headers,
            json={"title": "Sem revisão", "value": record["value"]},
        )
        assert wrong.status_code == 409
        good = client.patch(
            f"/api/v1/quotes/{record['id']}",
            headers=headers,
            json={"title": "Atualizado", "value": record["value"], "revision": record["revision"]},
        )
        assert good.status_code == 200, good.text
        assert good.json()["item"]["revision"] == record["revision"] + 1
        stale = client.patch(
            f"/api/v1/quotes/{record['id']}",
            headers=headers,
            json={
                "title": "Sobrescreve?",
                "value": record["value"],
                "revision": record["revision"],
            },
        )
        assert stale.status_code == 409
    assert records.get(record["id"]).title == "Atualizado"
