"""E4.3.3b: página SQL da agenda, sem perda de registros nem permissão."""

from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from core.agenda import AgendaService
from core.business_records import BusinessRecord, BusinessRecordService
from core.web_api.agenda import agenda_view


@pytest.fixture
def services(tmp_path):
    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    agenda = AgendaService(record_service=records)
    for name, when, status in (
        ("Aula A", "09/10/2026 09:00", "Agendado"),
        ("Reuniao B", "2026-10-09T09:00", "Confirmado"),
        ("Aula C", "09/10/26 12:00", "Concluido"),
        ("Aula D", "09/10/2026 às 15:30", "Remarcar"),
        ("Visitante E", "10/10/2026 10:00", "Cancelado"),
        ("Ruim", "31/02/2026 10:00", "Agendado"),
    ):
        records.save_record(
            "agenda",
            name,
            {
                "data_hora": when,
                "status": status,
                "cliente": "Clínica Escola",
                "observacoes": "Ação local",
            },
        )
    records.save_record("customers", "Registro privado", {"data_hora": "09/10/2026 10:00"})
    return records, agenda


def test_all_pages_reproduce_full_legacy_list_including_ties(services):
    _, agenda = services
    expected = [e.id for e in agenda.list_events(include_done=True)]
    pages = []
    for offset in (0, 2, 4):
        page = agenda.list_events_page(limit=2, offset=offset)
        pages.extend(e.id for e in page["items"])
        assert page["offset"] == offset
        assert page["limit"] == 2
        assert page["metrics"] == {"total": 5, "active": 3}
        assert page["has_more"] is (offset < 4)
    assert pages == expected
    assert agenda.list_events_page(limit=2, offset=99)["items"] == []


def test_search_status_and_inclusive_range_keep_global_totals(services):
    _, agenda = services
    view = agenda.list_events_page(
        search="AULA", start=date(2026, 10, 9), end=date(2026, 10, 9), limit=2, count_matches=True
    )
    assert [event.title for event in view["items"]] == ["Aula A", "Aula C"]
    assert view["filtered_count"] == 3
    assert view["has_more"] is True
    assert view["metrics"] == {"total": 5, "active": 3}
    assert [
        e.title
        for e in agenda.list_events_page(search="CLÍNICA", status="Concluido", count_matches=True)[
            "items"
        ]
    ] == ["Aula C"]
    assert [
        e.title
        for e in agenda.list_events_page(
            start=date(2026, 10, 9), end=date(2026, 10, 9), include_done=False, limit=50
        )["items"]
    ] == ["Aula A", "Reuniao B", "Aula D"]


def test_page_does_not_materialize_all_records(services, monkeypatch):
    records, agenda = services
    monkeypatch.setattr(
        records,
        "list_by_module",
        lambda *args: pytest.fail("materialização completa inesperada"),
    )
    original = BusinessRecord.from_dict.__func__
    converted = []

    def tracking(cls, data):
        converted.append(data["id"])
        return original(cls, data)

    monkeypatch.setattr(BusinessRecord, "from_dict", classmethod(tracking))
    page = agenda.list_events_page(limit=2)
    assert len(page["items"]) == 2
    assert len(converted) == 2


def test_invalid_ranges_fail_before_opening_database(services, monkeypatch):
    records, agenda = services
    monkeypatch.setattr(
        records, "read_agenda_page", lambda **kwargs: pytest.fail("consulta inesperada")
    )
    with pytest.raises(ValueError):
        agenda.list_events_page(start=date(2026, 10, 10), end=date(2026, 10, 9))
    with pytest.raises(ValueError):
        agenda.list_events_page(start=date(2026, 10, 10))
    with pytest.raises(ValueError):
        agenda.list_events_page(limit=2, offset=-1)


@pytest.mark.asyncio
async def test_http_view_metadata_and_validation(services):
    _, agenda = services

    class FakeRequest:
        app = SimpleNamespace(state=SimpleNamespace(agenda_service=agenda))

        async def is_disconnected(self):
            return False

    request = FakeRequest()
    result = await agenda_view(
        request,
        search="aula",
        status="",
        start="09/10/2026",
        end="09/10/2026",
        include_done=True,
        limit=2,
        offset=0,
        count_matches=True,
    )
    assert result["ok"] is True
    assert result["count"] == 2
    assert result["metrics"]["total"] == 5
    assert result["filtered_count"] == 3
    assert result["has_more"] is True
    assert result["next_offset"] == 2
    with pytest.raises(HTTPException) as exc:
        await agenda_view(
            request,
            search="",
            status="",
            start="09/10/2026",
            end="",
            include_done=True,
            limit=2,
            offset=0,
            count_matches=False,
        )
    assert exc.value.status_code == 422


def test_page_respects_turn_grant_and_principal(services, tmp_path):
    from core.module_access_context import bind_module_access, preflight_access
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings

    _, agenda = services
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "config-data")
    with bind_principal(Principal("reader", "user", (("agenda", ("read",)),))):
        denied = preflight_access("liste agenda", settings=settings, scope="page")
        with bind_module_access(denied), pytest.raises(PermissionError):
            agenda.list_events_page(limit=1)
        allowed = preflight_access(
            "acesse agenda e liste os compromissos", settings=settings, scope="page"
        )
        with bind_module_access(allowed):
            assert len(agenda.list_events_page(limit=1)["items"]) == 1
    with (
        bind_principal(Principal("restricted", "user", permissions=(("agenda", ()),))),
        pytest.raises(PermissionError),
    ):
        agenda.list_events_page(limit=1)


def test_page_and_metrics_use_same_wal_snapshot_when_writer_commits(tmp_path, monkeypatch):
    from threading import Event, Thread

    import core.agenda_pages as agenda_pages

    path = tmp_path / "business_records.json"
    reader_records = BusinessRecordService(data_file=path)
    writer_records = BusinessRecordService(data_file=path)
    reader_records.save_record("agenda", "antes", {"data_hora": "09/10/2026 10:00"})
    entered = Event()
    release = Event()
    original = agenda_pages.parse_agenda_datetime

    def waiting_parser(value, *, today=None):
        if not entered.is_set():
            entered.set()
            if not release.wait(10):
                raise TimeoutError("Escritor WAL não terminou")
        return original(value, today=today)

    monkeypatch.setattr(agenda_pages, "parse_agenda_datetime", waiting_parser)
    result = {}

    def read():
        try:
            result["page"] = AgendaService(record_service=reader_records).list_events_page(limit=50)
        except BaseException as exc:
            result["error"] = exc

    worker = Thread(target=read, daemon=True)
    worker.start()
    try:
        assert entered.wait(5)
        writer_records.save_record("agenda", "depois", {"data_hora": "09/10/2026 11:00"})
    finally:
        release.set()
        worker.join(timeout=10)
    assert not worker.is_alive()
    assert "error" not in result, str(result.get("error"))
    page = result["page"]
    assert page["metrics"]["total"] == 1
    assert [item.title for item in page["items"]] == ["antes"]
    later = AgendaService(record_service=reader_records).list_events_page(limit=50)
    assert later["metrics"]["total"] == 2
    assert [item.title for item in later["items"]] == ["antes", "depois"]
