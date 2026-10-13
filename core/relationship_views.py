"""Página e indicadores da web na mesma leitura, sem montar o cadastro inteiro em Python."""

from dataclasses import dataclass
from typing import Generic, TypeVar

from core.operation_control import check_control
from core.query_page import RECORD_ORDER_SQL, QueryPage, controlled_query, page_bounds

T = TypeVar("T")


@dataclass
class RelationshipView(Generic[T]):
    page: QueryPage[T]
    metrics: dict[str, int]
    filtered_count: int | None


# A ordem reproduz Object.values do DTO da web, inclusive busca entre campos adjacentes.
_CUSTOMER_COLUMNS = (
    ("id", "$.id", ""),
    ("name", "$.title", ""),
    ("customer_type", "$.fields.tipo", "Outro"),
    ("document", "$.fields.documento", ""),
    ("contact", "$.fields.contato", ""),
    ("phone", "$.fields.telefone", ""),
    ("email", "$.fields.email", ""),
    ("address", "$.fields.endereco", ""),
    ("segment", "$.fields.segmento", ""),
    ("responsible", "$.fields.responsavel", ""),
    ("status", "$.fields.status", "Ativo"),
    ("notes", "$.fields.observacoes", ""),
    ("created_at", "$.created_at", ""),
    ("updated_at", "$.updated_at", ""),
)
_SUPPLIER_COLUMNS = (
    ("id", "$.id", ""),
    ("name", "$.nome", ""),
    ("contact", "$.contato", ""),
    ("phone", "$.telefone", ""),
    ("email", "$.email", ""),
    ("category", "$.categoria", ""),
    ("document", "$.documento", ""),
    ("products", "$.produtos", ""),
    ("payment_terms", "$.prazo_pagamento", ""),
    ("lead_time_days", "$.lead_time_dias", ""),
    ("status", "$.status", "Ativo"),
    ("notes", "$.observacoes", ""),
    ("created_at", "$.created_at", ""),
    ("updated_at", "$.updated_at", ""),
)


def _view_sql(kind: str, timestamp: str):
    if kind == "customers":
        columns, table, source = _CUSTOMER_COLUMNS, "business_records", " WHERE module_id = ?"
    elif kind == "suppliers":
        columns, table, source = _SUPPLIER_COLUMNS, "suppliers", ""
    else:
        raise ValueError("Visualização empresarial não reconhecida.")
    expressions, arguments = [], []
    for name, path, default in columns:
        if name in {"created_at", "updated_at"}:
            expression = f"COALESCE(NULLIF(json_extract(payload, '{path}'), ''), ?)"
            arguments.append(timestamp)
        else:
            # Ausência e null explícito são distintos no fields.get usado pelo DTO.
            expression = (
                f"CASE WHEN json_type(payload, '{path}') IS NULL THEN '{default}' "
                f"ELSE json_extract(payload, '{path}') END"
            )
        expressions.append(f'{expression} AS "{name}"')
    if kind == "customers":
        arguments.append(kind)
    cte = (
        "WITH displayed AS (SELECT payload, rowid AS rowid, "
        + ", ".join(expressions)
        + f" FROM {table}{source}) "
    )
    haystack = " || ' ' || ".join(f"COALESCE(CAST(\"{name}\" AS TEXT), '')" for name, *_ in columns)
    return cte, haystack, arguments


def _read_view(
    connection,
    kind: str,
    timestamp: str,
    *,
    search: str = "",
    status: str = "",
    limit: int = 50,
    offset: int = 0,
    count_matches: bool = False,
) -> RelationshipView[str]:
    limit, offset = page_bounds(limit, offset)
    cte, haystack, base_arguments = _view_sql(kind, timestamp)
    filters, arguments = [], []
    if search.strip():
        filters.append(f"instr(celsius_lower({haystack}), ?) > 0")
        arguments.append(search.strip().lower())
    if status:
        filters.append('"status" = ? COLLATE BINARY')
        arguments.append(status)
    where = " AND ".join(filters) or "1"
    # A navegação usa has_more; contar busca livre exige outra varredura do texto completo.
    counted = not search.strip() or count_matches
    count_sql = f"COALESCE(sum(CASE WHEN {where} THEN 1 ELSE 0 END), 0)" if counted else "NULL"
    profile = "segment" if kind == "customers" else "category"
    order = RECORD_ORDER_SQL if kind == "customers" else 'celsius_lower("name"), rowid ASC'
    with controlled_query(connection):
        # SELECTs separados precisam de BEGIN para compartilhar o snapshot sob escritores WAL.
        if not connection.in_transaction:
            connection.execute("BEGIN")
        metrics = connection.execute(
            cte
            + "SELECT count(*) AS total, "  # nosec B608
            + "COALESCE(sum(COALESCE(status, 'Ativo') != 'Inativo'), 0) AS active, "
            + "COALESCE(sum(COALESCE(phone, '') != '' OR COALESCE(email, '') != '' "
            + "OR COALESCE(contact, '') != ''), 0) AS contactable, "
            + f"COALESCE(sum(COALESCE({profile}, '') != ''), 0) AS profiled, "
            + f"{count_sql} AS filtered_count "
            + "FROM displayed",
            (*base_arguments, *(arguments if counted else ())),
        ).fetchone()
        check_control()
        rows = connection.execute(
            cte + f"SELECT payload FROM displayed WHERE {where} ORDER BY {order} LIMIT ? OFFSET ?",  # nosec B608
            (*base_arguments, *arguments, limit + 1, offset),
        ).fetchall()
    return RelationshipView(
        QueryPage([row["payload"] for row in rows[:limit]], offset, limit, len(rows) > limit),
        {key: int(metrics[key]) for key in ("total", "active", "contactable", "profiled")},
        int(metrics["filtered_count"]) if metrics["filtered_count"] is not None else None,
    )
