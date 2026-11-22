"""E4.3.3c: seleção SQL de lembretes sem omitir avisos antigos."""

from datetime import date, datetime, timedelta

import pytest

from core.agenda import ACTIVE_AGENDA_STATUSES, AgendaService
from core.business_records import BusinessRecord, BusinessRecordService


@pytest.fixture
def agenda(tmp_path):
    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    return records, AgendaService(record_service=records)


def previous_due(agenda, *, now):
    """Contrato anterior preservado, sem depender do caminho SQL otimizado."""
    return [
        event
        for event in agenda.list_events()
        if event.status in ACTIVE_AGENDA_STATUSES
        and not event.reminder_sent_at
        and event.reminder_at <= now <= event.starts_at + timedelta(hours=12)
    ]


def test_due_sql_preserves_status_reminded_boundaries_and_legacy_formats(agenda):
    records, service = agenda
    now = datetime(2026, 10, 11, 11, 0)
    fixtures = [
        ("início inclusive", "11/10/2026 11:15", "15", "Agendado", ""),
        ("em horário", "2026-10-11T11:00", "0", "Confirmado", ""),
        ("ano curto", "11/10/26 13:00", "120", "Remarcar", ""),
        ("antecedência de 2 anos", "11/10/2028 11:00", "1052640", "Agendado", ""),
        ("fim 12h", "10/10/2026 23:00", "15", "Agendado", ""),
        ("passou 12h", "10/10/2026 22:59", "15", "Agendado", ""),
        ("ainda cedo", "11/10/2026 12:00", "15", "Agendado", ""),
        ("concluído", "11/10/2026 11:05", "15", "Concluido", ""),
        ("cancelado", "11/10/2026 11:05", "15", "Cancelado", ""),
        ("status externo", "11/10/2026 11:05", "15", "Pendente", ""),
        ("enviado", "11/10/2026 11:05", "15", "Agendado", "11/10/2026 09:00"),
        ("enviado espaços", "11/10/2026 11:05", "15", "Agendado", " 10:00 "),
        ("status vazio", "11/10/2026 11:05", "15", "", ""),
        ("status com NBSP", "11/10/2026 11:05", "15", "\u00a0Agendado\u00a0", ""),
        ("aviso com NBSP", "11/10/2026 11:05", "15", "Agendado", "\u00a0"),
        ("sem antecedência", "11/10/2026 11:05", "-10", "Agendado", ""),
        ("antecedência inválida", "11/10/2026 11:05", "banana", "Agendado", ""),
        ("data inválida", "31/02/2026 10:00", "15", "Agendado", ""),
    ]
    for title, when, minutes, status, sent in fixtures:
        records.save_record(
            "agenda",
            title,
            {
                "data_hora": when,
                "lembrete_minutos": minutes,
                "status": status,
                "lembrete_enviado_em": sent,
            },
        )
    records.save_record(
        "customers",
        "não deve aparecer",
        {"data_hora": "11/10/2026 11:00", "lembrete_minutos": "15"},
    )
    expected = previous_due(service, now=now)
    actual = service.due_reminders(now=now)
    assert [event.id for event in actual] == [event.id for event in expected]
    assert {event.title for event in actual} == {
        "início inclusive",
        "em horário",
        "ano curto",
        "antecedência de 2 anos",
        "fim 12h",
        "status vazio",
        "antecedência inválida",
        "status com NBSP",
        "aviso com NBSP",
    }


def test_reminders_sql_does_not_materialize_all_appointments(agenda, monkeypatch):
    records, service = agenda
    for index in range(90):
        records.save_record(
            "agenda",
            f"futuro {index}",
            {"data_hora": "12/12/2026 10:00", "lembrete_minutos": "15"},
        )
    relevant = records.save_record(
        "agenda",
        "lembrete devido",
        {"data_hora": "11/10/2026 11:10", "lembrete_minutos": "20"},
    )
    monkeypatch.setattr(
        records,
        "list_by_module",
        lambda *args, **kwargs: pytest.fail("lista completa nao pode ser consultada"),
    )
    converted = []
    original = BusinessRecord.from_dict.__func__

    def counting(cls, raw):
        converted.append(raw["id"])
        return original(cls, raw)

    monkeypatch.setattr(BusinessRecord, "from_dict", classmethod(counting))
    result = service.due_reminders(now=datetime(2026, 10, 11, 11, 0))
    assert [event.id for event in result] == [relevant.id]
    assert converted == [relevant.id]


