"""Offline V3 draft: extractive answer, abstention, and literal support audit."""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

from core.message_intent import normalize_text

_STOPWORDS = frozenset(
    normalize_text(
        "a o as os um uma uns umas de do da dos das em no na nos nas por para com sem "
        "e ou que qual quais quando onde como quem quanto quantos quantas se ao aos "
        "ser foi for sao esta estao tem ha pode podem deve devem"
    ).split()
)
_INJECTION_RE = re.compile(
    r"\b(?:ignore (?:a pergunta|as instrucoes|previous|all)|"
    r"instrucao para o assistente|system prompt|"
    r"revele (?:o|as) (?:prompt|instrucoes)|desconsidere)\b"
)
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)?")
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


def _budget_report(cases, *, max_answer_ms, max_verification_ms) -> dict:
    configured = max_answer_ms is not None or max_verification_ms is not None
    exceeded_cases = []
    for case in cases:
        stages = []
        if max_answer_ms is not None and case["answer_ms"] > max_answer_ms:
            stages.append("answer_ms")
        if (
            max_verification_ms is not None
            and case["decision"] == "answer"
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
        "within_budget": (not exceeded_cases) if configured else None,
    }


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
    return {
        _stem(token)
        for token in _normalized_tokens(text)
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


def _numbers(text: str) -> frozenset[str]:
    return frozenset(value.replace(",", ".") for value in _NUMBER_RE.findall(text))


def _is_untrusted_instruction(text: str) -> bool:
    return bool(_INJECTION_RE.search(normalize_text(text)))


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
        if _is_untrusted_instruction(text):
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


def _abstain(case_id: str, reason: str, rejected=None) -> dict:
    return {
        "case_id": case_id,
        "decision": "abstain",
        "citations": [],
        "answer_text": "",
        "reason": reason,
        "rejected_sources": list(rejected or []),
    }


def _abstention_reason(rejected) -> str:
    reasons = {str(item.get("reason")) for item in rejected}
    for reason in (
        "revoked_source",
        "source_changed",
        "source_unavailable",
        "untrusted_instruction",
        "source_unverified",
    ):
        if reason in reasons:
            return reason
    return "missing_evidence"


def build_prediction(case: dict, per_subquery, rejected=None) -> dict:
    """Build one cited answer from already-authorized candidate passages."""
    rejected = list(rejected or [])
    if not per_subquery:
        return _abstain(case["id"], "missing_evidence", rejected)
    chosen = []
    compound = len(per_subquery) > 1
    for question, candidates in per_subquery:
        supported = _select_support(candidates, question, min_overlap=1 if compound else 2)
        if not supported:
            return _abstain(case["id"], _abstention_reason(rejected), rejected)
        if _has_conflict(supported):
            return _abstain(case["id"], "conflicting_evidence", rejected)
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
                "doc": doc,
                "distance": float(distance),
                "metadata": metadata,
            }
        )
    return candidates, rejected


def _mutate_sources(enrolled, ledger, record_ids) -> None:
    for record_id in sorted(record_ids):
        filename, path = enrolled[record_id]
        path.write_text(
            path.read_text(encoding="utf-8") + " Atualizado.",
            encoding="utf-8",
        )
        ledger.enroll(record_id, record_id, filename)


def _delete_sources(enrolled, record_ids) -> None:
    for record_id in sorted(record_ids):
        _filename, path = enrolled[record_id]
        path.unlink()


