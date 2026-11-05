"""Deterministic support audit for extractive RAG answers.

This is not an NLI/entailment judge. It checks that citations still resolve to
the same account-scoped source, quotes are literal, and question entities and
numbers are covered by those quotes. Semantic entailment remains unverified.
"""

from __future__ import annotations

import re

from core.message_intent import normalize_text
from core.rag_lexical_support import (
    lexical_bridge_terms,
    missing_credential_topic,
    missing_location_subject,
    missing_requested_attribute,
)
from core.rag_untrusted_text import contains_untrusted_instruction

_STOPWORDS = frozenset(
    normalize_text(
        "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem "
        "e ou que qual quais quando onde como quem quanto quantos quantas se ao aos "
        "ser foi for sao esta estao tem ha pode podem deve devem"
    ).split()
)
_NUMBER_RE = re.compile(r"(?<!\w)-?\d+(?:[.,]\d+)?")
_CITATION_LABEL_RE = re.compile(r" \[[^\[\]\r\n]{1,256}\]")
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")
_MAX_CITATIONS = 30
_MAX_QUOTE_CHARS = 100_000


def _tokens(text: str) -> set[str]:
    tokens = {
        token
        for token in normalize_text(text).split()
        if len(token) >= 3 and token not in _STOPWORDS and not _NUMBER_RE.fullmatch(token)
    }
    tokens.update(lexical_bridge_terms(text))
    return tokens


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
    return {value.replace(",", ".") for value in _NUMBER_RE.findall(text.replace("−", "-"))}


def _untrusted_instruction(text: str) -> bool:
    return contains_untrusted_instruction(text)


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
            "answer_matches_citations": False,
            "citation_source_binding": False,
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
    if not isinstance(expected_owner, str) or not expected_owner.strip():
        return _invalid_result("invalid_expected_owner")

    failures = []
    texts = []
    sources_current = True
    quotes_literal = True
    owner_scope = True
    no_untrusted = True
    citations_valid = True
    citation_source_binding = True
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
        if (
            getattr(snapshot, "source_id", None) != chunk_id
            or getattr(snapshot, "document_id", None) != document_id
        ):
            citation_source_binding = False
            failures.append("citation_source_mismatch")
        text = getattr(snapshot, "text", None)
        if not isinstance(text, str) or not text:
            sources_current = False
            failures.append("source_text_unavailable")
            continue
        if getattr(snapshot, "active", None) is not True:
            sources_current = False
            failures.append("source_inactive")
        if getattr(snapshot, "owner_id", None) != expected_owner:
            owner_scope = False
            failures.append("source_owner_mismatch")
        if quote not in text:
            quotes_literal = False
            failures.append("quote_not_literal")
        if _untrusted_instruction(text):
            no_untrusted = False
            failures.append("untrusted_instruction")
        texts.append(quote)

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
    # A Celsius wording bridge must be grounded within a single citation:
    # joining unrelated fragments must not fabricate a temperature statement.
    question_words = set(normalize_text(question).split())
    combined_words = set(normalize_text(combined).split())
    implicit_temperature = "temperatura" in question_words and "temperatura" not in combined_words
    attribute_supported = not missing_requested_attribute(question, combined)
    if implicit_temperature:
        attribute_supported = attribute_supported and any(
            not missing_requested_attribute(question, quote) for quote in texts
        )
    question_supported = (
        bool(question_tokens)
        and coverage >= 0.5
        and names_supported
        and not missing_credential_topic(question, combined)
        and not missing_location_subject(question, combined)
        and attribute_supported
    )
    if not question_supported:
        failures.append("question_not_covered")
    if not numbers_supported:
        failures.append("question_numbers_not_covered")

    answer_numbers_supported = True
    if (
        isinstance(answer_text, str)
        and answer_text
        and not _numbers(_CITATION_LABEL_RE.sub("", answer_text)) <= source_numbers
    ):
        answer_numbers_supported = False
        failures.append("answer_numbers_not_in_sources")

    answer_matches_citations = isinstance(
        answer_text, str
    ) and answer_text == "Com base nas fontes: " + " ".join(
        f'"{citation["quote"]}" [{citation["document_id"]}]'
        for citation in citations
        if isinstance(citation, dict)
        and isinstance(citation.get("quote"), str)
        and isinstance(citation.get("document_id"), str)
    )
    if not answer_matches_citations:
        failures.append("answer_not_extractive_citations")

    checks = {
        "citations_valid": citations_valid,
        "sources_current": sources_current,
        "quotes_literal": quotes_literal,
        "owner_scope": owner_scope,
        "question_supported": question_supported,
        "numbers_supported": numbers_supported and answer_numbers_supported,
        "no_untrusted_instruction": no_untrusted,
        "answer_matches_citations": answer_matches_citations,
        "citation_source_binding": citation_source_binding,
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
