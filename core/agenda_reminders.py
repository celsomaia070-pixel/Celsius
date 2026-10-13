"""Filtro SQL de avisos da agenda, preservando a semântica de alerta existente."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from functools import lru_cache

from core.agenda import (
    ACTIVE_AGENDA_STATUSES,
    DEFAULT_REMINDER_MINUTES,
    _parse_int,
    parse_agenda_datetime,
)
from core.business_records import BusinessRecord
from core.operation_control import check_control
from core.query_page import RECORD_ORDER_SQL

_START_SQL = "celsius_agenda_start(json_extract(payload, '$.fields.data_hora'))"


def read_due_agenda_records(connection, *, now: datetime) -> list[BusinessRecord]:
    """Sem corte temporal arbitrário nem LIMIT: nenhum aviso elegível é omitido."""
    reference_day = date.today()

    @lru_cache(maxsize=4096)
    def start(raw):
        return parse_agenda_datetime(raw if isinstance(raw, str) else "", today=reference_day)

    def sql_start(raw):
        value = start(raw)
        return value.isoformat(sep=" ") if value else None

    def sql_due(raw, minutes):
        value = start(raw)
        if value is None:
            return 0
        reminder = value - timedelta(minutes=_parse_int(minutes, DEFAULT_REMINDER_MINUTES))
        return int(reminder <= now <= value + timedelta(hours=12))

    def eligible(status, sent):
        # O strip do Python inclui espaços Unicode que o TRIM do SQLite ignora.
        normalized_status = (status if status is not None else "Agendado").strip() or "Agendado"
        return int(normalized_status in ACTIVE_AGENDA_STATUSES and not (sent or "").strip())

    connection.create_function("celsius_agenda_start", 1, sql_start, deterministic=True)
    connection.create_function("celsius_agenda_due", 2, sql_due, deterministic=True)
    connection.create_function("celsius_agenda_eligible", 2, eligible, deterministic=True)
    rows = connection.execute(
        "SELECT payload FROM business_records WHERE module_id = ? "  # nosec B608
        + "AND "
        + "celsius_agenda_eligible(json_extract(payload, '$.fields.status'), "
        + "json_extract(payload, '$.fields.lembrete_enviado_em')) = 1 "
        + "AND celsius_agenda_due("
        + "json_extract(payload, '$.fields.data_hora'), "
        + "json_extract(payload, '$.fields.lembrete_minutos')) = 1 "
        + "ORDER BY "
        + _START_SQL
        + " ASC, "
        + RECORD_ORDER_SQL,
        ("agenda",),
    )
    records = []
    for row in rows:
        check_control()
        records.append(BusinessRecord.from_dict(json.loads(row["payload"])))
    check_control()
    return records
