"""Conservative lexical bridges for the offline extractive RAG draft.

These are finite, inspectable wording equivalences, not semantic entailment.
"""

from __future__ import annotations

import re

from core.message_intent import normalize_text

_HOUR_RE = re.compile(r"\b(?:[01]?\d|2[0-3])h(?:\d{2})?\b")
_LOAN_END_WORDS = frozenset({"termina", "terminam", "encerra", "encerram"})
_CREDENTIAL_TARGETS = frozenset({"senha", "password", "pin"})


def lexical_bridge_terms(text: str) -> set[str]:
    words = set(normalize_text(text).split())
    terms = set()
    if "emprestimo" in words or "emprestimos" in words:
        terms.update(
            word[:-1]
            for word in words
            if len(word) > 4 and word.endswith("s") and not word.endswith(("ss", "is"))
        )
        terms.add("emprestado")
        if words & _LOAN_END_WORDS and _HOUR_RE.search(normalize_text(text)):
            terms.update({"devolvido", "horas"})
    return terms


def missing_credential_topic(question: str, passage: str) -> bool:
    requested = set(normalize_text(question).split()) & _CREDENTIAL_TARGETS
    available = set(normalize_text(passage).split())
    return not requested <= available
