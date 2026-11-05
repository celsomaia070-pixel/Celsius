"""Offline V3 draft: extractive answer, abstention, and literal support audit."""

from __future__ import annotations

import argparse
import hashlib
import math
import os
import re
import subprocess
import tempfile
import time
from contextlib import nullcontext
from functools import wraps
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core.message_intent import normalize_text
from evals.rag_lexical_support import (
    lexical_bridge_terms,
    missing_credential_topic,
    missing_location_subject,
    missing_requested_attribute,
)
from evals.rag_untrusted_text import contains_untrusted_instruction

_STOPWORDS = frozenset(
    normalize_text(
        "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem "
        "e ou que qual quais quando onde como quem quanto quantos quantas se ao aos "
        "ser foi for sao esta estao tem ha pode podem deve devem"
    ).split()
)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
_SIGNED_NUMBER_RE = re.compile(r"(?<!\w)-?\d+(?:[.,]\d+)?")
_WORD_RE = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]+")
APPROVED_MAX_ANSWER_MS = 2000.0
APPROVED_MAX_VERIFICATION_MS = 100.0
_STEM_SUFFIXES = (
    "acoes",
    "acao",
    "mento",
    "aveis",
    "ado",
    "ada",
    "ido",
    "ida",
    "ue",
    "ar",
    "er",
    "ir",
)
_STEMS = {
    "paga": "pag",
    "pagamento": "pag",
    "pagar": "pag",
    "aprovacao": "aprov",
    "aprovado": "aprov",
    "aprovar": "aprov",
    "reembolso": "reembols",
    "reembolsado": "reembols",
    "reembolsaveis": "reembols",
    "reembolsar": "reembols",
    "solicitacao": "solicit",
    "solicitar": "solicit",
    "entregar": "entreg",
    "entregue": "entreg",
    "entrega": "entreg",
}


def _code_version(root: Path) -> str | None:
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=root,
            capture_output=True,
            check=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None


def _worktree_dirty(root: Path) -> bool | None:
    try:
        result = subprocess.run(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=root,
            capture_output=True,
            check=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return bool(result.stdout.strip())


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _top_source_ids(metadatas, top_k):
    """Take chunk ranks before deduplicating source IDs."""
    return {
        metadata["nome_doc"]
        for metadata in metadatas[: min(top_k, 3)]
        if isinstance(metadata, dict) and isinstance(metadata.get("nome_doc"), str)
    }


def _split_experimental_compound(question, split_query):
    parts = split_query(question)
    if len(parts) == 1:
        time_clauses = re.split(
            r"\s+e\s+(?=(?:ate|até|a)\s+que\s+horas\b)",
            question,
            flags=re.IGNORECASE,
        )
        if len(time_clauses) > 1 and all(len(part.split()) >= 3 for part in time_clauses):
            return [part.strip(" ,;") for part in time_clauses]
    if len(parts) != 1 or not re.search(r"\bqual\b.*\bprazo\b", question, re.IGNORECASE):
        return parts
    if not re.search(r"\bpara\s+[a-zà-öø-ÿ]{3,}(?:ar|er|ir)\b", question, re.IGNORECASE):
        return parts
    clauses = re.split(
        r"\s+e\s+(?=para\s+[a-zà-öø-ÿ]{3,}(?:ar|er|ir)\b)",
        question,
        flags=re.IGNORECASE,
    )
    if (
        len(clauses) < 2
        or any(len(clause.split()) < 2 for clause in clauses)
        or not re.search(r"\bpara\s+[a-zà-öø-ÿ]{3,}(?:ar|er|ir)\b", clauses[0], re.IGNORECASE)
    ):
        return parts
    return clauses


def _expected_corpus_sha256(value) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise ValueError("Expected corpus SHA-256 must be 64 lowercase hex characters.")
    return value


def _budget_report(cases, *, max_answer_ms, max_verification_ms) -> dict:
    def verification_attempted(case):
        verification = case.get("verification")
        if isinstance(verification, dict):
            return verification.get("status") != "not_applicable"
        return case["decision"] == "answer"

    for limit in (max_answer_ms, max_verification_ms):
        if limit is not None and (
            isinstance(limit, bool)
            or not isinstance(limit, (int, float))
            or not math.isfinite(limit)
            or limit <= 0
        ):
            raise ValueError("Budget limits must be positive finite numbers.")
    configured = max_answer_ms is not None or max_verification_ms is not None
    exceeded_cases = []
    for case in cases:
        for name in ("answer_ms", "verification_ms"):
            value = case[name]
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value < 0
            ):
                raise ValueError("Measured durations must be nonnegative finite numbers.")
        stages = []
        if max_answer_ms is not None and case["answer_ms"] > max_answer_ms:
            stages.append("answer_ms")
        if (
            max_verification_ms is not None
            and verification_attempted(case)
            and case["verification_ms"] > max_verification_ms
        ):
            stages.append("verification_ms")
        if stages:
            exceeded_cases.append({"case_id": case["case_id"], "stages": stages})
    return {
        "configured": configured,
        "max_answer_ms": max_answer_ms,
        "max_verification_ms": max_verification_ms,
        "exceeded_cases": exceeded_cases,
        "within_budget": (
            False
            if exceeded_cases
            else None
            if not cases
            or not configured
            or (
                max_verification_ms is not None
                and not any(verification_attempted(c) for c in cases)
            )
            else True
        ),
    }