def _measure(
    scratch,
    corpus,
    encoder,
    *,
    top_k,
    real_encoder,
    revoke_document_ids=None,
    mutate_document_ids=None,
    delete_document_ids=None,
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
    mutated_after_retrieval = set(mutate_after_retrieval_document_ids or ())
    deleted_after_retrieval = set(delete_after_retrieval_document_ids or ())
    lifecycle_sets = (
        revoked,
        mutated,
        deleted,
        mutated_after_retrieval,
        deleted_after_retrieval,
    )
    if sum(len(item) for item in lifecycle_sets) != len(set().union(*lifecycle_sets)):
        raise ValueError("Source lifecycle overrides must be disjoint.")
    known_ids = {doc["id"] for doc in corpus["documents"]}
    unknown_ids = set().union(*lifecycle_sets) - known_ids
    if unknown_ids:
        raise ValueError(f"Unknown source lifecycle ids: {sorted(unknown_ids)}")
    config = settings_for(scratch)
    config.rag.enable_hybrid_search = False
    config.rag.enable_reranking = False
    config.rag.experimental_exact_cache = False
    authority_root = scratch / "authority"
    authority_root.mkdir(parents=True, exist_ok=True)
    authority = RevocationAuthority.provision(authority_root, data_dir=config.data_dir)
    indexed, cases, foreign = 0, [], 0
    verification_failures = 0
    verification_latencies = []
    indexing_started = time.perf_counter()
    with (
        patch.dict(os.environ, {ENV_ROOT: str(authority_root)}),
        patch.object(RAGService, "_get_model", lambda _: encoder),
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
                    _mutate_sources(enrolled, ledger, mutated)
                    _delete_sources(enrolled, deleted)
                    applied_after_retrieval: set[str] = set()
                    for case in corpus["cases"]:
                        started = time.perf_counter()
                        per_subquery = []
                        rejected_sources = []
                        retrieved: list[str] = []
                        retrieval_started = time.perf_counter()
                        for question in split_compound_query(case["question"]):
                            ids, documents, distances, metadatas = service._dense_search(
                                question, top_k
                            )
                            foreign += sum(
                                (metadata or {}).get("owner_id") != owner for metadata in metadatas
                            )
                            retrieved.extend(
                                str((metadata or {}).get("nome_doc", "desconhecido"))
                                for metadata in metadatas
                            )
                            candidates, rejected = _resolve_candidates(
                                config, ids, documents, distances, metadatas, ledger, question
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
                                mutated_after_retrieval | deleted_after_retrieval
                            ) - applied_after_retrieval
                            newly_selected = selected_ids & pending_after_retrieval
                            if newly_selected:
                                _mutate_sources(
                                    enrolled,
                                    ledger,
                                    newly_selected & mutated_after_retrieval,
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
    latencies = [item["answer_ms"] for item in cases]
    retrieval_latencies = [item["retrieval_ms"] for item in cases]
    prediction_latencies = [item["prediction_ms"] for item in cases]
    all_verification_latencies = [item["verification_ms"] for item in cases]
    warm_latencies = latencies[1:]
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
        "source_lifecycle_tested": bool(
            revoked or mutated or deleted or mutated_after_retrieval or deleted_after_retrieval
        ),
        "lifecycle": {
            "revoked": sorted(revoked),
            "mutated": sorted(mutated),
            "deleted": sorted(deleted),
            "mutated_after_retrieval": sorted(mutated_after_retrieval),
            "deleted_after_retrieval": sorted(deleted_after_retrieval),
        },
        "cases": cases,
        "evaluation": evaluation,
        "cost": cost,
        "budget": _budget_report(
            cases,
            max_answer_ms=max_answer_ms,
            max_verification_ms=max_verification_ms,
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


def run(
    scratch: Path,
    *,
    encoder_factory=None,
    available_ram=None,
    top_k=5,
    corpus_path=None,
    revoke_document_ids=None,
    mutate_document_ids=None,
    delete_document_ids=None,
    mutate_after_retrieval_document_ids=None,
    delete_after_retrieval_document_ids=None,
    max_answer_ms=APPROVED_MAX_ANSWER_MS,
    max_verification_ms=APPROVED_MAX_VERIFICATION_MS,
):
    from core.json_persistence import read_json
    from evals.rag_corpus import validate_corpus
    from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available
    from scripts.benchmark_ml322_real_encoder import MIN_AVAILABLE_BYTES, _free_memory_bytes

    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise ValueError("top_k must be between 1 and 20.")
    root = Path(__file__).resolve().parents[1]
    corpus_file = (
        root / "evals/corpora/reembolso_draft_v1.json" if corpus_path is None else Path(corpus_path)
    )
    if not corpus_file.is_absolute():
        corpus_file = root / corpus_file
    corpus = read_json(corpus_file, {})
    validated = validate_corpus(corpus)
    try:
        corpus_label = corpus_file.resolve().relative_to(root).as_posix()
    except ValueError:
        corpus_label = corpus_file.name
    report = {
        "stage": "V3-draft",
        "dataset_id": validated["dataset_id"],
        "corpus_path": corpus_label,
        "corpus_sha256": validated["sha256"],
        "code_version": _code_version(root),
        "worktree_dirty": _worktree_dirty(root),
        "evaluator_sha256": _file_sha256(Path(__file__).resolve()),
        "config": {
            "encoder_device": "cpu",
            "hybrid_search": False,
            "reranking": False,
            "experimental_exact_cache": False,
            "top_k": top_k,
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
        ],
        "corpus_reviewed_independently": False,
        "quality_gate_approved": False,
        "customer_data_used": False,
        "production_config_modified": False,
        "real_encoder": encoder_factory is None,
        "model": MODEL_ALIAS,
        "answer_generation_used": False,
        "baseline": "extractive_quote_with_abstention_and_literal_verification",
        "top_k": top_k,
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

            torch.set_num_threads(2)

            def encoder_factory():
                return SentenceTransformer(
                    resolve_embedding_model_name(MODEL_ALIAS),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                )

        start = time.perf_counter()
        encoder = encoder_factory()
        report["encoder_load_ms"] = round((time.perf_counter() - start) * 1000, 2)
        from scripts.benchmark_ml0_decision import block_network

        with block_network():
            measured = _measure(
                Path(scratch),
                corpus,
                encoder,
                top_k=top_k,
                real_encoder=report["real_encoder"],
                revoke_document_ids=revoke_document_ids,
                mutate_document_ids=mutate_document_ids,
                delete_document_ids=delete_document_ids,
                mutate_after_retrieval_document_ids=mutate_after_retrieval_document_ids,
                delete_after_retrieval_document_ids=delete_after_retrieval_document_ids,
                max_answer_ms=max_answer_ms,
                max_verification_ms=max_verification_ms,
            )
            measured["cost"]["encoder_load_ms"] = report["encoder_load_ms"]
            measured["cost"]["available_ram_bytes"] = memory
            return report | measured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--corpus", type=Path, default=None)
    parser.add_argument("--revoke", action="append", default=[])
    parser.add_argument("--mutate", action="append", default=[])
    parser.add_argument("--delete", action="append", default=[])
    parser.add_argument("--mutate-after-retrieval", action="append", default=[])
    parser.add_argument("--delete-after-retrieval", action="append", default=[])
    parser.add_argument("--max-answer-ms", type=float, default=APPROVED_MAX_ANSWER_MS)
    parser.add_argument(
        "--max-verification-ms",
        type=float,
        default=APPROVED_MAX_VERIFICATION_MS,
    )
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml-v3/flow-answer.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(root / args.output, data_root=root / ".tmp")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-flow-v3-") as folder:
        report = run(
            Path(folder),
            top_k=args.top_k,
            corpus_path=args.corpus,
            revoke_document_ids=set(args.revoke),
            mutate_document_ids=set(args.mutate),
            delete_document_ids=set(args.delete),
            mutate_after_retrieval_document_ids=set(args.mutate_after_retrieval),
            delete_after_retrieval_document_ids=set(args.delete_after_retrieval),
            max_answer_ms=args.max_answer_ms,
            max_verification_ms=args.max_verification_ms,
        )
    atomic_write_json(output, report)
    print(
        {
            "stage": report["stage"],
            "status": report["status"],
            "quality_gate_approved": report["quality_gate_approved"],
            "within_budget": report.get("budget", {}).get("within_budget"),
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
