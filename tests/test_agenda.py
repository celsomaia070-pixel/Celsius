from datetime import date, datetime, timedelta

import pytest

from core.agenda import AgendaService, agenda_date_range, parse_agenda_datetime
from core.business_records import BusinessRecordService


class TestAgendaService:
    def test_parses_common_local_dates(self):
        parsed = parse_agenda_datetime("31/07/2026 14:30")

        assert parsed == datetime(2026, 7, 31, 14, 30)

    def test_parses_time_using_today(self):
        parsed = parse_agenda_datetime("09:15", today=date(2026, 7, 29))

        assert parsed == datetime(2026, 7, 29, 9, 15)

    def test_lists_upcoming_agenda_records(self, tmp_path):
        records = BusinessRecordService(data_file=tmp_path / "business_records.json")
        service = AgendaService(record_service=records)
        now = datetime(2026, 7, 29, 10, 0)

        records.save_record(
            "agenda",
            title="Consulta com cliente",
            fields={
                "titulo": "Consulta com cliente",
                "data_hora": "29/07/2026 11:00",
                "cliente": "Cliente A",
                "status": "Agendado",
            },
        )

        upcoming = service.upcoming(now=now, days=1)

        assert len(upcoming) == 1
        assert upcoming[0].title == "Consulta com cliente"
        assert upcoming[0].customer == "Cliente A"

    def test_due_reminder_is_marked_once(self, tmp_path):
        records = BusinessRecordService(data_file=tmp_path / "business_records.json")
        service = AgendaService(record_service=records)
        now = datetime(2026, 7, 29, 10, 0)
        record = records.save_record(
            "agenda",
            title="Reuniao de estoque",
            fields={
                "titulo": "Reuniao de estoque",
                "data_hora": (now + timedelta(minutes=10)).strftime("%d/%m/%Y %H:%M"),
                "lembrete_minutos": "15",
                "status": "Agendado",
            },
        )

        reminders = service.due_reminders(now=now)

        assert [event.id for event in reminders] == [record.id]
        assert service.mark_reminded(record.id, when=now) is True
        assert service.due_reminders(now=now) == []

    def test_prompt_context_exposes_agenda_to_llm(self, tmp_path):
        records = BusinessRecordService(data_file=tmp_path / "business_records.json")
        service = AgendaService(record_service=records)
        records.save_record(
            "agenda",
            title="Visita tecnica",
            fields={
                "titulo": "Visita tecnica",
                "data_hora": "30/07/2026 15:00",
                "local": "Cliente Maia",
                "status": "Confirmado",
            },
        )

        context = service.prompt_context(now=datetime(2026, 7, 29, 10, 0))

        assert "Agenda Local" in context
        assert "Visita tecnica" in context
        assert "Cliente Maia" in context


@pytest.mark.parametrize(
    "period,start,end",
    [
        ("hoje", date(2026, 10, 9), date(2026, 10, 9)),
        ("amanhã", date(2026, 10, 10), date(2026, 10, 10)),
        ("esta_semana", date(2026, 10, 5), date(2026, 10, 11)),
        ("este_mes", date(2026, 10, 1), date(2026, 10, 31)),
    ],
)
def test_civil_ranges_have_explicit_calendar_boundaries(period, start, end):
    assert agenda_date_range(period, today=date(2026, 10, 9)) == (start, end)


def test_month_range_handles_leap_year_and_tomorrow_changes_year():
    assert agenda_date_range("este_mes", today=date(2024, 2, 29)) == (
        date(2024, 2, 1),
        date(2024, 2, 29),
    )
    assert agenda_date_range("amanha", today=date(2026, 12, 31)) == (
        date(2027, 1, 1),
        date(2027, 1, 1),
    )
    assert agenda_date_range(start="09/10/2026", end="2026-10-16") == (
        date(2026, 10, 9),
        date(2026, 10, 16),
    )


@pytest.mark.parametrize(
    "arguments",
    [
        {"period": "outro"},
        {"period": "hoje", "start": "09/10/2026"},
        {"start": "31/02/2026", "end": "03/03/2026"},
        {"start": "09:15", "end": "09:30"},
        {"start": "2026-10-16", "end": "2026-10-09"},
        {"start": "09/10/2026"},
    ],
)
def test_invalid_ranges_fail_before_reading_private_data(arguments, monkeypatch):
    from ai.tools import _tool_listar_agenda

    monkeypatch.setattr(
        "core.agenda.get_agenda_service", lambda: pytest.fail("leu agenda inválida")
    )
    with pytest.raises(ValueError):
        agenda_date_range(**arguments)
    result = _tool_listar_agenda(
        periodo=arguments.get("period", ""),
        data_inicio=arguments.get("start", ""),
        data_fim=arguments.get("end", ""),
    )
    assert not result.ok and result.error.code.value == "validation"


def test_agenda_period_is_inclusive_and_tool_keeps_references_private(tmp_path, monkeypatch):
    from ai.tools import _tool_listar_agenda

    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    service = AgendaService(record_service=records)
    ids = {}
    for label, timestamp, status in (
        ("Início", "09/10/2026 00:00", "Agendado"),
        ("Fim", "10/10/2026 23:59:59", "Confirmado"),
        ("Fora", "11/10/2026 00:00", "Agendado"),
        ("Cancelado", "09/10/2026 12:00", "Cancelado"),
    ):
        ids[label] = records.save_record(
            "agenda", label, {"data_hora": timestamp, "status": status}
        ).id
    monkeypatch.setattr("core.agenda.get_agenda_service", lambda: service)
    result = _tool_listar_agenda(data_inicio="2026-10-09", data_fim="2026-10-10")
    assert result.ok and "Início" in str(result) and "Fim" in str(result)
    assert "Fora" not in str(result) and "Cancelado" not in str(result)
    assert ids["Início"] not in str(result) and ids["Início"] in result.model_content
    assert "Cancelado" in str(
        _tool_listar_agenda(todos=True, data_inicio="2026-10-09", data_fim="2026-10-10")
    )
    assert "Fora" not in str(
        _tool_listar_agenda(todos=True, data_inicio="2026-10-09", data_fim="2026-10-10")
    )


def test_agenda_iteration_checks_cancel_between_records(tmp_path, monkeypatch):
    from core.operation_control import OperationCancelled

    records = BusinessRecordService(data_file=tmp_path / "business_records.json")
    service = AgendaService(record_service=records)
    for index in range(3):
        records.save_record("agenda", str(index), {"data_hora": "09/10/2026 12:00"})
    calls = 0

    def cancel():
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OperationCancelled()

    monkeypatch.setattr("core.agenda.check_control", cancel)
    with pytest.raises(OperationCancelled):
        service.list_events_between(date(2026, 10, 9), date(2026, 10, 10))
    assert calls == 2