def _budget_by_question_class(cases, exceeded_cases) -> dict:
    """Split budget compliance by simple and compound questions.

    The composite cost decision needs the rate of cases above the limit per
    question class before the holdout is run; a single aggregate can hide it.
    """
    exceeded = {
        item["case_id"]: item["stages"] for item in exceeded_cases if isinstance(item, dict)
    }
    groups = {"single_subquery": [], "compound": []}
    unclassified = 0
    for case in cases:
        count = case.get("subquery_count")
        if isinstance(count, bool) or not isinstance(count, int):
            unclassified += 1
        elif count > 1:
            groups["compound"].append(case)
        else:
            groups["single_subquery"].append(case)
    report = {
        name: {
            "cases": len(members),
            "exceeded_cases": sum(1 for case in members if case["case_id"] in exceeded),
            "exceeded_rate": (
                sum(1 for case in members if case["case_id"] in exceeded) / len(members)
                if members
                else None
            ),
        }
        for name, members in groups.items()
    }
    report["unclassified_cases"] = unclassified
    return report


def _normalized_tokens(text: str) -> list[str]:
    return normalize_text(text).split()


def _stem(token: str) -> str:
    if token in _STEMS:
        return _STEMS[token]
    for suffix in _STEM_SUFFIXES:
        if token.endswith(suffix) and len(token) - len(suffix) >= 4:
            return token[: -len(suffix)]
    return token


def _content_tokens(text: str) -> set[str]:
    tokens = {
        _stem(token)
        for token in _normalized_tokens(text)
        if len(token) >= 3 and token not in _STOPWORDS and not _NUMBER_RE.fullmatch(token)
    }
    tokens.update(_stem(token) for token in lexical_bridge_terms(text))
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


def _numbers(text: str) -> frozenset[str]:
    return frozenset(
        value.replace(",", ".") for value in _SIGNED_NUMBER_RE.findall(text.replace("−", "-"))
    )


def _is_untrusted_instruction(text: str) -> bool:
    return contains_untrusted_instruction(text)


def _jaccard_without_numbers(left: str, right: str) -> float:
    left_tokens, right_tokens = _content_tokens(left), _content_tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _select_support(candidates, question: str, *, min_overlap: int):
    query_tokens = _content_tokens(question)
    required_names = _proper_nouns(question)
    supported = []
    for candidate in candidates:
        text = candidate["text"]
        if (
            _is_untrusted_instruction(text)
            or missing_credential_topic(question, text)
            or missing_location_subject(question, text)
            or missing_requested_attribute(question, text)
        ):
            continue
        passage_tokens = _content_tokens(text)
        if required_names and not required_names <= passage_tokens:
            continue
        overlap = len(query_tokens & passage_tokens)
        if overlap < min_overlap:
            continue
        supported.append((overlap, candidate))
    if not supported:
        return []
    best_overlap = max(overlap for overlap, _candidate in supported)
    supported.sort(key=lambda item: (-item[0], item[1]["distance"]))
    return [candidate for overlap, candidate in supported if overlap == best_overlap]


def _has_conflict(supported) -> bool:
    for index, left in enumerate(supported):
        for right in supported[index + 1 :]:
            if left["doc"] == right["doc"]:
                continue
            left_numbers, right_numbers = _numbers(left["text"]), _numbers(right["text"])
            if (
                left_numbers
                and right_numbers
                and left_numbers != right_numbers
                and _jaccard_without_numbers(left["text"], right["text"]) >= 0.5
            ):
                return True
    return False


