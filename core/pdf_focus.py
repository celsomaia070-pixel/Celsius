"""Bounded, literal topic lookup in an already authorized local text PDF.

Returns physical pages and a digest. A partial scan is explicitly incomplete;
no model infers missing text. No OCR, network call, or index side effects.
"""

from __future__ import annotations

import hashlib
import time
from pathlib import Path

from core.message_intent import normalize_text
from core.operation_control import check_control

_MAX_PDF_BYTES = 300 * 1024 * 1024
_MAX_PDF_PAGES = 6_000
_MAX_TERM_LENGTH = 120


def _stream_sha256(source: Path) -> str:
    """Bounded-memory SHA-256 for PDFs up to the configured safe ceiling."""
    digest = hashlib.sha256()
    with source.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def search_pdf_topic(
    path: Path,
    term: str,
    *,
    start_page: int = 1,
    max_pages: int = 3_000,
    max_hits: int = 5,
    seconds: float = 20.0,
) -> dict:
    from pypdf import PdfReader

    source = Path(path)
    clean = normalize_text(term)
    if len(clean) < 3 or len(clean) > _MAX_TERM_LENGTH:
        raise ValueError("Informe um termo de busca com 3 a 120 caracteres.")
    if type(start_page) is not int or start_page < 1:
        raise ValueError("Pagina inicial invalida.")
    if source.stat().st_size > _MAX_PDF_BYTES:
        raise ValueError("PDF acima do limite seguro de 300 MiB.")
    before = _stream_sha256(source)
    reader = PdfReader(str(source))
    total = len(reader.pages)
    if not total or total > _MAX_PDF_PAGES:
        raise ValueError("PDF sem paginas ou maior que o limite de 6000 paginas.")
    if start_page > total:
        raise ValueError(f"Pagina inicial {start_page} acima das {total} paginas do PDF.")
    deadline = time.monotonic() + max(0.1, min(float(seconds), 30.0))
    end = min(total, start_page - 1 + max(1, min(int(max_pages), _MAX_PDF_PAGES)))
    hits: list[dict] = []
    examined = 0
    pages_without_text = 0
    for number in range(start_page - 1, end):
        check_control()
        if time.monotonic() > deadline:
            break
        text = reader.pages[number].extract_text() or ""
        examined += 1
        if not text.strip():
            pages_without_text += 1
        if clean not in normalize_text(text):
            continue
        lines = text.splitlines()
        excerpt = next(
            (
                " ".join(lines[max(0, i - 2) : i + 3])[:700]
                for i, line in enumerate(lines)
                if all(
                    token in normalize_text(" ".join(lines[max(0, i - 2) : i + 3]))
                    for token in clean.split()
                )
            ),
            text[:700],
        )
        hits.append({"page": number + 1, "excerpt": excerpt})
        if len(hits) >= max(1, min(int(max_hits), 10)):
            break
    if _stream_sha256(source) != before:
        raise ValueError("O PDF mudou durante a busca. Evidencia descartada.")
    covered_all = start_page == 1 and (start_page - 1 + examined) == total
    return {
        "source": str(source.resolve()),
        "source_sha256": before,
        "term": term,
        "total_pages": total,
        "start_page": start_page,
        "examined_pages": examined,
        "next_page": min(total + 1, start_page + examined),
        "complete_scan": covered_all,
        "matches": hits,
        "pages_without_searchable_text": pages_without_text,
        "requires_ocr": pages_without_text == examined and examined > 0,
        "status": (
            "found"
            if hits
            else "ocr_required"
            if pages_without_text == examined and examined > 0
            else "not_found"
            if covered_all
            else "partial_no_match"
        ),
        "limitation": (
            "Resultado limitado a paginas realmente examinadas. "
            "Nao declare leitura integral quando complete_scan for falso. "
            "PDF sem texto pesquisavel exige OCR em lotes (ler_arquivo, paginas)."
        ),
    }
