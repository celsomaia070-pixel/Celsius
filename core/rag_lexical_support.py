"""Conservative lexical bridges for the offline extractive RAG draft.

These are finite, inspectable wording equivalences, not semantic entailment.
"""

from __future__ import annotations

import re

from core.message_intent import normalize_text

_HOUR_RE = re.compile(r"\b(?:[01]?\d|2[0-3])h(?:\d{2})?\b")
_LOAN_END_WORDS = frozenset({"termina", "terminam", "encerra", "encerram"})
_CREDENTIAL_TARGETS = frozenset({"senha", "password", "pin", "codigo"})
_CREDENTIAL_RELATION = re.compile(
    r"\b(senha|password|pin|codigo)\s+(?:d[ao]s?|de)\s+(?:o\s+|a\s+)?([a-z0-9]+)\b"
)
_LOCATION_SUBJECT = re.compile(
    r"\bonde\s+(?:fica|ficam|esta|estao|se\s+localiza|se\s+localizam)\s+"
    r"(?:o|a|os|as)\s+([a-z0-9]+)\b"
)
_QUANTITY_SUBJECT = re.compile(r"\bquant(?:os|as)\s+([a-z0-9]+)\b")
_TEMPERATURE_SUBJECT = re.compile(
    r"\btemperatura\s+(?:d[ao]s?|de)\s+(?:o\s+|a\s+)?([a-z0-9]+)"
    r"(?:\s+de\s+([a-z0-9]+))?\b"
)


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
    normalized_question = normalize_text(question)
    normalized_passage = normalize_text(passage)
    requested = set(normalized_question.split()) & _CREDENTIAL_TARGETS
    available = set(normalized_passage.split())
    if not requested <= available:
        return True
    relations = set(_CREDENTIAL_RELATION.findall(normalized_question))
    return bool(
        relations and not relations <= set(_CREDENTIAL_RELATION.findall(normalized_passage))
    )


def missing_location_subject(question: str, passage: str) -> bool:
    match = _LOCATION_SUBJECT.search(normalize_text(question))
    return bool(match and match.group(1) not in set(normalize_text(passage).split()))


def missing_requested_attribute(question: str, passage: str) -> bool:
    query_tokens = set(normalize_text(question).split())
    passage_tokens = set(normalize_text(passage).split())
    if "temperatura" in query_tokens and "temperatura" not in passage_tokens:
        return True
    target = _TEMPERATURE_SUBJECT.search(normalize_text(question))
    if target and any(term and term not in passage_tokens for term in target.groups()):
        return True
    match = _QUANTITY_SUBJECT.search(normalize_text(question))
    return bool(match and match.group(1) not in passage_tokens)