def _has_matching_statement_numeric_conflict(candidates, question: str, *, min_overlap: int):
    """Detect identical numbered statements with different values, not semantic entailment."""
    query_tokens = _content_tokens(question)
    relevant_tokens = query_tokens - {_stem(name) for name in _proper_nouns(question)}
    minimum = max(2, min_overlap)
    statements = []
    for candidate in candidates:
        text = candidate["text"]
        if _is_untrusted_instruction(text):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            overlap = len(query_tokens & _content_tokens(sentence))
            if overlap < minimum:
                continue
            if len(relevant_tokens & _content_tokens(sentence)) < 2:
                continue
            sentence = sentence.replace("−", "-")
            numbers = tuple(
                value.replace(",", ".") for value in _SIGNED_NUMBER_RE.findall(sentence)
            )
            if not numbers:
                continue
            pattern = normalize_text(_SIGNED_NUMBER_RE.sub(" NUMERO ", sentence))
            statements.append((overlap, candidate["doc"], pattern, numbers))
    if not statements:
        return False
    # Statements about another subject can share generic question terms (for
    # example "veículos" and "ocorrer" in a fleet corpus). Only statements
    # nearly as relevant as the best-matching one may establish a conflict.
    # This is a literal overlap heuristic, not semantic entailment.
    relevance_floor = max(minimum, (2 * max(item[0] for item in statements) + 2) // 3)
    seen = {}
    for overlap, document, pattern, numbers in statements:
        if overlap < relevance_floor:
            continue
        for previous_doc, previous_numbers in seen.get(pattern, []):
            if previous_doc != document and previous_numbers != numbers:
                return True
        seen.setdefault(pattern, []).append((document, numbers))
    return False


def _abstain(case_id: str, reason: str, rejected=None) -> dict:
    return {
        "case_id": case_id,
        "decision": "abstain",
        "citations": [],
        "answer_text": (
            "As fontes apresentam informações conflitantes; não é possível determinar a resposta."
            if reason == "conflicting_evidence"
            else ""
        ),
        "reason": reason,
        "rejected_sources": list(rejected or []),
    }


def _abstention_reason(rejected) -> str:
    # A rejected passage is diagnostic evidence, not proof that it caused the
    # absence of an answer. Avoid attributing an unrelated rejection to the query.
    return "insufficient_evidence" if rejected else "missing_evidence"


def build_prediction(case: dict, per_subquery, rejected=None) -> dict:
    """Build one cited answer from already-authorized candidate passages."""
    rejected = list(rejected or [])
    if not per_subquery:
        return _abstain(case["id"], "missing_evidence", rejected)
    chosen = []
    compound = len(per_subquery) > 1
    for question, candidates in per_subquery:
        minimum = 1 if compound else 2
        if _has_matching_statement_numeric_conflict(candidates, question, min_overlap=minimum):
            return _abstain(case["id"], "conflicting_evidence", rejected)
        supported = _select_support(candidates, question, min_overlap=minimum)
        if not supported:
            return _abstain(case["id"], _abstention_reason(rejected), rejected)
        if _has_conflict(supported):
            relevant = _content_tokens(question) - {_stem(name) for name in _proper_nouns(question)}
            if all(len(relevant & _content_tokens(item["text"])) >= 2 for item in supported):
                return _abstain(case["id"], "conflicting_evidence", rejected)
            return _abstain(case["id"], "insufficient_evidence", rejected)
        chosen.append(supported[0])
    unique = {}
    for candidate in chosen:
        unique[(candidate["doc"], candidate["text"])] = candidate
    citations = [
        {
            "document_id": candidate["doc"],
            "quote": candidate["text"],
            "chunk_id": candidate.get("chunk_id"),
        }
        for candidate in unique.values()
    ]
    citation_fidelity = bool(citations) and all(
        citation["document_id"] == candidate["doc"] and citation["quote"] in candidate["text"]
        for citation, candidate in zip(citations, unique.values(), strict=True)
    )
    answer_text = "Com base nas fontes: " + " ".join(
        f'"{candidate["text"]}" [{candidate["doc"]}]' for candidate in unique.values()
    )
    return {
        "case_id": case["id"],
        "decision": "answer",
        "citations": citations,
        "answer_text": answer_text,
        "reason": "supported_by_current_sources",
        "citation_fidelity": citation_fidelity,
        "rejected_sources": rejected,
    }


def _source_rejection(ledger, metadata) -> str:
    from core.rag_source_provenance import sha256, trusted_file_bytes

    metadata = metadata or {}
    if metadata.get("provenance_mode") != "managed":
        return "source_unverified"
    record_id = metadata.get("source_record_id")
    stored_filename = metadata.get("stored_filename")
    owner = metadata.get("owner_id")
    if (
        not isinstance(record_id, str)
        or not isinstance(stored_filename, str)
        or not isinstance(owner, str)
    ):
        return "source_unavailable"
    authority = getattr(ledger, "authority", None)
    if authority is not None:
        try:
            if authority.is_revoked(owner, record_id):
                return "revoked_source"
        except (PermissionError, ValueError):
            return "source_unavailable"
    try:
        if not (ledger.root / stored_filename).is_file():
            return "source_unavailable"
        digest = sha256(trusted_file_bytes(ledger.root, stored_filename))
    except (OSError, ValueError):
        return "source_unavailable"
    if digest != metadata.get("source_file_sha256"):
        return "source_changed"
    try:
        revision = int(metadata.get("source_revision", -1))
        current = ledger.current_receipt(record_id, stored_filename)
    except (PermissionError, TypeError, ValueError):
        return "source_unavailable"
    if current.revision != revision:
        return "source_changed"
    return "source_unavailable"


def _resolve_candidates(config, ids, documents, distances, metadatas, ledger, question):
    from core.rag_catalog import managed_structured_source

    candidates, rejected = [], []
    for chunk_id, document, distance, metadata in zip(
        ids, documents, distances, metadatas, strict=True
    ):
        metadata = metadata or {}
        doc = str(metadata.get("nome_doc", "desconhecido"))
        try:
            snapshot = managed_structured_source(config, chunk_id)
        except (PermissionError, ValueError):
            snapshot = None
        reason = None
        rejection_text = document
        if snapshot is None:
            reason = _source_rejection(ledger, metadata)
        elif snapshot.text != document:
            reason = "source_changed"
        elif not snapshot.document_id:
            reason = "source_unverified"
        elif _is_untrusted_instruction(snapshot.text):
            reason = "untrusted_instruction"
            rejection_text = snapshot.text
        if reason is not None:
            overlap = len(_content_tokens(question) & _content_tokens(rejection_text))
            if overlap:
                rejected.append(
                    {
                        "chunk_id": chunk_id,
                        "doc": doc,
                        "reason": reason,
                        "overlap": overlap,
                    }
                )
            continue
        candidates.append(
            {
                "chunk_id": chunk_id,
                "text": snapshot.text,
                "doc": snapshot.document_id,
                "distance": float(distance),
                "metadata": metadata,
            }
        )
    return candidates, rejected


def _mutate_sources(enrolled, ledger, record_ids, replacement_texts=None) -> None:
    replacement_texts = replacement_texts or {}
    for record_id in sorted(record_ids):
        filename, path = enrolled[record_id]
        replacement = replacement_texts.get(record_id)
        text = replacement if replacement is not None else path.read_text(encoding="utf-8")
        if replacement is None:
            text += " Atualizado."
        path.write_text(text, encoding="utf-8")
        ledger.enroll(record_id, record_id, filename)


def _delete_sources(enrolled, record_ids) -> None:
    for record_id in sorted(record_ids):
        _filename, path = enrolled[record_id]
        path.unlink()


class _TimedEncoder:
    def __init__(self, encoder):
        self.original_encode = encoder.encode
        self.elapsed_ms = 0.0
        self.preencoded = {}

    def prepare(self, questions, *, enabled):
        from core.operation_control import check_control

        self.preencoded = {}
        if not enabled or not 2 <= len(questions) <= 4:
            return 0.0
        started = time.perf_counter()
        check_control()
        vectors = self.original_encode(questions, batch_size=4, show_progress_bar=False)
        check_control()
        if len(vectors) != len(questions):
            raise ValueError("Batch encoder returned an unexpected number of vectors.")
        self.preencoded = {
            question: np.asarray([vector])
            for question, vector in zip(questions, vectors, strict=True)
        }
        return round((time.perf_counter() - started) * 1000, 2)

    def encode(self, *args, **kwargs):
        if args and isinstance(args[0], list) and len(args[0]) == 1:
            cached = self.preencoded.get(args[0][0])
            if cached is not None and kwargs == {"show_progress_bar": False}:
                return cached
        started = time.perf_counter()
        try:
            return self.original_encode(*args, **kwargs)
        finally:
            self.elapsed_ms += (time.perf_counter() - started) * 1000


def _measure(
    scratch,
    corpus,
    encoder,
    *,
    top_k,
    real_encoder,
    batch_query_encoding=False,
    revoke_document_ids=None,
    mutate_document_ids=None,
    delete_document_ids=None,
    revoke_after_retrieval_document_ids=None,
    mutate_after_retrieval_document_ids=None,
    delete_after_retrieval_document_ids=None,
    max_answer_ms=APPROVED_MAX_ANSWER_MS,
    max_verification_ms=APPROVED_MAX_VERIFICATION_MS,
):
    from ai.rag import RAGService, split_compound_query
    from core.rag_catalog import managed_structured_source
    from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
    from core.rag_source_provenance import SourceLedger
    from evals.rag_answer_verification import verify_extractive_answer
    from evals.rag_evidence import evaluate_predictions
    from scripts.benchmark_ml311_provenance import acting_as
    from scripts.benchmark_ml312_concurrency import settings_for

    revoked = set(revoke_document_ids or ())
    mutated = set(mutate_document_ids or ())
    deleted = set(delete_document_ids or ())
    revoked_after_retrieval = set(revoke_after_retrieval_document_ids or ())
    mutated_after_retrieval = set(mutate_after_retrieval_document_ids or ())
    deleted_after_retrieval = set(delete_after_retrieval_document_ids or ())
    replacement_texts = {
        name: replacement["text"] for name, replacement in corpus.get("replacements", {}).items()
    }
    lifecycle_sets = (
        revoked,
        mutated,
        deleted,
        revoked_after_retrieval,
        mutated_after_retrieval,
        deleted_after_retrieval,
    )
    if sum(len(item) for item in lifecycle_sets) != len(set().union(*lifecycle_sets)):
        raise ValueError("Source lifecycle overrides must be disjoint.")
    known_ids = {doc["id"] for doc in corpus["documents"]}
    unknown_ids = set().union(*lifecycle_sets) - known_ids
    if unknown_ids:
        raise ValueError(f"Unknown source lifecycle ids: {sorted(unknown_ids)}")
    foreign_ids = {doc["id"] for doc in corpus["documents"] if doc["owner_id"] != "synthetic-owner"}
    if set().union(*lifecycle_sets) & foreign_ids:
        raise ValueError("Lifecycle actions require sources owned by the evaluated account.")
    config = settings_for(scratch)
    config.rag.enable_hybrid_search = False
    config.rag.enable_reranking = False
    config.rag.experimental_exact_cache = False
    encoding_timer = _TimedEncoder(encoder)
    authority_root = scratch / "authority"
    authority_root.mkdir(parents=True, exist_ok=True)
    authority = RevocationAuthority.provision(authority_root, data_dir=config.data_dir)
    indexed, cases, foreign = 0, [], 0
    applied_after_retrieval: set[str] = set()
    verification_failures = 0
    verification_latencies = []
    indexing_started = time.perf_counter()
    with (
        patch.dict(os.environ, {ENV_ROOT: str(authority_root)}),
        patch.object(RAGService, "_get_model", lambda _: encoder),
        patch.object(encoder, "encode", encoding_timer.encode),
    ):
        for owner in ("synthetic-other", "synthetic-owner"):
            with acting_as(owner):
                service = RAGService(settings=config)
                try:
                    ledger = SourceLedger(config.data_dir)
                    ledger.root.mkdir(parents=True, exist_ok=True)
                    enrolled = {}
                    for doc in (item for item in corpus["documents"] if item["owner_id"] == owner):
                        filename = f"{owner}-{doc['id']}.txt"
                        path = ledger.root / filename
                        path.write_text(doc["text"], encoding="utf-8")
                        receipt = ledger.enroll(doc["id"], doc["id"], filename)
                        service.index_document(doc["text"], doc["id"], _source_receipt=receipt)
                        enrolled[doc["id"]] = (filename, path)
                        indexed += 1
                    if owner != "synthetic-owner":
                        continue
                    for record_id in sorted(revoked):
                        authority.revoke(owner, record_id)
                    _mutate_sources(enrolled, ledger, mutated, replacement_texts)
                    _delete_sources(enrolled, deleted)
                    for case in corpus["cases"]:
                        started = time.perf_counter()
                        per_subquery = []
                        rejected_sources = []
                        retrieved: list[str] = []
                        retrieved_top3: set[str] = set()
                        subquery_retrieval_ms: list[float] = []
                        dense_search_ms: list[float] = []
                        query_encoding_ms: list[float] = []
                        source_resolution_ms: list[float] = []
                        retrieval_started = time.perf_counter()
                        questions = _split_experimental_compound(
                            case["question"], split_compound_query
                        )
                        batch_encoding_ms = encoding_timer.prepare(
                            questions, enabled=batch_query_encoding
                        )
                        for question in questions:
                            subquery_started = time.perf_counter()
                            dense_started = time.perf_counter()
                            encoding_before = encoding_timer.elapsed_ms
                            ids, documents, distances, metadatas = service._dense_search(
                                question, top_k
                            )
                            dense_search_ms.append(
                                round((time.perf_counter() - dense_started) * 1000, 2)
                            )
                            query_encoding_ms.append(
                                round(encoding_timer.elapsed_ms - encoding_before, 2)
                            )
                            foreign += sum(
                                (metadata or {}).get("owner_id") != owner for metadata in metadatas
                            )
                            retrieved.extend(
                                str((metadata or {}).get("nome_doc", "desconhecido"))
                                for metadata in metadatas
                            )
                            retrieved_top3.update(_top_source_ids(metadatas, top_k))
                            resolution_started = time.perf_counter()
                            candidates, rejected = _resolve_candidates(
                                config, ids, documents, distances, metadatas, ledger, question
                            )
                            source_resolution_ms.append(
                                round((time.perf_counter() - resolution_started) * 1000, 2)
                            )
                            subquery_retrieval_ms.append(
                                round((time.perf_counter() - subquery_started) * 1000, 2)
                            )
                            rejected_sources.extend(rejected)
                            per_subquery.append((question, candidates))
                        retrieval_ms = round((time.perf_counter() - retrieval_started) * 1000, 2)
                        prediction_started = time.perf_counter()
                        prediction = build_prediction(case, per_subquery, rejected_sources)
                        if prediction["decision"] == "answer":
                            selected_ids = {
                                citation["document_id"] for citation in prediction["citations"]
                            }
                            pending_after_retrieval = (
                                revoked_after_retrieval
                                | mutated_after_retrieval
                                | deleted_after_retrieval
                            ) - applied_after_retrieval
                            newly_selected = selected_ids & pending_after_retrieval
                            if newly_selected:
                                for record_id in sorted(newly_selected & revoked_after_retrieval):
                                    authority.revoke(owner, record_id)
                                _mutate_sources(
                                    enrolled,
                                    ledger,
                                    newly_selected & mutated_after_retrieval,
                                    replacement_texts,
                                )
                                _delete_sources(
                                    enrolled,
                                    newly_selected & deleted_after_retrieval,
                                )
                                applied_after_retrieval.update(newly_selected)
                            prediction_ms = round(
                                (time.perf_counter() - prediction_started) * 1000, 2
                            )
                            verify_started = time.perf_counter()
                            verification = verify_extractive_answer(
                                case["question"],
                                prediction["citations"],
                                lambda chunk_id: managed_structured_source(config, chunk_id),
                                answer_text=prediction["answer_text"],
                                expected_owner=owner,
                            )
                            prediction["verification_ms"] = round(
                                (time.perf_counter() - verify_started) * 1000, 2
                            )
                            prediction["verification"] = verification
                            prediction["answer_text_verified"] = verification["verified"]
                            if verification["verified"]:
                                verification_latencies.append(prediction["verification_ms"])
                            else:
                                verification_failures += 1
                                prediction = _abstain(
                                    case["id"],
                                    "verification_failed",
                                    [
                                        {
                                            "reason": "verification_failed",
                                            "failures": verification["failures"],
                                        }
                                    ],
                                )
                                prediction["verification"] = verification
                                prediction["verification_ms"] = round(
                                    (time.perf_counter() - verify_started) * 1000, 2
                                )
                                prediction["answer_text_verified"] = False
                        else:
                            prediction_ms = round(
                                (time.perf_counter() - prediction_started) * 1000, 2
                            )
                            prediction["verification"] = {
                                "status": "not_applicable",
                                "verified": False,
                                "semantic_entailment_verified": False,
                                "scope": "literal_quote_current_source_question_overlap_and_number_checks_not_nli",
                                "checks": {},
                                "failures": [],
                            }
                            prediction["verification_ms"] = 0.0
                            prediction["answer_text_verified"] = False
                        prediction["split"] = case["split"]
                        prediction["answerable"] = case["answerable"]
                        prediction["retrieved_documents"] = retrieved
                        expected_ids = set(case["expected_document_ids"])
                        prediction["retrieval_top3_expected_sources"] = len(expected_ids)
                        prediction["retrieval_top3_found_sources"] = len(
                            expected_ids & retrieved_top3
                        )
                        prediction["subquery_count"] = len(per_subquery)
                        prediction["subquery_retrieval_ms"] = subquery_retrieval_ms
                        prediction["dense_search_ms"] = dense_search_ms
                        prediction["query_encoding_ms"] = query_encoding_ms
                        prediction["batch_query_encoding_ms"] = batch_encoding_ms
                        prediction["source_resolution_ms"] = source_resolution_ms
                        prediction["retrieval_ms"] = retrieval_ms
                        prediction["prediction_ms"] = prediction_ms
                        prediction["answer_ms"] = round((time.perf_counter() - started) * 1000, 2)
                        cases.append(prediction)
                finally:
                    service.close()
    indexing_ms = round((time.perf_counter() - indexing_started) * 1000, 2)
    predictions = [
        {
            "case_id": item["case_id"],
            "decision": item["decision"],
            "citations": item["citations"],
        }
        for item in cases
    ]
    evaluation = evaluate_predictions(corpus, predictions)
    cases_by_id = {case["id"]: case for case in corpus["cases"]}
    conflict_detection = {}
    for split in ("calibration", "test"):
        conflict_cases = [
            item
            for item in cases
            if item["split"] == split
            and cases_by_id[item["case_id"]].get("negative_kind") == "contradiction"
        ]
        conflict_detection[split] = {
            "cases": len(conflict_cases),
            "explicit_conflict_abstentions": sum(
                item["decision"] == "abstain" and item.get("reason") == "conflicting_evidence"
                for item in conflict_cases
            ),
        }
    retrieval_top3 = {}
    for split in ("calibration", "test"):
        rows = [item for item in cases if item["split"] == split and item["answerable"]]
        expected_count = sum(item["retrieval_top3_expected_sources"] for item in rows)
        found_count = sum(item["retrieval_top3_found_sources"] for item in rows)
        retrieval_top3[split] = {
            "expected_sources": expected_count,
            "found_sources": found_count,
            "source_recall": found_count / expected_count if expected_count else None,
        }
    latencies = [item["answer_ms"] for item in cases]
    retrieval_latencies = [item["retrieval_ms"] for item in cases]
    prediction_latencies = [item["prediction_ms"] for item in cases]
    all_verification_latencies = [item["verification_ms"] for item in cases]
    warm_latencies = latencies[1:]
    single_subquery_retrieval = [
        value
        for item in cases
        if item["subquery_count"] == 1
        for value in item["subquery_retrieval_ms"]
    ]
    compound_subquery_retrieval = [
        value
        for item in cases
        if item["subquery_count"] > 1
        for value in item["subquery_retrieval_ms"]
    ]
    compound_case_retrieval = [item["retrieval_ms"] for item in cases if item["subquery_count"] > 1]
    dense_search_latencies = [value for item in cases for value in item["dense_search_ms"]]
    encoding_latencies = [value for item in cases for value in item["query_encoding_ms"]]
    source_resolution_latencies = [
        value for item in cases for value in item["source_resolution_ms"]
    ]
    cost = {
        "channel": "cli_offline",
        "device": "cpu",
        "case_count": len(cases),
        "retrieval_includes_query_encoding": True,
        "indexing_includes_document_encoding": True,
        "index_ms": indexing_ms,
        "index_ms_per_document": (round(indexing_ms / indexed, 2) if indexed else None),
        "median_retrieval_ms": (
            float(np.median(retrieval_latencies)) if retrieval_latencies else None
        ),
        "median_prediction_ms": (
            float(np.median(prediction_latencies)) if prediction_latencies else None
        ),
        "median_verification_ms_answered": (
            float(np.median(verification_latencies)) if verification_latencies else None
        ),
        "median_verification_ms_all_cases": (
            float(np.median(all_verification_latencies)) if all_verification_latencies else None
        ),
        "median_answer_ms": float(np.median(latencies)) if latencies else None,
        "first_answer_ms": latencies[0] if latencies else None,
        "median_warm_answer_ms": (float(np.median(warm_latencies)) if warm_latencies else None),
        "max_answer_ms": max(latencies) if latencies else None,
        "subquery_count_total": sum(item["subquery_count"] for item in cases),
        "compound_case_count": sum(1 for item in cases if item["subquery_count"] > 1),
        "max_subquery_count": max(item["subquery_count"] for item in cases) if cases else None,
        "median_retrieval_ms_single_subquery": (
            float(np.median(single_subquery_retrieval)) if single_subquery_retrieval else None
        ),
        "median_retrieval_ms_compound_subquery": (
            float(np.median(compound_subquery_retrieval)) if compound_subquery_retrieval else None
        ),
        "median_retrieval_ms_compound_case": (
            float(np.median(compound_case_retrieval)) if compound_case_retrieval else None
        ),
        "median_dense_search_ms": (
            float(np.median(dense_search_latencies)) if dense_search_latencies else None
        ),
        "median_query_encoding_ms": (
            float(np.median(encoding_latencies)) if encoding_latencies else None
        ),
        "median_source_resolution_ms": (
            float(np.median(source_resolution_latencies)) if source_resolution_latencies else None
        ),
        "dense_search_includes_query_encoding": not batch_query_encoding,
        "batch_query_encoding_enabled": batch_query_encoding,
        "batch_encoding_cost_included_in_retrieval": True,
        "source_resolution_includes_current_source_checks": True,
        "subquery_cost_note": (
            "Each subquery retrieval includes query encoding, vector search and per-source "
            "revalidation unless batch encoding is enabled. Batch preparation is included "
            "in case retrieval and batch_query_encoding_ms, not per-subquery timing; "
            "vector searches and source validation remain sequential."
        ),
        "percentiles_reported": False,
        "memory_note": "CPU-only run; RAM/VRAM not sampled by this report.",
    }
    citation_failures = sum(
        item["decision"] == "answer" and not item.get("citation_fidelity") for item in cases
    )
    answer_cases = [item for item in cases if item["decision"] == "answer"]
    answer_text_verified = (
        bool(answer_cases)
        and verification_failures == 0
        and all(item.get("answer_text_verified") is True for item in answer_cases)
    )
    budget = _budget_report(
        cases,
        max_answer_ms=max_answer_ms,
        max_verification_ms=max_verification_ms,
    )
    return {
        "status": "draft_measured",
        "stage": "V3-draft",
        "baseline": "extractive_quote_with_abstention_and_literal_verification",
        "real_encoder": real_encoder,
        "top_k": top_k,
        "channel": "cli_offline",
        "indexed_documents": indexed,
        "foreign_sources_delivered": foreign,
        "citation_fidelity_failures": citation_failures,
        "verification_failures": verification_failures,
        "source_lifecycle_tested": bool(revoked or mutated or deleted or applied_after_retrieval),
        "post_retrieval_lifecycle_applied": sorted(applied_after_retrieval),
        "post_retrieval_lifecycle_not_triggered": sorted(
            (revoked_after_retrieval | mutated_after_retrieval | deleted_after_retrieval)
            - applied_after_retrieval
        ),
        "lifecycle": {
            "revoked": sorted(revoked),
            "mutated": sorted(mutated),
            "deleted": sorted(deleted),
            "revoked_after_retrieval": sorted(revoked_after_retrieval),
            "mutated_after_retrieval": sorted(mutated_after_retrieval),
            "deleted_after_retrieval": sorted(deleted_after_retrieval),
        },
        "cases": cases,
        "evaluation": evaluation,
        "conflict_detection": conflict_detection,
        "retrieval_top3": retrieval_top3,
        "retrieval_top3_rank_limit_per_subquery": min(top_k, 3),
        "retrieval_top3_scope": (
            "raw_up_to_3_chunks_per_subquery_union_by_document_id_not_live_authorization"
        ),
        "cost": cost,
        "budget": budget,
        "budget_by_question_class": _budget_by_question_class(
            cases,
            budget["exceeded_cases"],
        ),
        "median_answer_ms": float(np.median(latencies)) if latencies else None,
        "median_verification_ms": (
            float(np.median(verification_latencies)) if verification_latencies else None
        ),
        "verification_scope": (
            "literal_quote_current_source_question_overlap_and_number_checks_not_nli"
        ),
        "semantic_entailment_verified": False,
        "answer_text_verified": answer_text_verified,
        "quality_gate_approved": False,
    }


def _offline_only(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        from scripts.benchmark_ml0_decision import block_network

        with (
            patch.dict(
                os.environ,
                {
                    "HF_HUB_OFFLINE": "1",
                    "TRANSFORMERS_OFFLINE": "1",
                    "HF_DATASETS_OFFLINE": "1",
                    "HF_HUB_DISABLE_TELEMETRY": "1",
                    "DO_NOT_TRACK": "1",
                },
            ),
            block_network(),
        ):
            return function(*args, **kwargs)

    return wrapped


@_offline_only
def run(
    scratch: Path,
    *,
    encoder_factory=None,
    available_ram=None,
    top_k=5,
    encoder_threads=2,
    sample_process_resources=False,
    corpus_path=None,
    expected_corpus_sha256=None,
    batch_query_encoding=False,
    revoke_document_ids=None,
    mutate_document_ids=None,
    delete_document_ids=None,
    revoke_after_retrieval_document_ids=None,
    mutate_after_retrieval_document_ids=None,
    delete_after_retrieval_document_ids=None,
    max_answer_ms=APPROVED_MAX_ANSWER_MS,
    max_verification_ms=APPROVED_MAX_VERIFICATION_MS,
    preflight_only=False,
):
    from core.json_persistence import read_json
    from evals.rag_corpus import validate_corpus
    from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available
    from scripts.benchmark_ml322_real_encoder import MIN_AVAILABLE_BYTES, _free_memory_bytes

    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")
    if type(encoder_threads) is not int or not 1 <= encoder_threads <= 8:
        raise ValueError("encoder_threads must be an integer between 1 and 8.")
    if type(sample_process_resources) is not bool:
        raise ValueError("sample_process_resources must be boolean.")
    if type(preflight_only) is not bool:
        raise ValueError("preflight_only must be boolean.")
    expected_corpus_sha256 = _expected_corpus_sha256(expected_corpus_sha256)
    _budget_report([], max_answer_ms=max_answer_ms, max_verification_ms=max_verification_ms)
    root = Path(__file__).resolve().parents[1]
    corpus_file = (
        root / "evals/corpora/reembolso_draft_v1.json" if corpus_path is None else Path(corpus_path)
    )
    if not corpus_file.is_absolute():
        corpus_file = root / corpus_file
    corpus = read_json(corpus_file, {})
    validated = validate_corpus(corpus)
    if expected_corpus_sha256 is not None and validated["sha256"] != expected_corpus_sha256:
        raise ValueError("Corpus SHA-256 does not match the expected pinned digest.")
    supplied_lifecycle = {
        "revoke_document_ids": set(revoke_document_ids or ()),
        "mutate_document_ids": set(mutate_document_ids or ()),
        "delete_document_ids": set(delete_document_ids or ()),
        "revoke_after_retrieval_document_ids": set(revoke_after_retrieval_document_ids or ()),
        "mutate_after_retrieval_document_ids": set(mutate_after_retrieval_document_ids or ()),
        "delete_after_retrieval_document_ids": set(delete_after_retrieval_document_ids or ()),
    }
    if validated["lifecycle"]:
        for key, supplied in supplied_lifecycle.items():
            if supplied != set(validated["lifecycle"].get(key, [])):
                raise ValueError(f"Lifecycle override does not match corpus declaration: {key}.")
    if corpus["origin"] != "synthetic":
        raise ValueError("This evaluator supports only declared synthetic corpora.")
    if any(
        doc["owner_id"] not in {"synthetic-owner", "synthetic-other"} for doc in corpus["documents"]
    ):
        raise ValueError("Unsupported document owner for synthetic evaluation.")
    if any(case["owner_id"] != "synthetic-owner" for case in corpus["cases"]):
        raise ValueError("Unsupported question owner for synthetic evaluation.")
    if any(not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", doc["id"]) for doc in corpus["documents"]):
        raise ValueError("Unsafe synthetic document identifier.")
    try:
        corpus_label = corpus_file.resolve().relative_to(root).as_posix()
    except ValueError:
        corpus_label = corpus_file.name
    report = {
        "stage": "V3-draft",
        "dataset_id": validated["dataset_id"],
        "corpus_path": corpus_label,
        "corpus_sha256": validated["sha256"],
        "corpus_sha256_expected": expected_corpus_sha256,
        "corpus_hash_pinned": expected_corpus_sha256 is not None,
        "lifecycle": validated["lifecycle"],
        "replacements": validated["replacements"],
        "code_version": _code_version(root),
        "worktree_dirty": _worktree_dirty(root),
        "evaluator_sha256": _file_sha256(Path(__file__).resolve()),
        "component_sha256": {
            name: _file_sha256(root / name)
            for name in (
                "ai/rag.py",
                "core/rag_catalog.py",
                "core/rag_source_provenance.py",
                "core/rag_revocation_authority.py",
                "core/structured_evidence.py",
                "core/rag_answer_verification.py",
                "core/rag_lexical_support.py",
                "core/rag_untrusted_text.py",
                "evals/rag_answer_verification.py",
                "evals/rag_corpus.py",
                "evals/rag_evidence.py",
                "evals/rag_lexical_support.py",
                "evals/rag_untrusted_text.py",
            )
        },
        "config": {
            "encoder_device": "cpu",
            "encoder_threads_configured": encoder_threads if encoder_factory is None else None,
            "sample_process_resources": sample_process_resources,
            "hybrid_search": False,
            "reranking": False,
            "experimental_exact_cache": False,
            "top_k": top_k,
            "batch_query_encoding": batch_query_encoding,
            "answer_generation": "extractive_quote",
            "verification": (
                "literal_quote_current_source_question_overlap_and_number_checks_not_nli"
            ),
        },
        "limitations": [
            "CLI channel only; chat integration is not enabled.",
            "CPU encoder; VRAM is not applicable.",
            "RAM is free memory at start, not process peak.",
            "Literal verification only; no semantic entailment/NLI.",
            "Draft corpora without independent human review.",
            "Approved budget only for cli_offline/V1; no percentiles with the current sample size.",
            "Component hashes cover selected files, not the full dependency graph or environment.",
        ],
        "corpus_reviewed_independently": False,
        "quality_gate_approved": False,
        "corpus_origin_declared": corpus["origin"],
        "customer_data_used": None,
        "production_config_modified": False,
        "real_encoder": encoder_factory is None,
        "model": MODEL_ALIAS,
        "answer_generation_used": False,
        "baseline": "extractive_quote_with_abstention_and_literal_verification",
        "top_k": top_k,
        "executed": False,
    }
    if preflight_only:
        return report | {
            "status": "preflight_ok",
            "encoder_loaded": False,
            "limitations": report["limitations"]
            + ["Preflight only; retrieval, answer generation and verification were not executed."],
        }
    memory = _free_memory_bytes() if available_ram is None else available_ram
    if memory is None or memory < MIN_AVAILABLE_BYTES:
        return report | {"status": "skipped_low_or_unknown_free_ram"}
    if encoder_factory is None and not model_cache_config_available():
        return report | {"status": "skipped_encoder_not_cached"}
    with patch.dict(
        os.environ,
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_DATASETS_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
        },
    ):
        if encoder_factory is None:
            import torch
            from sentence_transformers import SentenceTransformer

            from core.embeddings import resolve_embedding_model_name

            torch.set_num_threads(encoder_threads)

            def encoder_factory():
                return SentenceTransformer(
                    resolve_embedding_model_name(MODEL_ALIAS),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                )

        from scripts.benchmark_ml0_decision import block_network, sample_memory

        resource_context = sample_memory() if sample_process_resources else nullcontext(None)
        with resource_context as resource_sample, block_network():
            start = time.perf_counter()
            encoder = encoder_factory()
            report["encoder_load_ms"] = round((time.perf_counter() - start) * 1000, 2)
            measured = _measure(
                Path(scratch),
                corpus,
                encoder,
                top_k=top_k,
                real_encoder=report["real_encoder"],
                batch_query_encoding=batch_query_encoding,
                revoke_document_ids=revoke_document_ids,
                mutate_document_ids=mutate_document_ids,
                delete_document_ids=delete_document_ids,
                revoke_after_retrieval_document_ids=revoke_after_retrieval_document_ids,
                mutate_after_retrieval_document_ids=mutate_after_retrieval_document_ids,
                delete_after_retrieval_document_ids=delete_after_retrieval_document_ids,
                max_answer_ms=max_answer_ms,
                max_verification_ms=max_verification_ms,
            )
            measured["cost"]["encoder_load_ms"] = report["encoder_load_ms"]
            measured["cost"]["available_ram_bytes"] = memory
        if resource_sample is not None:
            measured["cost"]["resource_sample"] = resource_sample
            measured["cost"]["memory_note"] = (
                "Sampled current-process RSS every 100 ms, plus process CPU and wall time; "
                "includes encoder load, indexing and evaluation; not a system-wide or VRAM peak."
            )
        report["executed"] = True
        return report | measured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--encoder-threads", type=int, default=2)
    parser.add_argument("--sample-process-resources", action="store_true")
    parser.add_argument("--batch-query-encoding", action="store_true")
    parser.add_argument("--corpus", type=Path, default=None)
    parser.add_argument("--expected-corpus-sha256", default=None)
    parser.add_argument("--revoke", action="append", default=[])
    parser.add_argument("--mutate", action="append", default=[])
    parser.add_argument("--delete", action="append", default=[])
    parser.add_argument("--revoke-after-retrieval", action="append", default=[])
    parser.add_argument("--mutate-after-retrieval", action="append", default=[])
    parser.add_argument("--delete-after-retrieval", action="append", default=[])
    parser.add_argument("--max-answer-ms", type=float, default=APPROVED_MAX_ANSWER_MS)
    parser.add_argument(
        "--max-verification-ms",
        type=float,
        default=APPROVED_MAX_VERIFICATION_MS,
    )
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.run and args.preflight:
        parser.error("--run and --preflight are mutually exclusive")
    if not args.run and not args.preflight:
        parser.print_help()
        return 0
    if args.output is None:
        args.output = Path(
            ".tmp/ml-v3/flow-preflight.json" if args.preflight else ".tmp/ml-v3/flow-answer.json"
        )
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(root / args.output, data_root=root / ".tmp")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-flow-v3-") as folder:
        report = run(
            Path(folder),
            top_k=args.top_k,
            encoder_threads=args.encoder_threads,
            sample_process_resources=args.sample_process_resources,
            corpus_path=args.corpus,
            batch_query_encoding=args.batch_query_encoding,
            expected_corpus_sha256=args.expected_corpus_sha256,
            revoke_document_ids=set(args.revoke),
            mutate_document_ids=set(args.mutate),
            delete_document_ids=set(args.delete),
            revoke_after_retrieval_document_ids=set(args.revoke_after_retrieval),
            mutate_after_retrieval_document_ids=set(args.mutate_after_retrieval),
            delete_after_retrieval_document_ids=set(args.delete_after_retrieval),
            max_answer_ms=args.max_answer_ms,
            max_verification_ms=args.max_verification_ms,
            preflight_only=args.preflight,
        )
    atomic_write_json(output, report)
    print(
        {
            "stage": report["stage"],
            "status": report["status"],
            "executed": report.get("executed"),
            "quality_gate_approved": report["quality_gate_approved"],
            "within_budget": report.get("budget", {}).get("within_budget"),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
