"""P3: proposals report Excel reads only authorized, exact local quote data."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.direct_actions import quotes_report_excel_arguments
from core.module_access import decide_module_access, parse_module_access
from core.quotes_xlsx import HEADERS, MAX_QUOTES, write_quotes_workbook
from core.tool_policy import Risk, assess_tool
from core.turn_routing import plan_turn


def fictional_quotes():
    return [
        {
            "id": "a",
            "number": "ORC-001",
            "title": "Proposta Solar",
            "customer": "Cliente Ficticio Alfa",
            "status": "Rascunho",
            "value": "250,00",
            "total_exact": "250.00",
            "reconciled": False,
            "valid_until": "2026-12-30",
            "expired": False,
            "responsible": "Equipe",
        },
        {
            "id": "b",
            "number": "ORC-002",
            "title": "Instalacao",
            "customer": "Cliente Ficticio Beta",
            "status": "Aprovado",
            "value": "73.22",
            "total_exact": "73.22",
            "reconciled": True,
            "valid_until": "2026-11-20",
            "expired": False,
            "responsible": "Equipe",
        },
        {
            "id": "c",
            "number": "ORC-003",
            "title": '=HYPERLINK("http://invalid.test","a")',
            "customer": "+Ficticio",
            "status": "Aprovado",
            "value": "",
            "total_exact": "0.00",
            "reconciled": False,
            "valid_until": "",
            "expired": False,
        },
        {
            "id": "d",
            "number": "ORC-004",
            "title": "Manutencao",
            "customer": "Beta",
            "status": "Recusado",
            "value": "0,01",
            "total_exact": "0.01",
            "reconciled": False,
            "valid_until": "",
            "expired": False,
        },
    ]


@pytest.mark.parametrize(
    "message",
    [
        "gere um relatorio de orcamentos em excel",
        "gere um relatório dos meus orçamentos em Excel",
        "crie um relatório completo de propostas comerciais em xlsx",
        "faca um relatorio executivo das propostas comerciais em excel",
    ],
)
def test_quoted_report_routes_via_authorized_source(message):
    assert quotes_report_excel_arguments(message) == {}
    request = parse_module_access("acesse orcamentos e " + message)
    decision = decide_module_access(request, permitted_modules={"quotes"}, scope="qa")
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == (
        "read",
        "gerar_relatorio_orcamentos_excel",
        "quotes",
    )
    assert plan.skips_model("executor")
    assert plan.independent_read("executor")
    policy = assess_tool("gerar_relatorio_orcamentos_excel")
    assert policy.risk is Risk.DERIVED and not policy.requires_confirmation


@pytest.mark.parametrize(
    "message",
    [
        "gere um relatorio de orcamentos em excel e aprove todos",
        "gere um relatorio de orcamentos em excel e envie por email",
        "gere um relatorio de orcamentos do ultimo mes em excel",
        "gere um relatorio de orcamentos em pdf",
        "gere um relatorio de oportunidades comerciais em excel",
        "gere um relatorio de orcamentos e clientes em excel",
    ],
)
def test_compound_filtered_unrelated_formats_not_silently_truncated(message):
    assert quotes_report_excel_arguments(message) is None


def test_report_is_denied_without_explicit_quotes_module_permission():
    request = parse_module_access("gere um relatorio de orcamentos em excel")
    decision = decide_module_access(request, permitted_modules={"quotes"}, scope="qa")
    assert decision.denial
    assert not plan_turn(request.command, access=decision, allow_unscoped_reads=False).tool


def test_xlsx_exact_sums_missing_values_statuses_and_formula_safety(tmp_path: Path):
    rows = fictional_quotes()
    output = tmp_path / "quotes.xlsx"
    assert write_quotes_workbook(rows, output) == 4
    book = load_workbook(output, data_only=False)
    assert book.sheetnames == ["Resumo", "Orçamentos"]
    summary = {
        book["Resumo"].cell(i, 1).value: book["Resumo"].cell(i, 2).value
        for i in range(2, book["Resumo"].max_row + 1)
    }
    assert summary == {
        "Orçamentos cadastrados": 4,
        "Propostas aprovadas": 2,
        "Propostas em rascunho": 1,
        "Orçamentos com valor informado": 3,
        "Orçamentos sem valor informado": 1,
        "Sem itens conciliados": 3,
        "Total informado (R$)": 323.23,
        "Total aprovado informado (R$)": 73.22,
    }
    detail = book["Orçamentos"]
    assert tuple(cell.value for cell in detail[1]) == HEADERS
    assert detail.max_row == 5
    values = {detail.cell(i, 1).value: i for i in range(2, detail.max_row + 1)}
    assert detail.cell(values["ORC-001"], 5).value == 250
    assert detail.cell(values["ORC-001"], 6).value == "Não"
    assert detail.cell(values["ORC-002"], 5).value == 73.22
    assert detail.cell(values["ORC-002"], 6).value == "Sim"
    assert detail.cell(values["ORC-003"], 5).value is None
    assert detail.cell(values["ORC-003"], 2).value.startswith("'=HYPERLINK")
    assert detail.cell(values["ORC-003"], 2).data_type == "s"
    assert detail.cell(values["ORC-003"], 3).value == "'+Ficticio"
    assert rows[0]["value"] == "250,00"
    with pytest.raises(ValueError, match="novo arquivo"):
        write_quotes_workbook(rows, output)


def test_never_truncate_or_export_empty(tmp_path: Path):
    with pytest.raises(ValueError, match="Não há orçamentos"):
        write_quotes_workbook([], tmp_path / "no.xlsx")
    with pytest.raises(ValueError, match="parcial"):
        write_quotes_workbook(fictional_quotes()[:1] * (MAX_QUOTES + 1), tmp_path / "large.xlsx")
    assert not (tmp_path / "no.xlsx").exists()
    assert not (tmp_path / "large.xlsx").exists()


@pytest.mark.parametrize("invalid", ["NaN", "Infinity", "-1.00", "12.345", "invalid"])
def test_invalid_values_are_rejected_without_creating_file(tmp_path: Path, invalid):
    quotes = fictional_quotes()[:1]
    quotes[0]["total_exact"] = invalid
    target = tmp_path / "bad.xlsx"
    with pytest.raises(ValueError, match="Valor de orçamento inválido"):
        write_quotes_workbook(quotes, target)
    assert not target.exists()


def test_tool_attaches_real_data_and_empty_is_honest(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.workflows as workflows

    rows = fictional_quotes()
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(
        workflows,
        "get_workflow_service",
        lambda: SimpleNamespace(list_quotes=lambda: rows),
    )
    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs",
        allowed_extensions={".xlsx"},
        max_bytes=1024 * 1024,
    )
    with collect_outputs(store) as attachments:
        result = tools._tool_gerar_relatorio_orcamentos_excel()
    assert result.ok
    assert len(attachments) == 1
    assert attachments[0]["name"] == "relatorio-orcamentos-celsius.xlsx"
    book = load_workbook(store.get(attachments[0]["id"]).path)
    assert book["Resumo"]["B2"].value == 4
    rows.clear()
    with collect_outputs(store) as empty:
        response = tools._tool_gerar_relatorio_orcamentos_excel()
    assert response.ok
    assert "Não gerei relatório vazio" in str(response)
    assert not empty
