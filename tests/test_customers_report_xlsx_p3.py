"""P3 customer XLSX: real records, scoped access and formula-safe output."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from openpyxl import load_workbook

from core.chat_outputs import OutputAttachmentStore, collect_outputs
from core.customers_xlsx import HEADERS, MAX_CUSTOMERS, write_customers_workbook
from core.direct_actions import customers_report_excel_arguments
from core.module_access import decide_module_access, parse_module_access
from core.tool_policy import Risk, assess_tool
from core.turn_routing import plan_turn


@pytest.mark.parametrize(
    "message",
    [
        "gere um relatorio de clientes em excel",
        "crie um relatório dos meus clientes em xlsx",
        "gere um relatório completo de clientes no formato excel",
        "faca um relatorio executivo dos clientes em excel",
    ],
)
def test_exact_scoped_customer_report_routes_to_local_read(message):
    assert customers_report_excel_arguments(message) == {}
    request = parse_module_access("acesse clientes e " + message)
    decision = decide_module_access(request, permitted_modules={"customers"}, scope="qa")
    assert not decision.denial
    plan = plan_turn(request.command, access=decision, allow_unscoped_reads=False)
    assert (plan.path, plan.tool, plan.source) == (
        "read",
        "gerar_relatorio_clientes_excel",
        "customers",
    )
    assert plan.skips_model("executor")
    assert plan.independent_read("executor")
    assessment = assess_tool("gerar_relatorio_clientes_excel")
    assert assessment.risk is Risk.DERIVED and not assessment.requires_confirmation


@pytest.mark.parametrize(
    "message",
    [
        "gere um relatorio de clientes em excel e envie por email",
        "gere um relatorio de clientes em excel e exclua todos",
        "gere um relatorio de clientes ativos em excel",
        "gere um relatorio de clientes em pdf",
        "gere um relatorio financeiro em excel",
        "gere um relatorio de clientes e estoque em excel",
    ],
)
def test_unsafe_compound_or_filtered_request_is_not_shortcut(message):
    assert customers_report_excel_arguments(message) is None


def test_access_denied_without_explicit_customers_grant():
    request = parse_module_access("gere um relatorio de clientes em excel")
    decision = decide_module_access(request, permitted_modules={"customers"}, scope="qa")
    assert decision.denial
    assert not plan_turn(request.command, access=decision, allow_unscoped_reads=False).tool


def fake_customers():
    return [
        {
            "id": "a",
            "name": "Cliente Ficticio Alfa",
            "customer_type": "Pessoa Jurídica",
            "segment": "Solar",
            "status": "Ativo",
            "contact": "Contato A",
            "phone": "0000",
            "email": "alfa@example.test",
            "responsible": "Equipe",
            "created_at": "2026-11-13",
        },
        {
            "id": "b",
            "name": '=HYPERLINK("http://example.test","x")',
            "customer_type": "Outro",
            "segment": "+PAYLOAD",
            "status": "Inativo",
            "contact": "Contato B",
            "phone": "",
            "email": "",
            "responsible": "",
            "created_at": "2026-11-13",
        },
        {"id": "c", "name": "Cliente Sem Status", "status": "Pendente"},
    ]


def test_excel_summary_and_full_list_are_exact_and_safe(tmp_path: Path):
    data = fake_customers()
    path = tmp_path / "clientes.xlsx"
    assert write_customers_workbook(data, path) == 3
    book = load_workbook(path, data_only=False)
    assert book.sheetnames == ["Resumo", "Clientes"]
    summary = {
        book["Resumo"].cell(i, 1).value: book["Resumo"].cell(i, 2).value
        for i in range(2, book["Resumo"].max_row + 1)
    }
    assert summary == {
        "Clientes cadastrados": 3,
        "Clientes ativos": 1,
        "Clientes inativos": 1,
        "Demais situações": 1,
    }
    sheet = book["Clientes"]
    assert sheet.max_row == 4
    assert tuple(cell.value for cell in sheet[1]) == HEADERS
    assert any(
        sheet.cell(i, 1).value == "Cliente Ficticio Alfa"
        and sheet.cell(i, 7).value == "alfa@example.test"
        for i in range(2, sheet.max_row + 1)
    )
    formula_row = next(
        i
        for i in range(2, sheet.max_row + 1)
        if str(sheet.cell(i, 1).value).startswith("'=HYPERLINK")
    )
    assert sheet.cell(formula_row, 1).data_type == "s"
    assert sheet.cell(formula_row, 3).value == "'+PAYLOAD"
    assert data[0]["status"] == "Ativo"
    with pytest.raises(ValueError, match="novo arquivo"):
        write_customers_workbook(data, path)


def test_no_empty_or_partial_report(tmp_path: Path):
    with pytest.raises(ValueError, match="Não há clientes"):
        write_customers_workbook([], tmp_path / "vazio.xlsx")
    with pytest.raises(ValueError, match="parcial"):
        write_customers_workbook(
            fake_customers()[:1] * (MAX_CUSTOMERS + 1), tmp_path / "excess.xlsx"
        )
    assert not (tmp_path / "vazio.xlsx").exists()
    assert not (tmp_path / "excess.xlsx").exists()


def test_tool_attaches_real_xlsx_and_does_not_fabricate_empty(tmp_path, monkeypatch):
    import ai.tools as tools
    import core.relationships as relationships

    customers = fake_customers()
    monkeypatch.setattr(tools, "get_settings", lambda: SimpleNamespace(data_dir=tmp_path))
    monkeypatch.setattr(
        relationships,
        "get_relationship_service",
        lambda: SimpleNamespace(list_customers=lambda: customers),
    )
    store = OutputAttachmentStore(
        root=tmp_path / "chat_outputs", allowed_extensions={".xlsx"}, max_bytes=1024 * 1024
    )
    with collect_outputs(store) as attachments:
        result = tools._tool_gerar_relatorio_clientes_excel()
    assert result.ok and len(attachments) == 1
    assert attachments[0]["name"] == "relatorio-clientes-celsius.xlsx"
    book = load_workbook(store.get(attachments[0]["id"]).path)
    assert book["Resumo"]["B2"].value == 3

    customers.clear()
    with collect_outputs(store) as empty:
        result = tools._tool_gerar_relatorio_clientes_excel()
    assert result.ok and "Não gerei relatório vazio" in str(result)
    assert not empty
