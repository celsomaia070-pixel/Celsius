"""Focused, bounded lookup in synthetic PDFs; no user files or network."""

import json

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from core.pdf_focus import search_pdf_topic


def make_pdf(path, pages):
    writer = PdfWriter()
    for text in pages:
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
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 72 740 Td ({text}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(path)
    return path


def test_targeted_pdf_search_returns_physical_page_and_provenance(tmp_path):
    source = make_pdf(
        tmp_path / "livro.pdf",
        [
            "Historia de Roma.",
            "Matematica discreta. Conjuncao e proposicao.",
            "Matematica: indutivo e contagem.",
        ],
    )
    before = source.read_bytes()
    result = search_pdf_topic(source, "Conjuncao", seconds=5)
    assert result["status"] == "found"
    assert result["matches"][0]["page"] == 2
    assert "Conjuncao" in result["matches"][0]["excerpt"]
    assert len(result["source_sha256"]) == 64
    assert source.read_bytes() == before


def test_missing_term_reports_complete_vs_partial_scope(tmp_path):
    source = make_pdf(tmp_path / "livro.pdf", ["Aritmetica basica.", "Teoria dos grafos."])
    full = search_pdf_topic(source, "Conjuncao", seconds=5)
    assert full["status"] == "not_found"
    assert full["complete_scan"] is True
    partial = search_pdf_topic(source, "Conjuncao", max_pages=1, seconds=5)
    assert partial["status"] == "partial_no_match"
    assert partial["next_page"] == 2
    assert partial["complete_scan"] is False


def test_search_resumes_from_requested_page(tmp_path):
    source = make_pdf(tmp_path / "livro.pdf", ["Introducao.", "Teoria dos grafos."])
    result = search_pdf_topic(source, "grafos", start_page=2)
    assert result["matches"][0]["page"] == 2
    assert result["complete_scan"] is False


def test_bad_term_and_out_of_bounds_page_fail(tmp_path):
    source = make_pdf(tmp_path / "livro.pdf", ["Introducao."])
    with pytest.raises(ValueError, match="termo"):
        search_pdf_topic(source, " ")
    with pytest.raises(ValueError, match="Pagina inicial"):
        search_pdf_topic(source, "Introducao", start_page=3)


def test_tool_exposes_search_only_on_pdf(monkeypatch, tmp_path):
    import ai.tools as tools

    source = make_pdf(tmp_path / "livro.pdf", ["Sem conteudo.", "Algebra booleana."])
    monkeypatch.setattr(tools, "_validate_path", lambda raw: source)
    raw = tools._tool_ler_arquivo(str(source), inicio=2, termo_busca="booleana")
    parsed = json.loads(raw)
    assert parsed["status"] == "found"
    assert parsed["matches"][0]["page"] == 2


def test_giant_pdf_does_not_get_dumped_into_agent_context(monkeypatch, tmp_path):
    import ai.tools as tools

    source = tmp_path / "grandao.pdf"
    writer = PdfWriter()
    for _ in range(501):
        writer.add_blank_page(width=595, height=842)
    writer.write(source)
    monkeypatch.setattr(tools, "_validate_path", lambda raw: source)
    first = tools._tool_ler_arquivo(str(source))
    second = tools._tool_processar_arquivo(str(source))
    for result in (first, second):
        assert "501 paginas" in result
        assert "termo_busca" in result
        assert "Leitura integral NAO executada" in result
        assert len(result) < 550
