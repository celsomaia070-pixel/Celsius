"""Non-authoritative, bounded observation of strictly extractive RAG answers."""

from __future__ import annotations

import re

from core.rag_answer_verification import verify_extractive_answer

_PREFIX = "Com base nas fontes: "
_CITATION = re.compile(r'"([^"\r\n]{1,10000})" \[([^\[\]\r\n]{1,256})\]')


def observe_answer(question, answer, candidates, resolve, owner):
    """Return only a diagnostic status; never treat this as semantic verification."""
    if not candidates:
        return "no_managed_sources"
    if not isinstance(answer, str) or len(answer) > 100_000 or not answer.startswith(_PREFIX):
        return "unsupported_format"
    suffix = answer[len(_PREFIX) :]
    matches = list(_CITATION.finditer(suffix))
    if not matches or len(matches) > 8 or " ".join(m.group(0) for m in matches) != suffix:
        return "unsupported_format"
    citations = []
    for match in matches:
        quote, document_id = match.groups()
        chunk_ids = [chunk for doc, chunk in candidates if doc == document_id]
        resolved = []
        for chunk_id in chunk_ids:
            snapshot = resolve(chunk_id)
            if snapshot is not None and quote in snapshot.text:
                resolved.append(chunk_id)
        if len(resolved) != 1:
            return "unresolved_citation"
        citations.append({"document_id": document_id, "chunk_id": resolved[0], "quote": quote})
    result = verify_extractive_answer(
        question, citations, resolve, answer_text=answer, expected_owner=owner
    )
    return "literal_checks_passed" if result["verified"] else "literal_checks_failed"
