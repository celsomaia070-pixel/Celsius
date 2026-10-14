"""Bounded incremental reading of large PDF pages, including scanned images.

Unlike a 6-page representative preview, the caller can resume at next_page
until the actual document is covered. Each invocation has a hard page,
time and output budget; does not quietly equate samples with full reading.
No models or OCR weights are downloaded by this code.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

from core.operation_control import check_control

MAX_PDF_BYTES = 300 * 1024 * 1024
MAX_PAGES_PER_CALL = 20
MAX_OUTPUT_CHARS = 12_000
MAX_TOTAL_PAGES = 6_000


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def read_pdf_page_batch(
    path: Path,
    *,
    start_page: int = 1,
    pages: int = 8,
    seconds: float = 45,
    max_chars: int = MAX_OUTPUT_CHARS,
) -> dict:
    from pypdf import PdfReader

    source = Path(path)
    if source.is_symlink() or not source.is_file():
        raise ValueError("PDF inexistente ou caminho simbólico não autorizado.")
    size = source.stat().st_size
    if size < 1 or size > MAX_PDF_BYTES:
        raise ValueError("PDF ultrapassa o teto seguro de 300 MiB para leitura por páginas.")
    if type(start_page) is not int or start_page < 1:
        raise ValueError("Número inicial de página inválido.")
    if type(pages) is not int or not 1 <= pages <= MAX_PAGES_PER_CALL:
        raise ValueError("Quantidade de páginas deve estar entre 1 e 20.")
    if not 1 <= max_chars <= MAX_OUTPUT_CHARS:
        raise ValueError("Limite de caracteres inválido.")
    if not 1 <= seconds <= 90:
        raise ValueError("Tempo de leitura fora do limite permitido.")

    initial_fingerprint = _file_hash(source)
    reader = PdfReader(str(source))
    total = len(reader.pages)
    if total == 0 or total > MAX_TOTAL_PAGES:
        raise ValueError("PDF sem páginas ou acima do teto de 6000 páginas.")
    if start_page > total:
        raise ValueError(f"Página inicial {start_page} excede {total} páginas.")

    deadline = time.monotonic() + seconds
    sections = []
    chars = 0
    examined = 0
    with_text = 0
    ocr_pages = 0
    failed_pages = []
    truncated_pages = []
    ends = min(total, start_page - 1 + pages)
    for idx in range(start_page - 1, ends):
        check_control()
        if time.monotonic() >= deadline:
            break
        try:
            page_text = (reader.pages[idx].extract_text() or "").strip()
        except Exception:
            page_text = ""
        if not page_text:
            from processors.pdf import _extract_with_rapidocr

            try:
                page_text = (_extract_with_rapidocr(source, [idx]).get(idx) or "").strip()
            except Exception:
                page_text = ""
            if page_text:
                ocr_pages += 1
        examined += 1
        if not page_text:
            failed_pages.append(idx + 1)
            continue
        with_text += 1
        remaining = max_chars - chars
        # At least some text from every covered page; stop at boundary
        # rather than silently cutting a page and moving the cursor.
        if remaining < 100:
            examined -= 1
            with_text -= 1
            if ocr_pages and page_text:
                ocr_pages -= 1
            break
        marker = f"Página física {idx + 1}/{total}\n"
        excerpt = page_text[: max(1, remaining - len(marker) - 1)]
        section = marker + excerpt
        if len(page_text) > len(excerpt):
            truncated_pages.append(idx + 1)
            section += "\n[Trecho da página truncado]"
        sections.append(section)
        chars += len(section) + 2

    if _file_hash(source) != initial_fingerprint:
        raise ValueError("O PDF foi modificado durante a extração; resultado descartado.")
    next_page = min(total + 1, start_page + examined)
    return {
        "total_pages": total,
        "start_page": start_page,
        "examined_pages": examined,
        "pages_with_text": with_text,
        "ocr_pages": ocr_pages,
        "unreadable_pages": failed_pages,
        "truncated_pages": truncated_pages,
        "next_page": next_page,
        "reached_end": next_page > total,
        "complete_scan": (
            start_page == 1 and next_page > total and not failed_pages and not truncated_pages
        ),
        "source_sha256": initial_fingerprint,
        "text": "\n\n".join(sections),
        "coverage_note": (
            f"Foram examinadas apenas {examined} páginas a partir da {start_page}; "
            f"o documento possui {total} páginas. "
            + ("Continue em next_page para ampliar a cobertura. " if next_page <= total else "")
            + (
                "Páginas sem texto reconhecido não foram verificadas semanticamente. "
                if failed_pages
                else ""
            )
            + (
                "Trechos truncados exigem releitura para cobertura integral."
                if truncated_pages
                else ""
            )
        ),
    }
