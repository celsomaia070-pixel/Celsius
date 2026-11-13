"""P3: authorized agenda XLSX export with real, non-empty data and safe cells."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.agenda import AgendaEvent
from core.agenda_xlsx import HEADERS, write_agenda_workbook
from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.direct_actions import agenda_excel_arguments
from core.module_access import decide_module_access, parse_module_access
from core.turn_routing import plan_turn


@pytest.mark.parametrize(
    "message",
    (
        "gere uma planilha de minha agenda",
        "gere uma planilha da minha agenda",
        "gere uma planilha com os compromissos da minha agenda",
        "exporte minha agenda para excel",
        "crie um arquivo excel com meus compromissos",
    ),
)
def test_export_is_exact_read_of_authorized_agenda(message):
    assert agenda_excel_arguments(message) == {}
    request = parse_module_access("acesse agenda e " + message)
    decision = decide_module_access(request, permitted_modules={"agenda"}, scope="p3-synthetic")
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == ("read", "exportar_agenda_excel", "agenda")
    assert plan.skips_model("executor")


@pytest.mark.parametrize(
    "message",
    (
        "gere uma planilha da minha agenda e cancele todos",
        "gere uma planilha da agenda e envie por e-mail",
        "gere uma planilha com os clientes e agenda",
    ),
)
def test_export_does_not_shortcut_compound_or_other_source(message):
    assert agenda_excel_arguments(message) is None


def test_export_does_not_run_without_explicit_access():
    request = parse_module_access("gere uma planilha de minha agenda")
    decision = decide_module_access(request, permitted_modules={"agenda"}, scope="p3")
    assert decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert plan.tool == ""


def sample_events():
    return [
        AgendaEvent(
            id="synthetic-1",
            title="Reuniao de teste",
            starts_at=datetime(2026, 11, 18, 15),
            status="Agendado",
            reminder_minutes=15,
            customer="Cliente ficticio",
            responsible="Operador",
            notes="Somente fixture",
        ),
        AgendaEvent(
            id="synthetic-2",
            title='=HYPERLINK("http://example.test","formula")',
            starts_at=datetime(2026, 11, 20, 9),
            status="Confirmado",
            reminder_minutes=20,
        ),
    ]


def test_exported_workbook_contains_records_and_blocks_formula_injection(tmp_path: Path):
    output = tmp_path / "agenda.xlsx"
    original = sample_events()
    assert write_agenda_workbook(original, output) == 2
    book = load_workbook(output, data_only=False)
    sheet = book.active
    assert tuple(cell.value for cell in sheet[1]) == HEADERS
    assert sheet.max_row == 3
    assert sheet["A2"].value == "Reuniao de teste"
    assert sheet["B2"].value == datetime(2026, 11, 18, 15)
    assert sheet["E2"].value == "Cliente ficticio"
    assert sheet["A3"].data_type == "s"
    assert sheet["A3"].value.startswith("'=HYPERLINK")
    assert original[1].title.startswith("=")
    assert sheet.freeze_panes == "A2"
    with pytest.raises(ValueError, match="novo arquivo"):
        write_agenda_workbook(original, output)


def test_tool_attaches_real_xlsx_and_empty_agenda_does_not_fabricate(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.agenda as agenda

    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs", allowed_extensions={".xlsx"}, max_bytes=1024 * 1024
    )
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    events = sample_events()
    monkeypatch.setattr(
        agenda,
        "get_agenda_service",
        lambda: SimpleNamespace(list_events=lambda *, include_done: events if include_done else []),
    )
    with collect_outputs(store) as attachments:
        result = tools._tool_exportar_agenda_excel()
    assert result.ok
    assert len(attachments) == 1
    stored = store.get(attachments[0]["id"])
    assert stored.name == "agenda-celsius.xlsx"
    assert load_workbook(stored.path).active.max_row == 3
    assert len(events) == 2

    events.clear()
    with collect_outputs(store) as empty_outputs:
        result = tools._tool_exportar_agenda_excel()
    assert result.ok
    assert "Não gerei planilha vazia" in str(result)
    assert not empty_outputs


def test_generated_excel_is_allowed_but_xlsx_upload_stays_blocked(tmp_path):
    from core.chat_service import ChatCoordinator
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.features.memory = False
    chat = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=lambda *_args, **_kwargs: "",
        ensure_model_ready=lambda *_args: None,
    )
    try:
        assert ".xlsx" in chat.outputs.allowed_extensions
        assert ".xlsx" not in chat.attachments.allowed_extensions
    finally:
        chat.shutdown()
