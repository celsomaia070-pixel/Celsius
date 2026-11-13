"""XLSX of authorized local agenda events; never modifies source records."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from core.agenda import AgendaEvent
from core.file_security import restrict_private_file
from core.operation_control import check_control

HEADERS = (
    "Compromisso",
    "Data e hora",
    "Situação",
    "Tipo",
    "Cliente",
    "Responsável",
    "Local",
    "Observações",
)
MAX_EVENTS = 5000


def _safe_excel_text(value: object) -> str:
    """Force user-supplied cells to be plain text, never an Excel formula."""
    text = str(value or "")
    if text.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
        text = "'" + text
    return text


def write_agenda_workbook(events: Sequence[AgendaEvent], destination: Path) -> int:
    """Write a fresh XLSX of complete authorized events; refuse a partial export."""
    if not events:
        raise ValueError("Não há compromissos para exportar.")
    if len(events) > MAX_EVENTS:
        raise ValueError(f"Agenda com mais de {MAX_EVENTS} eventos; não exportar parcialmente.")

    target = Path(destination)
    if target.suffix.lower() != ".xlsx" or target.exists():
        raise ValueError("A exportação exige um novo arquivo XLSX.")
    if (
        not target.parent.is_dir()
        or target.parent.is_symlink()
        or getattr(os.path, "isjunction", lambda _path: False)(target.parent)
    ):
        raise ValueError("Pasta de exportação inválida.")
    book = Workbook()
    sheet = book.active
    sheet.title = "Agenda"
    sheet.append(HEADERS)
    for event in events:
        check_control()
        sheet.append(
            (
                _safe_excel_text(event.title),
                event.starts_at,
                _safe_excel_text(event.status),
                _safe_excel_text(event.event_type),
                _safe_excel_text(event.customer),
                _safe_excel_text(event.responsible),
                _safe_excel_text(event.location),
                _safe_excel_text(event.notes),
            )
        )
        sheet.cell(sheet.max_row, 2).number_format = "DD/MM/YYYY HH:MM"
        for col in (1, 3, 4, 5, 6, 7, 8):
            sheet.cell(sheet.max_row, col).data_type = "s"
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1B354A")
        cell.alignment = Alignment(wrap_text=True)
    for index, width in enumerate((40, 22, 20, 20, 30, 28, 28, 48), 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    check_control()
    book.save(target)
    restrict_private_file(target)
    return len(events)
