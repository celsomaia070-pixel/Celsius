"""Contrato HTTP de páginas da agenda, preservando o endpoint legado."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.agenda import AgendaService
from core.business_records import BusinessRecordService
from core.web_api.agenda import router


def test_http_agenda_page_and_legacy_endpoint_stay_compatible(tmp_path):
    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    service = AgendaService(record_service=records)
    for index in range(5):
        records.save_record(
            "agenda",
            f"Aula {index}",
            {"data_hora": f"09/10/2026 09:0{index}", "status": "Agendado"},
        )
    app = FastAPI()
    app.state.agenda_service = service
    app.include_router(router)
    client = TestClient(app)
    page = client.get("/agenda/view", params={"limit": 2, "offset": 2}).json()
    assert page["ok"] and page["count"] == 2
    assert page["metrics"] == {"total": 5, "active": 5}
    assert page["has_more"] is True
    assert page["next_offset"] == 4
    assert [item["title"] for item in page["items"]] == ["Aula 2", "Aula 3"]

    old = client.get("/agenda").json()
    assert old["count"] == 5
    assert "metrics" not in old and "has_more" not in old
    assert [item["id"] for item in old["items"]] == [
        item.id for item in service.list_events(include_done=True)
    ]

    filtered = client.get(
        "/agenda/view",
        params={
            "search": "aula",
            "start": "09/10/2026",
            "end": "09/10/2026",
            "count_matches": "true",
            "limit": 2,
            "offset": 4,
        },
    ).json()
    assert filtered["filtered_count"] == 5
    assert filtered["has_more"] is False
    assert filtered["count"] == 1


def test_http_rejects_invalid_query_before_service(tmp_path, monkeypatch):
    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    service = AgendaService(record_service=records)
    monkeypatch.setattr(
        service,
        "list_events_page",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("leu base")),
    )
    app = FastAPI()
    app.state.agenda_service = service
    app.include_router(router)
    client = TestClient(app)
    for params in (
        {"limit": 0},
        {"limit": 201},
        {"offset": -1},
        {"start": "09/10/2026"},
        {"start": "31/02/2026", "end": "01/03/2026"},
        {"start": "10/10/2026", "end": "09/10/2026"},
    ):
        result = client.get("/agenda/view", params=params)
        assert result.status_code == 422, params