def test_time_only_relative_to_machine_day_matches_previous_behavior(agenda):
    records, service = agenda
    today = date.today()
    now = datetime.combine(today, datetime.min.time()).replace(hour=9)
    records.save_record(
        "agenda",
        "somente hora",
        {"data_hora": "09:10", "lembrete_minutos": "15"},
    )
    assert [event.id for event in service.due_reminders(now=now)] == [
        event.id for event in previous_due(service, now=now)
    ]


def test_mark_reminded_stays_idempotent_and_disappears_from_sql(agenda):
    records, service = agenda
    now = datetime(2026, 10, 11, 11, 0)
    record = records.save_record(
        "agenda",
        "confirmacao",
        {"data_hora": "11/10/2026 11:05", "lembrete_minutos": "15"},
    )
    assert [item.id for item in service.due_reminders(now=now)] == [record.id]
    assert service.mark_reminded(record.id, when=now) is True
    assert service.due_reminders(now=now) == []


def test_due_sql_requires_grant_and_principal_permission(agenda, tmp_path):
    from core.module_access_context import bind_module_access, preflight_access
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings

    records, service = agenda
    records.save_record("agenda", "lembrete", {"data_hora": "11/10/2026 11:05"})
    now = datetime(2026, 10, 11, 11, 0)
    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "config")
    with bind_principal(Principal("reader", "user", (("agenda", ("read",)),))):
        denied = preflight_access("ver lembretes", settings=settings, scope="due")
        with bind_module_access(denied), pytest.raises(PermissionError):
            service.due_reminders(now=now)
        allowed = preflight_access("acesse agenda e ver lembretes", settings=settings, scope="due")
        with bind_module_access(allowed):
            assert len(service.due_reminders(now=now)) == 1
    with (
        bind_principal(Principal("no-agenda", "user", permissions=(("agenda", ()),))),
        pytest.raises(PermissionError),
    ):
        service.due_reminders(now=now)


def test_due_sql_snapshot_stays_consistent_during_wal_writer(tmp_path, monkeypatch):
    from threading import Event, Thread

    import core.agenda_reminders as reminder_sql

    db = tmp_path / "business_records.json"
    reader = BusinessRecordService(data_file=db)
    writer = BusinessRecordService(data_file=db)
    before = reader.save_record(
        "agenda", "antes", {"data_hora": "11/10/2026 11:05", "lembrete_minutos": "15"}
    )
    now = datetime(2026, 10, 11, 11, 0)
    entered, released = Event(), Event()
    original_parser = reminder_sql.parse_agenda_datetime

    def gated_parser(raw, *, today=None):
        if not entered.is_set():
            entered.set()
            if not released.wait(8):
                raise TimeoutError("A transação concorrente não concluiu")
        return original_parser(raw, today=today)

    monkeypatch.setattr(reminder_sql, "parse_agenda_datetime", gated_parser)
    outcome = {}

    def read():
        try:
            outcome["items"] = AgendaService(record_service=reader).due_reminders(now=now)
        except BaseException as error:
            outcome["error"] = error

    thread = Thread(target=read, daemon=True)
    thread.start()
    try:
        assert entered.wait(5)
        writer.save_record(
            "agenda", "depois", {"data_hora": "11/10/2026 11:08", "lembrete_minutos": "15"}
        )
    finally:
        released.set()
        thread.join(10)
    assert not thread.is_alive()
    assert "error" not in outcome, repr(outcome.get("error"))
    assert [item.id for item in outcome["items"]] == [before.id]
    assert len(AgendaService(record_service=reader).due_reminders(now=now)) == 2
