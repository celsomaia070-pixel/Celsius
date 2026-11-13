"""Exporta o estoque local autorizado para Excel sem alterar registros."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.file_security import restrict_private_file
from core.inventory import ItemEstoque
from core.operation_control import check_control

MAX_ITEMS = 5000
HEADERS = (
    "Item",
    "Categoria",
    "Quantidade",
    "Estoque mínimo",
    "Estoque máximo",
    "Saúde do estoque",
    "Localização",
    "Atualizado em",
)


def _plain_cell(value: object) -> str:
    """Nunca permitir que texto do cadastro vire fórmula no Excel."""
    text = str(value or "")
    if text.startswith(("=", "+", "-", "@", "\t", "\n", "\r")):
        text = "'" + text
    return text


def write_inventory_workbook(
    items: Sequence[ItemEstoque], destination: Path, *, with_summary: bool = False
) -> int:
    """Gera Excel integral e novo; não tenta exportar uma página parcial."""
    if not items:
        raise ValueError("Não há itens no estoque para exportar.")
    if len(items) > MAX_ITEMS:
        raise ValueError(f"Mais de {MAX_ITEMS} itens: exportação parcial proibida.")

    path = Path(destination)
    if path.suffix.lower() != ".xlsx" or path.exists():
        raise ValueError("A exportação exige um novo arquivo XLSX.")
    if (
        not path.parent.is_dir()
        or path.parent.is_symlink()
        or getattr(os.path, "isjunction", lambda _path: False)(path.parent)
    ):
        raise ValueError("Pasta de exportação inválida.")

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Estoque"
    sheet.append(HEADERS)
    for item in sorted(items, key=lambda value: (value.nome.casefold(), value.id)):
        check_control()
        sheet.append(
            (
                _plain_cell(item.nome),
                _plain_cell(item.categoria),
                int(item.quantidade),
                int(item.estoque_min),
                int(item.estoque_max),
                _plain_cell(item.stock_status.label),
                _plain_cell(item.coluna.label),
                _plain_cell(item.updated_at),
            )
        )
        for column in (1, 2, 6, 7, 8):
            sheet.cell(sheet.max_row, column).data_type = "s"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
        cell.alignment = Alignment(wrap_text=True)
    for index, width in enumerate((38, 25, 17, 19, 19, 21, 23, 24), 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    if with_summary:
        # Count all records, not just a paginated preview; no invented values.
        from collections import Counter

        counts = Counter(item.stock_status.value for item in items)
        overview = workbook.create_sheet("Resumo", 0)
        overview.append(("Indicador", "Valor"))
        metrics = (
            ("Itens cadastrados", len(items)),
            ("Unidades em estoque", sum(item.quantidade for item in items)),
            ("Sem estoque", counts["sem_estoque"]),
            ("Estoque crítico", counts["critico"]),
            ("Estoque normal", counts["normal"]),
            ("Acima do máximo", counts["excesso"]),
            ("Itens para reposição", sum(item.precisa_repor for item in items)),
        )
        for label, value in metrics:
            check_control()
            overview.append((label, value))
        for cell in overview[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1B354A")
        overview.column_dimensions["A"].width = 35
        overview.column_dimensions["B"].width = 20
        overview.freeze_panes = "A2"
        overview.auto_filter.ref = overview.dimensions
    check_control()
    workbook.save(path)
    restrict_private_file(path)
    return len(items)
