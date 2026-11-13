"""Relatório de propostas/orçamentos locais: sem editar fontes nem inventar valores."""

from __future__ import annotations

import os
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.file_security import restrict_private_file
from core.operation_control import check_control

MAX_QUOTES = 5000
HEADERS = (
    "Número",
    "Orçamento",
    "Cliente",
    "Situação",
    "Valor informado (R$)",
    "Itens conciliados",
    "Validade",
    "Vencido",
    "Responsável",
    "Cadastrado em",
)
MONEY = Decimal("0.01")


def _safe_text(value: Any) -> str:
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


def _reported_amount(quote: dict[str, Any]) -> Decimal | None:
    """Ausência de preço continua ausente; zero nunca é inventado como cotação."""
    if not str(quote.get("value") or "").strip() and not quote.get("reconciled"):
        return None
    try:
        amount = Decimal(str(quote["total_exact"]))
        if not amount.is_finite() or amount < 0 or amount.as_tuple().exponent < -2:
            raise ValueError("Valor de orçamento inválido para relatório.")
        return amount.quantize(MONEY)
    except (KeyError, InvalidOperation, TypeError, OverflowError) as exc:
        raise ValueError("Valor de orçamento inválido para relatório.") from exc


def write_quotes_workbook(quotes: Sequence[dict[str, Any]], destination: Path) -> int:
    """Gera XLSX integral de registros autorizados; não altera propostas."""
    if not quotes:
        raise ValueError("Não há orçamentos cadastrados para exportar.")
    if len(quotes) > MAX_QUOTES:
        raise ValueError(f"Mais de {MAX_QUOTES} orçamentos; exportação parcial proibida.")
    target = Path(destination)
    if target.suffix.lower() != ".xlsx" or target.exists():
        raise ValueError("Relatório exige novo arquivo XLSX.")
    if (
        not target.parent.is_dir()
        or target.parent.is_symlink()
        or getattr(os.path, "isjunction", lambda _path: False)(target.parent)
    ):
        raise ValueError("Pasta de relatório inválida.")

    book = Workbook()
    summary = book.active
    summary.title = "Resumo"
    details = book.create_sheet("Orçamentos")
    details.append(HEADERS)
    approved_count = draft_count = with_value = unvalued_count = unreconciled_count = 0
    amount_total = amount_approved = Decimal("0.00")
    for quote in sorted(
        quotes,
        key=lambda item: (str(item.get("number", "")).casefold(), str(item.get("id", ""))),
    ):
        check_control()
        status = str(quote.get("status") or "").strip().casefold()
        approved_count += status == "aprovado"
        draft_count += status == "rascunho"
        unreconciled_count += not bool(quote.get("reconciled"))
        amount = _reported_amount(quote)
        if amount is None:
            unvalued_count += 1
        else:
            with_value += 1
            amount_total += amount
            if status == "aprovado":
                amount_approved += amount
        details.append(
            (
                _safe_text(quote.get("number")),
                _safe_text(quote.get("title")),
                _safe_text(quote.get("customer")),
                _safe_text(quote.get("status")),
                float(amount) if amount is not None else None,
                "Sim" if quote.get("reconciled") else "Não",
                _safe_text(quote.get("valid_until")),
                "Sim" if quote.get("expired") else "Não",
                _safe_text(quote.get("responsible")),
                _safe_text(quote.get("created_at")),
            )
        )
        details.cell(details.max_row, 5).number_format = "#,##0.00"
        for i in (1, 2, 3, 4, 6, 7, 8, 9, 10):
            details.cell(details.max_row, i).data_type = "s"
    for cell in details[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
        cell.alignment = Alignment(wrap_text=True)
    for i, width in enumerate((22, 41, 35, 22, 27, 21, 22, 15, 25, 25), 1):
        details.column_dimensions[get_column_letter(i)].width = width
    details.freeze_panes = "A2"
    details.auto_filter.ref = details.dimensions

    summary.append(("Indicador", "Valor"))
    rows = (
        ("Orçamentos cadastrados", len(quotes)),
        ("Propostas aprovadas", approved_count),
        ("Propostas em rascunho", draft_count),
        ("Orçamentos com valor informado", with_value),
        ("Orçamentos sem valor informado", unvalued_count),
        ("Sem itens conciliados", unreconciled_count),
        ("Total informado (R$)", float(amount_total)),
        ("Total aprovado informado (R$)", float(amount_approved)),
    )
    for label, value in rows:
        check_control()
        summary.append((label, value))
    for cell in summary[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
    for i in (8, 9):
        summary.cell(i, 2).number_format = "#,##0.00"
    summary.column_dimensions["A"].width = 39
    summary.column_dimensions["B"].width = 23
    summary.freeze_panes = "A2"
    summary.auto_filter.ref = summary.dimensions
    check_control()
    book.save(target)
    restrict_private_file(target)
    return len(quotes)
