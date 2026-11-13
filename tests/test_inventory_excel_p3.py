"""P3: exportação do estoque com dados verdadeiros e planilha segura."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.direct_actions import inventory_excel_arguments
from core.inventory import ItemEstoque
from core.inventory_xlsx import HEADERS, MAX_ITEMS, write_inventory_workbook
from core.module_access import decide_module_access, parse_module_access
from core.tool_policy import Risk, assess_tool
from core.turn_routing import plan_turn


@pytest.mark.parametrize(
    "message",
    (
        "gere uma planilha do meu estoque",
        "gere uma planilha de estoque",
        "gere uma planilha com os itens do estoque",
        "exporte meu estoque para excel",
        "crie um arquivo excel do meu estoque",
        "monte uma planilha do inventario",
    ),
)
def test_exact_stock_export_routes_to_local_authorized_tool(message):
    assert inventory_excel_arguments(message) == {}
    request = parse_module_access("acesse estoque e " + message)
    decision = decide_module_access(
        request, permitted_modules={"inventory"}, scope="p3-stock-synthetic"
    )
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == ("read", "exportar_estoque_excel", "inventory")
    assert plan.skips_model("estoque")
    assert plan.independent_read("estoque")
    verdict = assess_tool("exportar_estoque_excel")
    assert verdict.risk is Risk.DERIVED
    assert not verdict.requires_confirmation


@pytest.mark.parametrize(
    "message",
    (
        "gere uma planilha de estoque e de baixa em 2 unidades",
        "gere uma planilha do estoque e remova os itens",
        "exporte o estoque para excel e envie por email",
        "gere uma planilha da agenda e do estoque",
        "crie um arquivo excel com todos os clientes",
    ),
)
def test_compound_writes_and_unrelated_sources_never_match(message):
    assert inventory_excel_arguments(message) is None


def test_export_does_not_bypass_missing_module_access():
    request = parse_module_access("gere uma planilha do meu estoque")
    decision = decide_module_access(
        request, permitted_modules={"inventory"}, scope="p3-stock-synthetic"
    )
    assert decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert not plan.tool


def sample_items():
    return [
        ItemEstoque(
            id="fake-001",
            nome="Valvula Ficticia",
            categoria="Teste",
            quantidade=17,
            estoque_min=2,
            estoque_max=90,
            updated_at="18/11/2026 10:00",
        ),
        ItemEstoque(
            id="fake-002",
            nome='=HYPERLINK("http://example.test","x")',
            categoria="+EXTERNAL",
            quantidade=0,
            estoque_min=3,
            estoque_max=12,
        ),
    ]


def test_workbook_has_real_quantities_and_text_cannot_become_formulas(tmp_path: Path):
    target = tmp_path / "estoque.xlsx"
    items = sample_items()
    assert write_inventory_workbook(items, target) == 2
    sheet = load_workbook(target, data_only=False).active
    assert tuple(cell.value for cell in sheet[1]) == HEADERS
    assert sheet.max_row == 3
    rows = {sheet.cell(row, 1).value: row for row in range(2, sheet.max_row + 1)}
    valvula = rows["Valvula Ficticia"]
    assert sheet.cell(valvula, 3).value == 17
    assert sheet.cell(valvula, 4).value == 2
    assert sheet.cell(valvula, 5).value == 90
    assert sheet.cell(valvula, 6).value == "Normal"
    assert sheet.cell(valvula, 8).value == "18/11/2026 10:00"
    other = next(row for label, row in rows.items() if label.startswith("'=HYPERLINK"))
    assert sheet.cell(other, 1).data_type == "s"
    assert sheet.cell(other, 2).value == "'+EXTERNAL"
    assert sheet.cell(other, 3).value == 0
    assert sheet.cell(other, 6).value == "Sem Estoque"
    assert sheet.freeze_panes == "A2"
    assert items[0].quantidade == 17
    with pytest.raises(ValueError, match="novo arquivo"):
        write_inventory_workbook(items, target)


def test_no_partial_or_empty_workbook(tmp_path: Path):
    with pytest.raises(ValueError, match="Não há itens"):
        write_inventory_workbook([], tmp_path / "empty.xlsx")
    assert not (tmp_path / "empty.xlsx").exists()
    with pytest.raises(ValueError, match="parcial"):
        write_inventory_workbook([sample_items()[0]] * (MAX_ITEMS + 1), tmp_path / "large.xlsx")
    assert not (tmp_path / "large.xlsx").exists()


def test_tool_attaches_true_stock_and_does_not_fabricate_when_empty(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.inventory as inventory

    items = sample_items()
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(
        inventory,
        "get_inventory_service",
        lambda: SimpleNamespace(get_all_items=lambda: items),
    )
    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs", allowed_extensions={".xlsx"}, max_bytes=1024 * 1024
    )
    with collect_outputs(store) as attachments:
        result = tools._tool_exportar_estoque_excel()
    assert result.ok
    assert len(attachments) == 1
    assert attachments[0]["name"] == "estoque-celsius.xlsx"
    assert load_workbook(store.get(attachments[0]["id"]).path).active.max_row == 3

    items.clear()
    with collect_outputs(store) as empty_outputs:
        result = tools._tool_exportar_estoque_excel()
    assert result.ok
    assert "Não gerei planilha vazia" in str(result)
    assert not empty_outputs
