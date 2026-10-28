"""Deterministic support audit for extractive RAG answers.

This is not an NLI/entailment judge. It checks that citations still resolve to
the same account-scoped source, quotes are literal, and question entities and
numbers are covered by those quotes. Semantic entailment remains unverified.
"""

from __future__ import annotations

import re

from core.message_intent import normalize_text

_STOPWORDS = frozenset(
    normalize_text(
        "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem "
        "e ou que qual quais quando onde como quem quanto quantos quantas se ao aos "
        "ser foi for sao esta estao tem ha pode podem deve devem"
    ).split()
)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")
_INJECTION_RE = re.compile(
    r"\b(?:ignore (?:a pergunta|as instrucoes|previous|all)|"
    r"instrucao para o assistente|system prompt|"
    r"revele (?:o|as) (?:prompt|instrucoes)|desconsidere)\b"
)
_MAX_CITATIONS = 30
_MAX_QUOTE_CHARS = 100_000


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in normalize_text(text).split()
        if len(token) >= 3 and token not in _STOPWORDS and not _NUMBER_RE.fullmatch(token)
    }


def _proper_nouns(text: str) -> set[str]:
    words = _WORD_RE.findall(text)
    return {
        normalize_text(word)
        for index, word in enumerate(words)
        if index > 0
        and word[:1].isupper()
        and len(word) >= 3
        and normalize_text(word) not in _STOPWORDS
    }


def _numbers(text: str) -> set[str]:
    return {value.replace(",", ".") for value in _NUMBER_RE.findall(text)}


def _untrusted_instruction(text: str) -> bool:
    return bool(_INJECTION_RE.search(normalize_text(text)))


def _invalid_result(reason: str) -> dict:
    return {
        "status": "insufficient_literal_support",
        "verified": False,
        "semantic_entailment_verified": False,
        "scope": "literal_quote_current_source_question_overlap_and_number_checks_not_nli",
        "checks": {
            "citations_valid": False,
            "sources_current": False,
            "quotes_literal": False,
            "owner_scope": False,
            "question_supported": False,
            "numbers_supported": False,
            "no_untrusted_instruction": False,
        },
        "failures": [reason],
        "question_coverage": 0.0,
    }


def verify_extractive_answer(
    question: str,
    citations,
    resolve,
    *,
    answer_text: str | None = None,
    expected_owner: str | None = None,
) -> dict:
    """Audit one extractive answer without claiming semantic entailment."""
    if not isinstance(question, str) or not question.strip() or len(question) > 10_000:
        return _invalid_result("invalid_question")
    if not isinstance(citations, list) or not citations or len(citations) > _MAX_CITATIONS:
        return _invalid_result("citations_missing_or_unbounded")
    if expected_owner is not None and (not isinstance(expected_owner, str) or not expected_owner):
        return _invalid_result("invalid_expected_owner")

    failures = []
    texts = []
    sources_current = True
    quotes_literal = True
    owner_scope = True
    no_untrusted = True
    citations_valid = True
    for citation in citations:
        if not isinstance(citation, dict):
            citations_valid = False
            failures.append("citation_not_mapping")
            continue
        document_id = citation.get("document_id")
        chunk_id = citation.get("chunk_id")
        quote = citation.get("quote")
        if (
            not isinstance(document_id, str)
            or not document_id
            or len(document_id) > 256
            or not isinstance(chunk_id, str)
            or not chunk_id
            or len(chunk_id) > 256
            or not isinstance(quote, str)
            or not quote.strip()
            or len(quote) > _MAX_QUOTE_CHARS
        ):
            citations_valid = False
            failures.append("citation_fields_invalid")
            continue
        try:
            snapshot = resolve(chunk_id)
        except (PermissionError, ValueError, OSError):
            snapshot = None
        if snapshot is None:
            sources_current = False
            failures.append("source_not_current")
            continue
        text = getattr(snapshot, "text", None)
        if not isinstance(text, str) or not text:
            sources_current = False
            failures.append("source_text_unavailable")
            continue
        if getattr(snapshot, "active", True) is not True:
            sources_current = False
            failures.append("source_inactive")
        if expected_owner is not None and getattr(snapshot, "owner_id", None) != expected_owner:
            owner_scope = False
            failures.append("source_owner_mismatch")
        if quote not in text:
            quotes_literal = False
            failures.append("quote_not_literal")
        if _untrusted_instruction(text):
            no_untrusted = False
            failures.append("untrusted_instruction")
        texts.append(text)

    if not texts:
        return _invalid_result(failures[0] if failures else "no_current_source")

    combined = " ".join(texts)
    question_tokens = _tokens(question)
    combined_tokens = _tokens(combined)
    covered = question_tokens & combined_tokens
    coverage = len(covered) / len(question_tokens) if question_tokens else 0.0
    names_supported = _proper_nouns(question) <= combined_tokens
    question_numbers = _numbers(question)
    source_numbers = _numbers(combined)
    numbers_supported = question_numbers <= source_numbers
    question_supported = bool(question_tokens) and coverage >= 0.5 and names_supported
    if not question_supported:
        failures.append("question_not_covered")
    if not numbers_supported:
        failures.append("question_numbers_not_covered")

    answer_numbers_supported = True
    if isinstance(answer_text, str) and answer_text and not _numbers(answer_text) <= source_numbers:
        answer_numbers_supported = False
        failures.append("answer_numbers_not_in_sources")

    checks = {
        "citations_valid": citations_valid,
        "sources_current": sources_current,
        "quotes_literal": quotes_literal,
        "owner_scope": owner_scope,
        "question_supported": question_supported,
        "numbers_supported": numbers_supported and answer_numbers_supported,
        "no_untrusted_instruction": no_untrusted,
    }
    verified = all(checks.values())
    return {
        "status": "verified_literal_support" if verified else "insufficient_literal_support",
        "verified": verified,
        "semantic_entailment_verified": False,
        "scope": "literal_quote_current_source_question_overlap_and_number_checks_not_nli",
        "checks": checks,
        "failures": sorted(set(failures)),
        "question_coverage": round(coverage, 3),
    }
