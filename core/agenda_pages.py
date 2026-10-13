"""Leitura paginada de agenda sem materializar a coleção empresarial completa."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache

from core.agenda import parse_agenda_datetime
from core.business_records import BusinessRecord
from core.operation_control import check_control
from core.query_page import RECORD_ORDER_SQL, QueryPage, page_bounds

_START_EXPR = "celsius_agenda_start(json_extract(payload, '$.fields.data_hora'))"
_STATUS_EXPR = "COALESCE(NULLIF(TRIM(json_extract(payload, '$.fields.status')), ''), 'Agendado')"
_SEARCH_COLUMNS = (
    "$.title",
    "$.fields.cliente",
    "$.fields.responsavel",
    "$.fields.local",
    "$.fields.observacoes",
)


@dataclass(frozen=True)
class AgendaPageRows:
    page: QueryPage[BusinessRecord]
    total: int
    active: int
    filtered_count: int | None


def read_agenda_page(
    connection,
    *,
    search: str = "",
    status: str = "",
    start: date | None = None,
    end: date | None = None,
    include_done: bool = True,
    limit: int = 50,
    offset: int = 0,
    count_matches: bool = False,
) -> AgendaPageRows:
    """Totais e página no mesmo snapshot WAL; os filtros usam apenas agenda."""
    if (start is None) != (end is None):
        raise ValueError("Informe as duas datas do intervalo.")
    if start is not None and end is not None and end < start:
        raise ValueError("A data final deve ser igual ou posterior à inicial.")
    limit, offset = page_bounds(limit, offset)
    reference_day = date.today()

    # Cache somente nesta leitura; nenhum valor privado persiste entre pedidos.
    @lru_cache(maxsize=4096)
    def parse_start(value):
        parsed = parse_agenda_datetime(value if isinstance(value, str) else "", today=reference_day)
        return parsed.isoformat(sep=" ") if parsed else None

    connection.create_function("celsius_agenda_start", 1, parse_start, deterministic=True)
    # Um único BEGIN mantém indicadores e página no mesmo snapshot.
    connection.execute("BEGIN")
    base = "module_id = 'agenda' AND " + _START_EXPR + " IS NOT NULL"
    totals = connection.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(CASE WHEN "  # nosec B608
        + _STATUS_EXPR
        + " NOT IN ('Concluido', 'Cancelado') THEN 1 ELSE 0 END), 0) AS active "
        + "FROM business_records WHERE "
        + base
    ).fetchone()
    clauses = [base]
    arguments: list[str] = []
    if not include_done:
        clauses.append(_STATUS_EXPR + " NOT IN ('Concluido', 'Cancelado')")
    if status:
        clauses.append(_STATUS_EXPR + " = ?")
        arguments.append(status)
    if start is not None and end is not None:
        clauses.append(_START_EXPR + " BETWEEN ? AND ?")
        arguments.extend((start.isoformat() + " 00:00:00", end.isoformat() + " 23:59:59.999999"))
    term = search.strip().lower()
    if term:
        clauses.append(
            "("
            + " OR ".join(
                "instr(celsius_lower(COALESCE(json_extract(payload, '" + key + "'), '')), ?) > 0"
                for key in _SEARCH_COLUMNS
            )
            + ")"
        )
        arguments.extend([term] * len(_SEARCH_COLUMNS))
    where = " AND ".join(clauses)
    filtered_count = None
    if count_matches:
        filtered_count = int(
            connection.execute(
                "SELECT COUNT(*) FROM business_records WHERE " + where,
                arguments,  # nosec B608
            ).fetchone()[0]
        )
    rows = connection.execute(
        "SELECT payload FROM business_records WHERE "  # nosec B608
        + where
        + " ORDER BY "
        + _START_EXPR
        + " ASC, "
        + RECORD_ORDER_SQL
        + " LIMIT ? OFFSET ?",
        (*arguments, limit + 1, offset),
    )
    payloads = []
    for row in rows:
        check_control()
        payloads.append(row["payload"])
    check_control()
    return AgendaPageRows(
        QueryPage(
            [BusinessRecord.from_dict(json.loads(value)) for value in payloads[:limit]],
            offset,
            limit,
            len(payloads) > limit,
        ),
        int(totals["total"]),
        int(totals["active"]),
        filtered_count,
    )
