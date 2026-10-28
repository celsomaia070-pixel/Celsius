"""Regressoes da consulta SQL da agenda com dados e WAL isolados."""

from datetime import date

import pytest

from core.agenda import AgendaService
from core.business_records import BusinessRecord, BusinessRecordService


@pytest.fixture
def services(tmp_path):
    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    return records, AgendaService(record_service=records)


def test_sql_range_matches_legacy_python_semantics_and_module_scope(services):
    records, agenda = services
    for title, moment, status in (
        ("inicio", "09/10/2026 00:00", "Agendado"),
        ("fim", "2026-10-09T23:59:59", "Confirmado"),
        ("ano_curto", "09/10/26 14:00", "Agendado"),
        ("sem_zero", "9/10/2026 7:05", "Agendado"),
        ("com_as", "09/10/2026 às 08:10", "Remarcar"),
        ("feito", "09/10/2026 09:00", "Concluido"),
        ("cancelado", "09/10/2026 09:00", "Cancelado"),
        ("invalido", "31/02/2026 10:00", "Agendado"),
        ("fora", "2026-10-10 00:00:00", "Agendado"),
    ):
        records.save_record("agenda", title, {"data_hora": moment, "status": status})
    records.save_record("customers", "cliente protegido", {"data_hora": "09/10/2026 12:00"})
    start = end = date(2026, 10, 9)
    for include_done in (False, True):
        expected = [
            event.id
            for event in agenda.list_events(include_done=include_done)
            if start <= event.starts_at.date() <= end
        ]
        result = [
            event.id for event in agenda.list_events_between(start, end, include_done=include_done)
        ]
        assert result == expected
    assert [event.title for event in agenda.list_events_between(start, end)] == [
        "inicio",
        "sem_zero",
        "com_as",
        "ano_curto",
        "fim",
    ]


def test_sql_reads_only_matching_payloads_without_full_module_materialization(
    services, monkeypatch
):
    records, agenda = services
    for index in range(80):
        records.save_record(
            "agenda",
            f"fora_{index}",
            {"data_hora": "10/10/2026 12:00", "status": "Agendado"},
        )
    inside = records.save_record("agenda", "dentro", {"data_hora": "09/10/2026 15:00"})

    def must_not_load_all(*args, **kwargs):
        pytest.fail("listagem completa inesperada")

    monkeypatch.setattr(records, "list_by_module", must_not_load_all)
    original = BusinessRecord.from_dict.__func__
    decoded = []

    def counting(cls, payload):
        decoded.append(payload["id"])
        return original(cls, payload)

    monkeypatch.setattr(BusinessRecord, "from_dict", classmethod(counting))
    result = agenda.list_events_between(date(2026, 10, 9), date(2026, 10, 9))
    assert [event.id for event in result] == [inside.id]
    assert decoded == [inside.id]


def test_sql_time_only_preserves_relative_today_and_invalid_dates(services):
    records, agenda = services
    today = date.today()
    records.save_record("agenda", "hora", {"data_hora": "09:15"})
    records.save_record("agenda", "data invalida", {"data_hora": "31/02/2026"})
    events = agenda.list_events_between(today, today)
    assert [(e.title, e.starts_at.date()) for e in events] == [("hora", today)]


def test_sql_rejects_inverted_range_before_opening_store(services, monkeypatch):
    records, agenda = services
    monkeypatch.setattr(
        records, "list_agenda_in_range", lambda *a, **kw: pytest.fail("store abriu")
    )
    with pytest.raises(ValueError, match="data final"):
        agenda.list_events_between(date(2026, 10, 10), date(2026, 10, 9))


def test_sql_range_requires_explicit_grant_and_account_permission(services, tmp_path):
    from core.module_access_context import bind_module_access, preflight_access
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings

    records, agenda = services
    records.save_record("agenda", "autorizado", {"data_hora": "09/10/2026 15:00"})
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "settings-data")
    allowed_user = Principal("reader", "user", (("agenda", ("read",)),))
    day = date(2026, 10, 9)
    with bind_principal(allowed_user):
        no_grant = preflight_access("liste os compromissos", settings=settings, scope="sql")
        with bind_module_access(no_grant), pytest.raises(PermissionError):
            agenda.list_events_between(day, day)
        granted = preflight_access(
            "acesse agenda e liste os compromissos", settings=settings, scope="sql"
        )
        assert granted is not None and not granted.denial
        with bind_module_access(granted):
            assert [event.title for event in agenda.list_events_between(day, day)] == ["autorizado"]

    revoked = Principal("reader-revoked", "user", permissions=(("agenda", ()),))
    with bind_principal(revoked):
        no_permission = preflight_access(
            "acesse agenda e liste os compromissos", settings=settings, scope="sql"
        )
        with bind_module_access(no_permission), pytest.raises(PermissionError):
            agenda.list_events_between(day, day)
