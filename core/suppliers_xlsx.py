"""Relatório Excel de fornecedores locais autorizados; sem mudar cadastros."""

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

MAX_SUPPLIERS = 5000
HEADERS = (
    "Fornecedor",
    "Categoria",
    "Situação",
    "Contato",
    "Telefone",
    "E-mail",
    "Produtos/serviços",
    "Prazo de pagamento",
    "Prazo de entrega (dias)",
    "Cadastrado em",
)


def _safe_text(value: Any) -> str:
    """Retain exact values as text, preventing spreadsheet formula injection."""
    text = str(value or "")
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text


def write_suppliers_workbook(suppliers: Sequence[dict[str, Any]], destination: Path) -> int:
    """Export every authorized supplier and a truthful status summary."""
    if not suppliers:
        raise ValueError("Não há fornecedores cadastrados para exportar.")
    if len(suppliers) > MAX_SUPPLIERS:
        raise ValueError(f"Mais de {MAX_SUPPLIERS} fornecedores; exportação parcial proibida.")
    target = Path(destination)
    if target.suffix.lower() != ".xlsx" or target.exists():
        raise ValueError("Relatório exige novo arquivo XLSX.")
    if (
        not target.parent.is_dir()
        or target.parent.is_symlink()
        or getattr(os.path, "isjunction", lambda _path: False)(target.parent)
    ):
        raise ValueError("Pasta de relatório inválida.")

    workbook = Workbook()
    summary = workbook.active
    summary.title = "Resumo"
    sheet = workbook.create_sheet("Fornecedores")
    sheet.append(HEADERS)
    for item in sorted(
        suppliers, key=lambda row: (str(row.get("name", "")).casefold(), str(row.get("id", "")))
    ):
        check_control()
        sheet.append(
            tuple(
                _safe_text(item.get(key))
                for key in (
                    "name",
                    "category",
                    "status",
                    "contact",
                    "phone",
                    "email",
                    "products",
                    "payment_terms",
                    "lead_time_days",
                    "created_at",
                )
            )
        )
        for cell in sheet[sheet.max_row]:
            cell.data_type = "s"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
        cell.alignment = Alignment(wrap_text=True)
    for index, width in enumerate((37, 25, 20, 30, 22, 33, 43, 27, 26, 25), 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions

    status = Counter(str(item.get("status", "")).strip().casefold() for item in suppliers)
    categories = {
        str(item.get("category", "")).strip().casefold()
        for item in suppliers
        if str(item.get("category", "")).strip()
    }
    summary.append(("Indicador", "Valor"))
    summary_rows = (
        ("Fornecedores cadastrados", len(suppliers)),
        ("Fornecedores ativos", status["ativo"]),
        ("Fornecedores inativos", status["inativo"]),
        ("Demais situações", len(suppliers) - status["ativo"] - status["inativo"]),
        ("Categorias informadas distintas", len(categories)),
    )
    for label, total in summary_rows:
        check_control()
        summary.append((label, total))
    for cell in summary[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
    summary.column_dimensions["A"].width = 38
    summary.column_dimensions["B"].width = 20
    summary.freeze_panes = "A2"
    summary.auto_filter.ref = summary.dimensions
    check_control()
    workbook.save(target)
    restrict_private_file(target)
    return len(suppliers)
