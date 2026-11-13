"""Relatório Excel de clientes locais autorizados; nunca modifica cadastros."""

from __future__ import annotations

import os
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.file_security import restrict_private_file
from core.operation_control import check_control

MAX_CUSTOMERS = 5000
HEADERS = (
    "Cliente",
    "Tipo",
    "Segmento",
    "Situação",
    "Contato",
    "Telefone",
    "E-mail",
    "Responsável",
    "Cadastrado em",
)


def _plain_cell(value: Any) -> str:
    """Ensure names and free-text fields cannot be interpreted as Excel formulas."""
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


def write_customers_workbook(customers: Sequence[dict[str, Any]], destination: Path) -> int:
    """Export a complete, read-only customer snapshot with exact summary counts."""
    if not customers:
        raise ValueError("Não há clientes cadastrados para exportar.")
    if len(customers) > MAX_CUSTOMERS:
        raise ValueError(f"Mais de {MAX_CUSTOMERS} clientes; exportação parcial proibida.")
    target = Path(destination)
    if target.suffix.lower() != ".xlsx" or target.exists():
        raise ValueError("Relatório exige um novo arquivo XLSX.")
    if (
        not target.parent.is_dir()
        or target.parent.is_symlink()
        or getattr(os.path, "isjunction", lambda _path: False)(target.parent)
    ):
        raise ValueError("Pasta de exportação inválida.")

    book = Workbook()
    overview = book.active
    overview.title = "Resumo"
    details = book.create_sheet("Clientes")
    details.append(HEADERS)
    for customer in sorted(
        customers, key=lambda item: (str(item.get("name", "")).casefold(), str(item.get("id", "")))
    ):
        check_control()
        details.append(
            tuple(
                _plain_cell(customer.get(key))
                for key in (
                    "name",
                    "customer_type",
                    "segment",
                    "status",
                    "contact",
                    "phone",
                    "email",
                    "responsible",
                    "created_at",
                )
            )
        )
        for cell in details[details.max_row]:
            cell.data_type = "s"
    for cell in details[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
        cell.alignment = Alignment(wrap_text=True)
    for index, width in enumerate((34, 19, 23, 18, 26, 23, 32, 26, 25), 1):
        details.column_dimensions[get_column_letter(index)].width = width
    details.freeze_panes = "A2"
    details.auto_filter.ref = details.dimensions

    statuses = Counter(str(item.get("status", "")).strip().casefold() for item in customers)
    overview.append(("Indicador", "Valor"))
    indicators = (
        ("Clientes cadastrados", len(customers)),
        ("Clientes ativos", statuses["ativo"]),
        ("Clientes inativos", statuses["inativo"]),
        ("Demais situações", len(customers) - statuses["ativo"] - statuses["inativo"]),
    )
    for label, total in indicators:
        check_control()
        overview.append((label, total))
    for cell in overview[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
    overview.column_dimensions["A"].width = 33
    overview.column_dimensions["B"].width = 18
    overview.freeze_panes = "A2"
    overview.auto_filter.ref = overview.dimensions
    check_control()
    book.save(target)
    restrict_private_file(target)
    return len(customers)
