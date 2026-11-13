"""P3: resumo real do estoque autorizado, sem sobrescrever nem fabricar dados."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.direct_actions import inventory_report_excel_arguments
from core.inventory import ItemEstoque
from core.inventory_xlsx import MAX_ITEMS, write_inventory_workbook
from core.module_access import decide_module_access, parse_module_access
from core.tool_policy import Risk, assess_tool
from core.turn_routing import plan_turn


def items():
    return [
        ItemEstoque(
            id="1",
            nome="Valvula",
            categoria="Teste",
            quantidade=17,
            estoque_min=2,
            estoque_max=30,
        ),
        ItemEstoque(
            id="2",
            nome="Bomba",
            categoria="Teste",
            quantidade=1,
            estoque_min=3,
            estoque_max=15,
        ),
        ItemEstoque(
            id="3",
            nome='=HYPERLINK("http://invalid.test","test")',
            categoria="Teste",
            quantidade=0,
            estoque_min=5,
            estoque_max=10,
        ),
        ItemEstoque(
            id="4",
            nome="Parafuso",
            categoria="Teste",
            quantidade=51,
            estoque_min=5,
            estoque_max=50,
        ),
    ]


@pytest.mark.parametrize(
    "message",
    (
        "gere um relatorio de estoque em excel",
        "gere um relatório do meu estoque em excel",
        "crie um relatorio executivo do inventario em xlsx",
        "gere um relatorio geral do estoque no formato excel",
    ),
)
def test_exact_report_routes_to_authorized_inventory_only(message):
    assert inventory_report_excel_arguments(message) == {}
    request = parse_module_access("acesse estoque e " + message)
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="p3")
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == (
        "read",
        "gerar_resumo_estoque_excel",
        "inventory",
    )
    assert plan.skips_model("estoque")
    assert plan.independent_read("estoque")
    assessment = assess_tool("gerar_resumo_estoque_excel")
    assert assessment.risk is Risk.DERIVED
    assert not assessment.requires_confirmation


@pytest.mark.parametrize(
    "message",
    (
        "gere um relatorio de estoque em excel e de baixa em 2 unidades",
        "gere um relatorio do estoque em excel e envie por email",
        "gere um relatorio da agenda em excel",
        "gere um relatorio do estoque dos ultimos 30 dias em excel",
        "gere um relatorio de estoque em pdf",
    ),
)
def test_filtered_or_compound_requests_are_never_silently_shrunk(message):
    assert inventory_report_excel_arguments(message) is None


def test_no_module_grant_stops_report():
    request = parse_module_access("gere um relatorio de estoque em excel")
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="p3")
    assert decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert plan.tool == ""


def test_two_sheet_report_matches_inventory_without_modifying_stock(tmp_path: Path):
    values = items()
    target = tmp_path / "relatorio.xlsx"
    assert write_inventory_workbook(values, target, with_summary=True) == 4
    book = load_workbook(target, data_only=False)
    assert book.sheetnames == ["Resumo", "Estoque"]
    summary = {
        book["Resumo"].cell(row, 1).value: book["Resumo"].cell(row, 2).value
        for row in range(2, book["Resumo"].max_row + 1)
    }
    assert summary == {
        "Itens cadastrados": 4,
        "Unidades em estoque": 69,
        "Sem estoque": 1,
        "Estoque crítico": 1,
        "Estoque normal": 1,
        "Acima do máximo": 1,
        "Itens para reposição": 2,
    }
    detail = book["Estoque"]
    assert detail.max_row == 5
    assert any(
        detail.cell(row, 1).value == "Valvula" and detail.cell(row, 3).value == 17
        for row in range(2, detail.max_row + 1)
    )
    assert any(
        detail.cell(row, 1).value.startswith("'=HYPERLINK") and detail.cell(row, 1).data_type == "s"
        for row in range(2, detail.max_row + 1)
    )
    assert values[0].quantidade == 17
    with pytest.raises(ValueError, match="novo arquivo"):
        write_inventory_workbook(values, target, with_summary=True)


def test_standard_export_has_no_summary_sheet(tmp_path: Path):
    target = tmp_path / "estoque.xlsx"
    write_inventory_workbook(items(), target)
    assert load_workbook(target).sheetnames == ["Estoque"]


def test_report_tool_attaches_download_and_empty_stock_does_not_fabricate(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.inventory as inventory

    values = items()
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(
        inventory, "get_inventory_service", lambda: SimpleNamespace(get_all_items=lambda: values)
    )
    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs", allowed_extensions={".xlsx"}, max_bytes=1024 * 1024
    )
    with collect_outputs(store) as attachments:
        result = tools._tool_gerar_resumo_estoque_excel()
    assert result.ok
    assert len(attachments) == 1
    assert attachments[0]["name"] == "relatorio-estoque-celsius.xlsx"
    file = store.get(attachments[0]["id"])
    assert load_workbook(file.path)["Resumo"]["B3"].value == 69

    values.clear()
    with collect_outputs(store) as no_files:
        result = tools._tool_gerar_resumo_estoque_excel()
    assert result.ok
    assert "Não gerei planilha vazia" in str(result)
    assert no_files == []


def test_oversized_report_is_refused_without_output(tmp_path: Path):
    with pytest.raises(ValueError, match="parcial"):
        write_inventory_workbook(
            items()[:1] * (MAX_ITEMS + 1), tmp_path / "too_big.xlsx", with_summary=True
        )
    assert not (tmp_path / "too_big.xlsx").exists()
