"""E5.1: fontes e páginas verificáveis, usando apenas PDFs sintéticos."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from core.document_intake import extract_source_values
from core.document_pipeline import fill_from_sources, plan_fill_from_sources


def synthetic_pdf(path: Path, pages: list[list[str]]) -> Path:
    writer = PdfWriter()
    for lines in pages:
        page = writer.add_blank_page(width=595, height=842)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
        )
        ops = ["BT /F1 12 Tf 72 740 Td"]
        for line in lines:
            assert line.isascii() and "(" not in line and ")" not in line
            ops.append(f"({line}) Tj 0 -18 Td")
        ops.append("ET")
        stream = DecodedStreamObject()
        stream.set_data(" ".join(ops).encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)
    return path


def simple_template(path: Path, labels: list[str]) -> Path:
    doc = Document()
    table = doc.add_table(rows=len(labels), cols=2)
    for i, label in enumerate(labels):
        table.cell(i, 0).text = label
    doc.save(path)
    return path


def test_pdf_ten_facts_are_grounded_in_exact_physical_pages(tmp_path):
    facts = [(f"Pergunta {n:02d}", f"Resposta verificavel {n:02d}") for n in range(1, 11)]
    source = synthetic_pdf(
        tmp_path / "matematica-discreta.pdf",
        [
            [f"{label}: {value}" for label, value in facts[:5]],
            [f"{label}: {value}" for label, value in facts[5:]],
        ],
    )
    before = source.read_bytes()
    result = extract_source_values(source)
    digest = hashlib.sha256(before).hexdigest()
    assert result["sha256"] == digest
    assert result["extraction_status"] == "labelled_values_found"
    assert len(result["evidence"]) == 10
    assert len(result["values"]) == 10
    assert all(hit["page"] == (1 if i < 5 else 2) for i, hit in enumerate(result["evidence"]))
    for i, hit in enumerate(result["evidence"]):
        label, answer = facts[i]
        assert hit["label"] == label
        assert hit["value"] == answer
        assert hit["source"] == str(source.resolve())
        assert hit["source_sha256"] == digest
        assert hit["location"].startswith(f"page:{hit['page']}/line:")
        assert hit["source_modified_at"] == result["modified_at"]
    assert source.read_bytes() == before


def test_pdf_source_provenance_reaches_typed_docx_plan_and_output(tmp_path):
    source = synthetic_pdf(
        tmp_path / "relatorio.pdf",
        [
            ["Escola: Escola Exemplo", "Assunto: Logica proposicional"],
            ["Data: 10/10/2026"],
        ],
    )
    target = simple_template(tmp_path / "modelo.docx", ["Escola", "Assunto", "Data"])
    original_target = target.read_bytes()
    plan = plan_fill_from_sources(target, [source], use_llm=False)
    assert plan["written"] is False
    assert plan["sources"][0]["sha256"] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert plan["sources"][0]["extraction_status"] == "labelled_values_found"
    assert len(plan["mapping"]) == 3
    for hit in plan["mapping"]:
        assert hit["evidence"]
        assert hit["evidence"][0]["source_sha256"] == plan["sources"][0]["sha256"]
        assert hit["evidence"][0]["page"] in (1, 2)
    output = tmp_path / "preenchido.docx"
    result = fill_from_sources(target, [source], output, use_llm=False)
    assert result["written"]
    assert output.is_file()
    assert target.read_bytes() == original_target
    completed = Document(output)
    assert completed.tables[0].cell(0, 1).text == "Escola Exemplo"
    assert completed.tables[0].cell(1, 1).text == "Logica proposicional"
    assert completed.tables[0].cell(2, 1).text == "10/10/2026"


def test_conflicting_pdf_pages_never_select_arbitrary_first_answer(tmp_path):
    source = synthetic_pdf(
        tmp_path / "contraditorio.pdf",
        [
            ["Responsavel: Alex"],
            ["Responsavel: Bruno"],
        ],
    )
    extracted = extract_source_values(source)
    assert "responsavel" not in extracted["values"]
    assert extracted["conflicts"]["responsavel"] == ["Alex", "Bruno"]
    assert {hit["page"] for hit in extracted["evidence"]} == {1, 2}
    target = simple_template(tmp_path / "modelo.docx", ["Responsavel"])
    plan = plan_fill_from_sources(target, [source], use_llm=False)
    assert plan["values"] == {}
    assert "Responsavel" in plan["still_open"]
    assert not (tmp_path / "preenchido.docx").exists()


def test_unreadable_scanned_pdf_is_not_claimed_as_evidence(tmp_path):
    source = synthetic_pdf(tmp_path / "sem-texto.pdf", [[], []])
    extracted = extract_source_values(source)
    assert extracted["values"] == {}
    assert extracted["evidence"] == []
    assert extracted["extraction_status"] == "no_labelled_values"
    target = simple_template(tmp_path / "modelo.docx", ["Dado"])
    plan = plan_fill_from_sources(target, [source], use_llm=False)
    assert plan["sources"][0]["extraction_status"] == "no_labelled_values"
    assert plan["values"] == {}
    assert "Dado" in plan["still_open"]
    assert plan["written"] is False


def test_change_during_pdf_extraction_fails_closed_before_plan(monkeypatch, tmp_path):
    import core.document_intake as intake

    source = synthetic_pdf(tmp_path / "alterado.pdf", [["Nome: Original"]])
    original = intake._from_pdf

    def mutate(path):
        parsed = original(path)
        path.write_bytes(path.read_bytes() + b"\n%changed after read")
        return parsed

    monkeypatch.setattr(intake, "_from_pdf", mutate)
    with pytest.raises(ValueError, match="alterado durante a leitura"):
        intake.extract_source_values(source)


def test_text_evidence_has_real_line_and_hash(tmp_path):
    source = tmp_path / "informacoes.txt"
    source.write_text("Cabecalho\nInstituicao: Escola Teste\nNotas\nTurma: 5A\n", encoding="utf-8")
    result = extract_source_values(source)
    assert [item["location"] for item in result["evidence"]] == ["line:2", "line:4"]
    assert all(item["source_sha256"] == result["sha256"] for item in result["evidence"])
