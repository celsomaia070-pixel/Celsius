"""P3 suppliers Excel report: access, real counts and no hidden writes."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.direct_actions import suppliers_report_excel_arguments
from core.module_access import decide_module_access, parse_module_access
from core.suppliers_xlsx import HEADERS, MAX_SUPPLIERS, write_suppliers_workbook
from core.tool_policy import Risk, assess_tool
from core.turn_routing import plan_turn


def suppliers():
    return [
        {
            "id": "a",
            "name": "Fornecedor Ficticio Alfa",
            "category": "Solar",
            "status": "Ativo",
            "contact": "Contato A",
            "phone": "0000",
            "email": "alfa@example.test",
            "products": "Painéis",
            "payment_terms": "30 dias",
            "lead_time_days": "7",
            "created_at": "13/11/2026",
            "document": "DOCUMENTO_OMITIDO",
            "notes": "NOTA_OMITIDA",
        },
        {
            "id": "b",
            "name": '=HYPERLINK("http://invalid.test","x")',
            "category": "+INJECT",
            "status": "Inativo",
            "contact": "Outro",
            "phone": "",
            "email": "",
            "products": "",
            "payment_terms": "",
            "lead_time_days": "",
            "created_at": "13/11/2026",
        },
        {"id": "c", "name": "Fornecedor B", "category": "solar", "status": "Pendente"},
    ]


@pytest.mark.parametrize(
    "phrase",
    (
        "gere um relatorio de fornecedores em excel",
        "gere um relatório dos meus fornecedores em xlsx",
        "crie um relatório completo de fornecedores no formato excel",
        "faca um relatorio executivo dos fornecedores em excel",
    ),
)
def test_report_requires_suppliers_source_and_direct_route(phrase):
    assert suppliers_report_excel_arguments(phrase) == {}
    request = parse_module_access("acesse fornecedores e " + phrase)
    decision = decide_module_access(request, permitted_modules={"suppliers"}, scope="qa")
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == (
        "read",
        "gerar_relatorio_fornecedores_excel",
        "suppliers",
    )
    assert plan.skips_model("executor")
    assert plan.independent_read("executor")
    policy = assess_tool("gerar_relatorio_fornecedores_excel")
    assert policy.risk is Risk.DERIVED
    assert not policy.requires_confirmation


@pytest.mark.parametrize(
    "phrase",
    (
        "gere um relatorio de fornecedores em excel e exclua os inativos",
        "gere um relatorio de fornecedores em excel e envie por email",
        "gere um relatorio de fornecedores ativos em excel",
        "gere um relatorio de fornecedores em pdf",
        "gere um relatorio de fornecedores e clientes em excel",
        "gere um relatorio de vendas em excel",
    ),
)
def test_compound_or_filtered_request_not_silently_truncated(phrase):
    assert suppliers_report_excel_arguments(phrase) is None


def test_unauthorized_request_cannot_route_to_export():
    request = parse_module_access("gere um relatorio de fornecedores em excel")
    decision = decide_module_access(request, permitted_modules={"suppliers"}, scope="qa")
    assert decision.denial
    assert not plan_turn(request.command, access=decision, allow_unscoped_reads=False).tool


def test_report_has_exact_summary_details_and_no_sensitive_document(tmp_path: Path):
    entries = suppliers()
    path = tmp_path / "fornecedores.xlsx"
    assert write_suppliers_workbook(entries, path) == 3
    book = load_workbook(path)
    assert book.sheetnames == ["Resumo", "Fornecedores"]
    summary = {
        book["Resumo"].cell(row, 1).value: book["Resumo"].cell(row, 2).value
        for row in range(2, book["Resumo"].max_row + 1)
    }
    assert summary == {
        "Fornecedores cadastrados": 3,
        "Fornecedores ativos": 1,
        "Fornecedores inativos": 1,
        "Demais situações": 1,
        "Categorias informadas distintas": 2,
    }
    sheet = book["Fornecedores"]
    assert tuple(cell.value for cell in sheet[1]) == HEADERS
    assert sheet.max_row == 4
    assert any(
        sheet.cell(row, 1).value == "Fornecedor Ficticio Alfa"
        and sheet.cell(row, 7).value == "Painéis"
        and sheet.cell(row, 9).value == "7"
        for row in range(2, sheet.max_row + 1)
    )
    formula_row = next(
        row
        for row in range(2, sheet.max_row + 1)
        if str(sheet.cell(row, 1).value).startswith("'=HYPERLINK")
    )
    assert sheet.cell(formula_row, 1).data_type == "s"
    assert sheet.cell(formula_row, 2).value == "'+INJECT"
    assert "DOCUMENTO_OMITIDO" not in str(sheet.values)
    assert "NOTA_OMITIDA" not in str(list(sheet.values))
    assert entries[0]["status"] == "Ativo"
    with pytest.raises(ValueError, match="novo arquivo"):
        write_suppliers_workbook(entries, path)


def test_no_partial_or_empty_file(tmp_path: Path):
    with pytest.raises(ValueError, match="Não há fornecedores"):
        write_suppliers_workbook([], tmp_path / "vazio.xlsx")
    with pytest.raises(ValueError, match="parcial"):
        write_suppliers_workbook(suppliers()[:1] * (MAX_SUPPLIERS + 1), tmp_path / "excesso.xlsx")
    assert not (tmp_path / "vazio.xlsx").exists()
    assert not (tmp_path / "excesso.xlsx").exists()


def test_tool_attaches_xlsx_with_owner_and_no_synthetic_empty_output(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.relationships as relationships

    data = suppliers()
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(
        relationships,
        "get_relationship_service",
        lambda: SimpleNamespace(list_suppliers=lambda: data),
    )
    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs",
        allowed_extensions={".xlsx"},
        max_bytes=1024 * 1024,
    )
    with collect_outputs(store) as attachments:
        outcome = tools._tool_gerar_relatorio_fornecedores_excel()
    assert outcome.ok
    assert len(attachments) == 1
    assert attachments[0]["name"] == "relatorio-fornecedores-celsius.xlsx"
    workbook = load_workbook(store.get(attachments[0]["id"]).path)
    assert workbook["Resumo"]["B2"].value == 3
    data.clear()
    with collect_outputs(store) as no_files:
        empty = tools._tool_gerar_relatorio_fornecedores_excel()
    assert empty.ok and "Não gerei relatório vazio" in str(empty)
    assert not no_files
