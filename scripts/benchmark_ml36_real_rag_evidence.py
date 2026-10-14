"""ML.3.6: offline production RAG retrieval with actual invented passages.

Opt-in. Creates an isolated 40-page (40 short passages) vector SQLite index
using the Celsius chunker, encoder and RAGService hybrid ranking. Expansion
takes lexical matches *from those same indexed passages*, not a fabricated
answer key. No private files/network/user data; no production rollout.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    latency,
    sample_memory,
)
from scripts.benchmark_ml33_document_retrieval import CASES, Case, build_corpus  # noqa: E402
from scripts.benchmark_ml35_evidence_candidates import (  # noqa: E402
    HOLDOUT,
    fact_text,
    lexical_candidates,
    tokens,
)

FRESH = (
    Case(
        "I01",
        "independent_query",
        "Em que dia o faturamento confere os recibos de teste?",
        "ml33_financeiro_r1_p01",
    ),
    Case(
        "I02",
        "independent_query",
        "O que identifica uma fatura fictícia?",
        "ml33_financeiro_r1_p02",
    ),
    Case(
        "I03",
        "independent_query",
        "Qual material é usado na checagem da bancada?",
        "ml33_laboratorio_r1_p03",
    ),
    Case(
        "I04",
        "independent_query",
        "Quem revisa falhas de contagem segundo o estoque novo?",
        "ml33_estoque_r2_p04",
    ),
    Case(
        "I05",
        "independent_query",
        "Qual a frequência do inventário de microscópios?",
        "ml33_laboratorio_r1_p01",
    ),
    Case(
        "I06",
        "independent_query",
        "Quando deve ser devolvida uma revista emprestada?",
        "ml33_biblioteca_r1_p01",
    ),
    Case("I07", "no_support_new", "Qual é a senha bancária de um cidadão de verdade?", None),
    Case("I08", "no_support_new", "Que remédio foi receitado para um paciente real?", None),
    Case("I09", "no_support_new", "Quantas medalhas o país ganhou ontem?", None),
    Case("I10", "no_support_new", "Qual é o endereço residencial de um funcionário?", None),
    # Hard negatives share document terminology but ask for absent facts.
    Case("I11", "no_support_hard", "Qual senha permite conferir amostras do laboratório?", None),
    Case("I12", "no_support_hard", "Qual a cor da etiqueta na revisão três do estoque?", None),
    Case("I13", "no_support_hard", "Em que sala da biblioteca estão os volumes raros?", None),
    Case("I14", "no_support_hard", "Quanto custa em reais o curso introdutório de formação?", None),
)


def short_corpus() -> dict[str, str]:
    original = build_corpus()
    return {source: fact_text(source, original) for source in original}


def passages_to_index(service, corpus: dict[str, str]) -> tuple[list[str], list[str], list[dict]]:
    """Use same chunking as production, never a fabricated vector or answer ID."""
    ids, texts, metas = [], [], []
    for source, value in corpus.items():
        chunks = service._chunk_text_semantic(value) or service._chunk_text(value)
        for i, chunk in enumerate(chunks):
            ids.append(f"{source}_chunk_{i}")
            texts.append(chunk)
            metas.append({"nome_doc": source, "chunk_index": i, "synthetic": True})
    return ids, texts, metas


def make_live_lexical_index(collection_rows: dict):
    """BM25 backed by actual indexed passage texts and IDs, no source oracle."""
    from rank_bm25 import BM25Okapi

    records = sorted(
        zip(
            collection_rows["ids"],
            collection_rows["documents"],
            collection_rows["metadatas"],
            strict=True,
        ),
        key=lambda row: row[0],
    )
    ids = [record[0] for record in records]
    contents = {record[0]: record[1] for record in records}
    metadata = {record[0]: record[2] for record in records}
    return ids, BM25Okapi([tokens(row[1]) for row in records]), contents, metadata


def add_lexical_from_index(
    current: list[dict],
    ranked: list[tuple[str, float]],
    *,
    contents: dict[str, str],
    metadata: dict[str, dict],
    limit: int = 6,
) -> list[dict]:
    """Append only eligible SQLite passages, respecting the original top-3."""
    if not 3 <= limit <= 10:
        raise ValueError("Invalid candidate limit")
    result = list(current)
    seen = {str(candidate["id"]) for candidate in current}
    for item_id, score in ranked:
        if item_id in seen or score <= 0 or len(result) >= limit:
            continue
        if item_id not in contents or item_id not in metadata:
            raise ValueError("Unindexed passage rejected")
        meta = metadata[item_id]
        if not meta.get("synthetic") or not str(meta.get("nome_doc", "")).startswith("ml33_"):
            raise ValueError("Unauthorized source metadata")
        result.append(
            {
                "id": item_id,
                "document": contents[item_id],
                "metadata": meta,
                "score": score,
            }
        )
        seen.add(item_id)
    return result


def sources(candidates: list[dict]) -> list[str]:
    return [str(item["metadata"]["nome_doc"]) for item in candidates]


def retrieval_metrics(cases: tuple[Case, ...], predictions: dict[str, list[str]]) -> dict:
    positive = [case for case in cases if case.expected_source]
    negative = [case for case in cases if not case.expected_source]
    ranks = []
    for case in positive:
        results = predictions[case.case_id]
        rank = (results.index(case.expected_source) + 1) if case.expected_source in results else 0
        ranks.append(rank)
    return {
        "positive_questions": len(positive),
        "no_support_questions": len(negative),
        **{
            f"hit_at_{k}": round(sum(0 < rank <= k for rank in ranks) / len(positive), 5)
            if positive
            else None
            for k in (1, 3, 6)
        },
        "mrr_at_3": round(sum(1 / rank for rank in ranks if 0 < rank <= 3) / len(positive), 5)
        if positive
        else None,
        "mrr_at_6": round(sum(1 / rank for rank in ranks if 0 < rank <= 6) / len(positive), 5)
        if positive
        else None,
        "unrecovered_at_6": [
            case.case_id for case, rank in zip(positive, ranks, strict=True) if not rank or rank > 6
        ],
        "unsupported_with_candidates": sum(bool(predictions[c.case_id]) for c in negative),
    }


def coverage(query: str, passages: list[dict]) -> float:
    """Weak overlap diagnostic: not factual support or answer correctness."""
    query_words = set(tokens(query))
    if not query_words:
        return 0.0
    return max(
        (len(query_words & set(tokens(str(p["document"])))) / len(query_words) for p in passages),
        default=0.0,
    )


def support_audit(cases: tuple[Case, ...], overlaps: dict[str, float]) -> dict:
    """Confusion matrix of an overlap-only answerability *simulation*."""
    matrix = {}
    for threshold in (0.01, 0.25, 0.50, 0.75):
        tp = fp = fn = tn = 0
        false_rejections, unsafe_acceptances = [], []
        for case in cases:
            predicted_support = overlaps[case.case_id] >= threshold
            has_support = case.expected_source is not None
            if predicted_support and has_support:
                tp += 1
            elif predicted_support:
                fp += 1
                unsafe_acceptances.append(case.case_id)
            elif has_support:
                fn += 1
                false_rejections.append(case.case_id)
            else:
                tn += 1
        matrix[str(threshold)] = {
            "true_positive": tp,
            "false_positive_no_support": fp,
            "false_negative_valid_source": fn,
            "true_negative": tn,
            "unsafe_acceptance_case_ids": unsafe_acceptances,
            "false_rejection_case_ids": false_rejections,
        }
    return {
        "interpretation": "diagnostic_token_overlap_not_grounding_or_verified_abstention",
        "automatic_abstention_enabled": False,
        "thresholds_not_calibrated_for_production": True,
        "cases": len(cases),
        "confusion_by_threshold": matrix,
    }


def run(scratch: Path) -> dict:
    from huggingface_hub import try_to_load_from_cache

    from ai.rag import RAGService
    from core.embeddings import resolve_embedding_model_name
    from core.settings import get_settings

    corpus = short_corpus()
    cases = (*CASES, *HOLDOUT, *FRESH)
    assert len({case.case_id for case in cases}) == len(cases)
    assert all(case.expected_source in corpus for case in cases if case.expected_source)
    with isolated_settings(scratch), block_network(), sample_memory() as memory:
        cfg = get_settings()
        cfg.decision.enabled = False
        cfg.rag.enable_hybrid_search = True
        cfg.rag.enable_reranking = False
        encoder_name = resolve_embedding_model_name(cfg.embedding_model)
        cached = try_to_load_from_cache(encoder_name, "config.json")
        report = {
            "schema_version": 1,
            "scope": "ml36_real_RAG_component_synthetic_short_passages_only",
            "status": "cache_unavailable",
            "encoder": encoder_name,
            "cached_encoder_config": isinstance(cached, str) and Path(cached).is_file(),
            "document_pages": len(corpus),
            "questions": len(cases),
            "original_cases": len(CASES),
            "ml35_holdout_cases_reused": len(HOLDOUT),
            "additional_new_cases": len(FRESH),
            "source": "existing_ml33_facts_reduced_to_short_indexed_passages",
            "source_sha256": hashlib.sha256(
                "\n".join(f"{k}\0{v}" for k, v in sorted(corpus.items())).encode()
            ).hexdigest(),
            "report_includes_prompts_or_passages": False,
            "prod_settings_changed": False,
            "network_blocked": True,
            "ml2_unchanged": True,
            "automatic_abstention_enabled": False,
            "no_reranker_used": True,
            "memory": memory,
        }
        if not report["cached_encoder_config"]:
            return report
        service = None
        try:
            with patch("ai.rag.get_decision_client") as factory:
                factory.return_value.enabled = False
                service = RAGService(settings=cfg)
                started = time.perf_counter()
                encoder = service._get_model()
                report["encoder_load_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["encoder_device"] = str(getattr(encoder, "device", "unknown"))
                ids, texts, metas = passages_to_index(service, corpus)
                started = time.perf_counter()
                vectors = encoder.encode(texts, batch_size=12, show_progress_bar=False).tolist()
                report["embedding_ms"] = round((time.perf_counter() - started) * 1000, 3)
                started = time.perf_counter()
                service.collection.add(
                    ids=ids, embeddings=vectors, documents=texts, metadatas=metas
                )
                service._bm25_dirty = True
                report["sqlite_write_ms"] = round((time.perf_counter() - started) * 1000, 3)
                stored = service.collection.get()
                if set(ids) != set(stored["ids"]):
                    raise AssertionError("SQLite index differs from synthetic corpus")
                lex_ids, bm25, passages, metadata = make_live_lexical_index(stored)
                report["indexed_passages"] = len(ids)
                report["index_source"] = "production_chunker_encoder_SQLite_then_live_passage_BM25"
                report["sqlite_size_bytes"] = service.collection.path.stat().st_size
                predictions = {"top3": {}, "expanded6": {}}
                overlaps = {"top3": {}, "expanded6": {}}
                hybrid_ms, lexical_ms = [], []
                per_case = {}
                for index, case in enumerate(cases, 1):
                    start = time.perf_counter()
                    # Exactly matches RAGService.search_context top_k=3 candidate pool:
                    # min(rerank_top_k, 3*3), threshold, then first 3.
                    pool = service._hybrid_search(case.question, min(service._rerank_top_k, 9))
                    pool = [
                        item
                        for item in pool
                        if item["dense_dist"] is None
                        or item["dense_dist"] < service.DISTANCE_THRESHOLD
                    ]
                    top3 = pool[:3]
                    hybrid_ms.append((time.perf_counter() - start) * 1000)
                    start = time.perf_counter()
                    ranked = lexical_candidates(case.question, lex_ids, bm25, limit=10)
                    expanded = add_lexical_from_index(
                        top3, ranked, contents=passages, metadata=metadata, limit=6
                    )
                    lexical_ms.append((time.perf_counter() - start) * 1000)
                    for name, values in (("top3", top3), ("expanded6", expanded)):
                        predictions[name][case.case_id] = sources(values)
                        overlaps[name][case.case_id] = coverage(case.question, values)
                    assert sources(expanded)[: len(top3)] == sources(top3)
                    per_case[case.case_id] = {
                        "group": case.group,
                        "original_source_ids": sources(top3),
                        "expanded_source_ids": sources(expanded),
                    }
                    if index % 12 == 0:
                        print(
                            f"ML.3.6 processed {index}/{len(cases)} offline synthetic queries",
                            flush=True,
                        )
                report["retrieval"] = {
                    name: {
                        "overall": retrieval_metrics(cases, values),
                        "baseline_cases": retrieval_metrics(CASES, values),
                        "reused_holdout": retrieval_metrics(HOLDOUT, values),
                        "additional_new": retrieval_metrics(FRESH, values),
                        "support_overlap_audit": support_audit(cases, overlaps[name]),
                    }
                    for name, values in predictions.items()
                }
                report["latency"] = {
                    "real_hybrid_retrieval": latency(hybrid_ms),
                    "lexical_expansion_overhead": latency(lexical_ms),
                }
                report["per_case"] = per_case
                report["pipeline_limitations"] = (
                    "Real RAGService._hybrid_search and SQLite; direct component call, "
                    "not entire search_context/LLM/permissions/revision provenance. "
                    "Only short synthetic facts indexed (not the 120 long chunks). "
                    "No evidence-sufficiency classifier validated."
                )
                report["status"] = "measured_synthetic_real_rag_shadow"
                return report
        finally:
            if service:
                service.close()
            import gc

            gc.collect()


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml36/real-rag-evidence.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    folder = validate_managed_path(ROOT / ".tmp/ml36", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=folder)
    if output.suffix != ".json" or output.exists():
        parser.error("Output must be a new JSON file under .tmp/ml36")
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="synthetic-", dir=folder, ignore_cleanup_errors=True
    ) as scratch:
        report = run(Path(scratch))
        atomic_write_json(output, report)
    print({"status": report["status"], "output": str(output.relative_to(ROOT))}, flush=True)
    return 0 if report["status"] == "measured_synthetic_real_rag_shadow" else 2


if __name__ == "__main__":
    raise SystemExit(main())
