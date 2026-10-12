"""E5.2: rastreabilidade XLSX, conflitos de registros e ausência de valores fabricados."""

from __future__ import annotations

import hashlib

import pytest
from docx import Document
from openpyxl import Workbook

from core.document_intake import extract_source_values
from core.document_pipeline import plan_fill_from_sources


def save_book(path, sheets):
    wb = Workbook()
    first = True
    for name, rows in sheets:
        ws = wb.active if first else wb.create_sheet()
        first = False
        ws.title = name
        for row in rows:
            ws.append(row)
    wb.save(path)
    wb.close()
    return path


def template(path, labels):
    doc = Document()
    table = doc.add_table(rows=len(labels), cols=2)
    for i, label in enumerate(labels):
        table.cell(i, 0).text = label
    doc.save(path)
    return path


def test_two_columns_have_exact_sheet_cell_and_source_hash(tmp_path):
    path = save_book(
        tmp_path / "cadastro.xlsx",
        [("Cadastro", [["Campo", "Valor"], ["Nome", "Ana"], ["Turma", "7B"]])],
    )
    before = path.read_bytes()
    record = extract_source_values(path)
    assert record["values"] == {"nome": "Ana", "turma": "7B"}
    assert [entry["location"] for entry in record["evidence"]] == [
        "sheet:Cadastro/cell:B2",
        "sheet:Cadastro/cell:B3",
    ]
    assert all(entry["source_sha256"] == record["sha256"] for entry in record["evidence"])
    assert all(entry["source_modified_at"] == record["modified_at"] for entry in record["evidence"])
    assert hashlib.sha256(before).hexdigest() == record["sha256"]
    assert path.read_bytes() == before


def test_header_and_single_data_row_map_to_original_cells(tmp_path):
    source = save_book(
        tmp_path / "linha.xlsx",
        [
            ("Alunos", [["Nome", "Idade", "Cidade"], ["Ana", 12, "Marilia"]]),
        ],
    )
    record = extract_source_values(source)
    assert record["values"] == {"nome": "Ana", "idade": "12", "cidade": "Marilia"}
    assert [x["location"] for x in record["evidence"]] == [
        "sheet:Alunos/cell:A2",
        "sheet:Alunos/cell:B2",
        "sheet:Alunos/cell:C2",
    ]
    target = template(tmp_path / "modelo.docx", ["Nome", "Idade", "Cidade"])
    plan = plan_fill_from_sources(target, [source], use_llm=False)
    accepted = [item for item in plan["mapping"] if item.get("status") == "accepted"]
    assert len(accepted) == 3
    for item in accepted:
        assert len(item["evidence"]) == 1
        assert item["evidence"][0]["source_sha256"] == record["sha256"]
        assert item["evidence"][0]["location"].startswith("sheet:Alunos/cell:")
    assert plan["written"] is False


def test_multiple_rows_with_different_people_are_ambiguous_not_combined(tmp_path):
    source = save_book(
        tmp_path / "varios.xlsx",
        [
            (
                "Turma A",
                [["Nome", "Escola", "Idade"], ["Ana", "Escola A", 12], ["Beto", "Escola B", 13]],
            )
        ],
    )
    record = extract_source_values(source)
    assert record["values"] == {}
    assert record["conflicts"]["nome"] == ["Ana", "Beto"]
    assert record["conflicts"]["escola"] == ["Escola A", "Escola B"]
    assert record["conflicts"]["idade"] == ["12", "13"]
    target = template(tmp_path / "modelo.docx", ["Nome", "Escola", "Idade"])
    plan = plan_fill_from_sources(target, [source], use_llm=False)
    assert plan["values"] == {}
    assert len(plan["still_open"]) == 3


def test_different_sheets_same_label_create_explicit_conflict(tmp_path):
    source = save_book(
        tmp_path / "abas.xlsx",
        [
            ("Escola Norte", [["Nome", "Maria"]]),
            ("Escola Sul", [["Nome", "Marta"]]),
        ],
    )
    result = extract_source_values(source)
    assert result["values"] == {}
    assert result["conflicts"]["nome"] == ["Maria", "Marta"]
    assert {hit["location"] for hit in result["evidence"]} == {
        "sheet:Escola Norte/cell:B1",
        "sheet:Escola Sul/cell:B1",
    }


def test_single_unpaired_spreadsheet_header_does_not_invent_value(tmp_path):
    source = save_book(tmp_path / "cabecalho.xlsx", [("Dados", [["Nome", "Idade", "Cidade"]])])
    result = extract_source_values(source)
    assert result["values"] == {}
    assert result["extraction_status"] == "no_labelled_values"
    assert result["evidence"] == []


def test_formulas_are_not_evaluated_as_document_evidence(tmp_path):
    source = save_book(
        tmp_path / "formula.xlsx", [("Dados", [["Campo", "Valor"], ["Resposta", "=2+2"]])]
    )
    result = extract_source_values(source)
    assert "resposta" not in result["values"]
    assert not result["evidence"]


def test_excessive_number_of_columns_is_refused_early(tmp_path):
    wb = Workbook()
    ws = wb.active
    ws.cell(row=1, column=257).value = "excess"
    path = tmp_path / "excess.xlsx"
    wb.save(path)
    wb.close()
    with pytest.raises(ValueError, match="recorte menor"):
        extract_source_values(path)
    assert path.exists()


def test_exact_idade_vs_cidade_wins_over_near_containment_score():
    from core.document_forms import FormField
    from core.document_mapping import match_values_to_fields

    fields = [
        FormField(key="idade", label="Idade", current_value="", location="A1"),
        FormField(key="cidade", label="Cidade", current_value="", location="A2"),
    ]
    resolved, report = match_values_to_fields(fields, {"idade": "12", "cidade": "Marilia"})
    assert resolved == {"Idade": "12", "Cidade": "Marilia"}
    accepted = [item for item in report if item.get("status") == "accepted"]
    assert len(accepted) == 2
    assert all(item["score"] == 1.0 for item in accepted)
