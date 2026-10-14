"""Large scanned-PDF ingestion and continuation, all with synthetic documents."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from pypdf import PdfWriter

from core.chat_attachments import AttachmentError, AttachmentStore
from core.pdf_staged_read import read_pdf_page_batch
from core.settings import Settings


def _scanned_fixture(tmp_path, pages: int):
    path = tmp_path / "imagem-digitalizada.pdf"
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=200, height=240)
    writer.write(path)
    return path


def test_pdf_upload_has_separate_limit_but_other_files_stay_limited(tmp_path):
    store = AttachmentStore(
        tmp_path / "uploads",
        allowed_extensions=(".pdf", ".txt", ".docx"),
        max_size_mb=1,
        max_pdf_size_mb=4,
    )
    payload = b"%PDF-1.4\n" + b"X" * (2 * 1024 * 1024)
    attachment = store.save("livro.pdf", payload)
    assert attachment.size > 1 * 1024 * 1024
    assert store.resolve([attachment.id]) == [attachment]
    assert store.max_bytes_for("livro.pdf") == 4 * 1024 * 1024
    assert store.max_bytes_for("nota.txt") == 1 * 1024 * 1024
    with pytest.raises(AttachmentError, match="1 MB"):
        store.save("nota.txt", b"N" * (1024 * 1024 + 1))
    with pytest.raises(AttachmentError, match="4 MB"):
        store.save("demasiado-grande.pdf", b"%PDF-1.4\n" + b"X" * (4 * 1024 * 1024))
    store.discard([attachment.id])


def test_chat_coordinator_resolves_pdf_limit_from_real_settings(tmp_path):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    assert settings.max_file_size_mb == 50
    assert settings.file.max_pdf_size_mb == 300
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        ensure_model_ready=lambda _cb: None,
    )
    try:
        assert coordinator.attachments.max_bytes == 50 * 1024 * 1024
        assert coordinator.attachments.max_pdf_bytes == 300 * 1024 * 1024
    finally:
        coordinator.shutdown()


def test_scanned_book_398_pages_uses_bounded_ocr_and_cursor(tmp_path, monkeypatch):
    path = _scanned_fixture(tmp_path, 398)
    calls = []

    def fake_ocr(source, indices):
        calls.extend(indices)
        return {i: f"PAGINA_FICTICIA_{i + 1} assunto representativo " * 3 for i in indices}

    monkeypatch.setattr("processors.pdf._extract_with_rapidocr", fake_ocr)
    first = read_pdf_page_batch(path, start_page=1, pages=7, seconds=20)
    assert first["total_pages"] == 398
    assert first["examined_pages"] == 7
    assert first["ocr_pages"] == 7
    assert first["next_page"] == 8
    assert first["reached_end"] is False
    assert first["complete_scan"] is False
    assert first["unreadable_pages"] == []
    assert "PAGINA_FICTICIA_7" in first["text"]
    assert calls == list(range(7))

    second = read_pdf_page_batch(path, start_page=first["next_page"], pages=3, seconds=20)
    assert second["start_page"] == 8
    assert second["next_page"] == 11
    assert "PAGINA_FICTICIA_8" in second["text"]

    last = read_pdf_page_batch(path, start_page=396, pages=8, seconds=20)
    assert last["examined_pages"] == 3
    assert last["next_page"] == 399
    assert last["reached_end"] is True
    assert last["complete_scan"] is False  # the first 395 pages were not covered
    assert "PAGINA_FICTICIA_398" in last["text"]


def test_pdf_batch_tracks_unreadable_and_truncated_pages(tmp_path, monkeypatch):
    path = _scanned_fixture(tmp_path, 2)
    monkeypatch.setattr(
        "processors.pdf._extract_with_rapidocr",
        lambda _source, indices: dict.fromkeys(indices, ""),
    )
    unreadable = read_pdf_page_batch(path, pages=2)
    assert unreadable["unreadable_pages"] == [1, 2]
    assert unreadable["complete_scan"] is False
    assert unreadable["next_page"] == 3

    monkeypatch.setattr(
        "processors.pdf._extract_with_rapidocr",
        lambda _source, indices: dict.fromkeys(indices, "FICTITIOUS TEXT " * 1000),
    )
    truncated = read_pdf_page_batch(path, pages=2, max_chars=500)
    assert truncated["truncated_pages"]
    assert truncated["complete_scan"] is False
    assert len(truncated["text"]) < 1000


def test_pdf_batch_rejects_oversize_unsafe_cursor_and_tampering(tmp_path, monkeypatch):
    path = _scanned_fixture(tmp_path, 1)
    with pytest.raises(ValueError, match="página|Página"):
        read_pdf_page_batch(path, start_page=2)
    with pytest.raises(ValueError, match="páginas"):
        read_pdf_page_batch(path, pages=21)
    with pytest.raises(ValueError, match="caracteres"):
        read_pdf_page_batch(path, max_chars=12001)
    with pytest.raises(ValueError, match="Tempo"):
        read_pdf_page_batch(path, seconds=99)
    link = tmp_path / "symlink.pdf"
    try:
        link.symlink_to(path)
    except (NotImplementedError, OSError):
        pass
    else:
        with pytest.raises(ValueError, match="simbólico"):
            read_pdf_page_batch(link)

    def modifies_input(_source, indices):
        path.write_bytes(path.read_bytes() + b"%modificado")
        return dict.fromkeys(indices, "inventado")

    monkeypatch.setattr("processors.pdf._extract_with_rapidocr", modifies_input)
    with pytest.raises(ValueError, match="modificado"):
        read_pdf_page_batch(path, pages=1)


def test_existing_ler_arquivo_tool_can_resume_large_scanned_pdf(tmp_path, monkeypatch):
    from ai import tools

    source = _scanned_fixture(tmp_path, 6)
    monkeypatch.setattr(tools, "_validate_path", lambda _raw: source)
    monkeypatch.setattr(
        "processors.pdf._extract_with_rapidocr",
        lambda _source, indices: {i: f"SINTETICO PAGINA {i + 1}" for i in indices},
    )
    first = json.loads(tools._tool_ler_arquivo(str(source), paginas=3))
    assert first["next_page"] == 4
    follow = json.loads(tools._tool_ler_arquivo(str(source), inicio=first["next_page"], paginas=3))
    assert follow["reached_end"]
    assert follow["next_page"] == 7
    with pytest.raises(ValueError, match="paginas"):
        tools._tool_ler_arquivo(str(source), paginas=3, termo_busca="palavra")


def test_scanned_pdf_term_search_reports_ocr_required(tmp_path):
    from core.pdf_focus import search_pdf_topic

    source = _scanned_fixture(tmp_path, 3)
    result = search_pdf_topic(source, "qualidade", seconds=3)
    assert result["requires_ocr"]
    assert result["status"] == "ocr_required"
    assert result["pages_without_searchable_text"] == 3
    assert result["matches"] == []
    assert result["complete_scan"]  # page coverage, not semantic OCR coverage
    assert "OCR" in result["limitation"]


@pytest.mark.asyncio
async def test_http_upload_enforces_pdf_specific_bytes_and_other_file_limit(tmp_path):
    from types import SimpleNamespace

    from fastapi import HTTPException

    from core.web_api.chat import upload_attachment

    store = AttachmentStore(
        tmp_path / "http-uploads",
        allowed_extensions=(".pdf", ".txt"),
        max_size_mb=1,
        max_pdf_size_mb=3,
    )

    async def call(name, data, advertised=None):
        chunks = [data[:1234], data[1234:]]

        async def stream():
            for c in chunks:
                yield c

        headers = {"Content-Length": str(advertised)} if advertised is not None else {}
        request = SimpleNamespace(
            headers=headers,
            stream=stream,
            app=SimpleNamespace(
                state=SimpleNamespace(chat_coordinator=SimpleNamespace(attachments=store))
            ),
        )
        return await upload_attachment(request, name)

    big_pdf = b"%PDF-1.4\n" + b"A" * (1024 * 1024 + 33)
    accepted = await call("big.pdf", big_pdf, advertised=len(big_pdf))
    assert accepted["ok"] is True
    assert accepted["attachment"]["size"] == len(big_pdf)

    with pytest.raises(HTTPException) as declared:
        await call("big.txt", big_pdf, advertised=len(big_pdf))
    assert declared.value.status_code == 413
    with pytest.raises(HTTPException) as streamed:
        await call("big.txt", big_pdf)
    assert streamed.value.status_code == 413
    with pytest.raises(HTTPException) as oversized_pdf:
        await call("big.pdf", b"%PDF-" + b"Z" * (3 * 1024 * 1024))
    assert oversized_pdf.value.status_code == 413


def test_long_scanned_pdf_preview_samples_broadly_without_claiming_entire_book(
    tmp_path,
    monkeypatch,
):
    from types import SimpleNamespace

    from processors.pdf import ProcessadorPDF

    source = _scanned_fixture(tmp_path, 398)
    seen = []

    def mock_ocr(_path, indices):
        seen.extend(indices)
        return {i: f"SECÇÃO SINTÉTICA {i + 1} " * 35 for i in indices}

    monkeypatch.setattr("processors.pdf._extract_with_pdfplumber", lambda *_: {})
    monkeypatch.setattr("processors.pdf._extract_with_rapidocr", mock_ocr)
    monkeypatch.setattr(
        "processors.pdf.get_settings",
        lambda: SimpleNamespace(
            max_file_size_mb=50,
            doc_text_limit=12000,
            data_dir=tmp_path / "data",
            file=SimpleNamespace(max_pdf_size_mb=300, large_pdf_page_limit=80),
        ),
    )
    sample = ProcessadorPDF.processar(str(source), base_dir=tmp_path)
    assert len(seen) == 18
    assert seen[0] == 0 and seen[-1] == 397
    assert "PDF: 398 paginas" in sample
    assert "amostra representativa de 18 das 398 paginas" in sample
    assert "Pagina 1/398" in sample
    assert "Pagina 398/398" in sample
