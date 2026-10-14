"""ML.3.5: synthetic evidence candidate-pool expansion and weak support audit.

Reuses the immutable real ML.3.3 top-3, checks its corpus fingerprint via
ML.3.4, and adds *only* positive-score lexical candidates built from the
same invented fact paragraphs and document titles. No embeddings, LLM,
network, user files, RAG mutation, permission changes, or automatic answer.
A lexical no-match is a diagnostic warning, NOT verified abstention.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import re
import statistics
import sys
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml33_document_retrieval import CASES, Case  # noqa: E402
from scripts.benchmark_ml34_reranker import load_baseline  # noqa: E402

STOPWORDS = frozenset(
    [
        "a",
        "as",
        "o",
        "os",
        "um",
        "uma",
        "e",
        "ou",
        "em",
        "na",
        "no",
        "nas",
        "nos",
        "de",
        "da",
        "do",
        "das",
        "dos",
        "para",
        "por",
        "que",
        "qual",
        "quais",
        "quantos",
        "quanto",
        "como",
        "quando",
        "onde",
        "ate",
        "até",
        "segundo",
        "sobre",
        "segundo",
        "se",
        "sao",
        "é",
        "são",
        "foi",
        "pelo",
        "pela",
        "pelos",
        "pelas",
        "ao",
        "aos",
        "quais",
        "quem",
        "com",
        "durante",
        "depois",
        "antes",
        "seu",
        "sua",
        "suas",
        "dois",
        "dois",
        "dia",
        "dias",
        "fazer",
        "feita",
        "feito",
        "pode",
        "usar",
        "ocorre",
        "meio",
        "ser",
        "tem",
        "haja",
    ]
)

# Independent examples are evaluated separately from the real-model baseline.
# No expected source ever enters retrieval or evidence scoring.
HOLDOUT = (
    Case("H01", "holdout", "Que equipe faz a remarcação na agenda revisada?", "ml33_agenda_r2_p04"),
    Case(
        "H02",
        "holdout",
        "Qual a tonalidade usada na etiqueta de devolução da primeira revisão?",
        "ml33_estoque_r1_p03",
    ),
    Case(
        "H03",
        "holdout",
        "De quanto em quanto tempo os microscópios são contados?",
        "ml33_laboratorio_r1_p01",
    ),
    Case(
        "H04", "holdout", "Como se pode pedir um volume raro no acervo?", "ml33_biblioteca_r1_p04"
    ),
    Case("H05", "holdout", "Que setor confirma as rotas azuis?", "ml33_transporte_r1_p01"),
    Case(
        "H06",
        "holdout",
        "Quem participa da revisão de conciliação demonstrativa?",
        "ml33_financeiro_r1_p04",
    ),
    Case("H07", "holdout", "Existe registro de CPF de um cliente verdadeiro?", None),
    Case("H08", "holdout", "Quem ganhou a eleição presidencial este ano?", None),
    Case("H09", "holdout", "Qual o placar em tempo real de um jogo?", None),
)


def tokens(text: str) -> list[str]:
    clean = "".join(
        char
        for char in unicodedata.normalize("NFKD", text.casefold())
        if not unicodedata.combining(char)
    )
    return [
        token
        for token in re.findall(r"[a-z0-9]+", clean)
        if len(token) >= 3 and token not in STOPWORDS and not token.isdigit()
    ]


def fact_text(source_id: str, corpus: dict[str, str]) -> str:
    """Extract only the synthetic header and fact-bearing paragraph."""
    if source_id not in corpus:
        raise ValueError("Unknown source identifier")
    # The earlier paragraphs contain the same generic disclaimer on every page.
    # Excluding them prevents boilerplate from masquerading as evidence.
    doc_id = source_id.removeprefix("ml33_").rsplit("_p", 1)[0]
    last_paragraph = corpus[source_id].split("\n\n")[-1]
    return doc_id.replace("_", " ") + " " + last_paragraph.split("Este manual inteiramente", 1)[0]


def make_lexical_index(corpus: dict[str, str]):
    from rank_bm25 import BM25Okapi

    names = sorted(corpus)
    entries = [tokens(fact_text(name, corpus)) for name in names]
    return names, BM25Okapi(entries)


def lexical_candidates(query: str, names, bm25, *, limit: int = 10) -> list[tuple[str, float]]:
    if not 1 <= limit <= 20:
        raise ValueError("Candidate limit out of bounds")
    query_tokens = tokens(query)
    if not query_tokens:
        return []
    scores = bm25.get_scores(query_tokens)
    ranked = sorted(range(len(names)), key=lambda i: (-float(scores[i]), names[i]))
    return [
        (names[i], float(scores[i]))
        for i in ranked
        if math.isfinite(float(scores[i])) and float(scores[i]) > 0
    ][:limit]


def extend_pool(
    baseline_ids: list[str], lexical: list[tuple[str, float]], *, limit: int
) -> list[str]:
    """Pure append: never delete or reorder the already measured top-3."""
    if not 3 <= limit <= 10:
        raise ValueError("Pool limit out of bounds")
    # Real context may contain several chunks from the same page.
    # Preserve all original positions exactly, including duplicates.
    result = list(baseline_ids)
    for source, score in lexical:
        if source not in result and score > 0 and len(result) < limit:
            result.append(source)
    return result


def measure(
    cases: tuple[Case, ...], candidate_ids: dict[str, list[str]], *, ks=(1, 3, 6, 10)
) -> dict:
    labeled = [case for case in cases if case.expected_source]
    negative = [case for case in cases if not case.expected_source]
    metrics = {"labeled": len(labeled), "unsupported": len(negative)}
    for k in ks:
        metrics[f"hit_at_{k}"] = (
            round(
                sum(case.expected_source in candidate_ids[case.case_id][:k] for case in labeled)
                / len(labeled),
                5,
            )
            if labeled
            else None
        )
    metrics["avg_candidates"] = (
        round(statistics.mean(len(candidate_ids[c.case_id]) for c in cases), 3) if cases else None
    )
    metrics["unsupported_with_candidates"] = sum(bool(candidate_ids[c.case_id]) for c in negative)
    metrics["missing_at_10"] = [
        case.case_id
        for case in labeled
        if case.expected_source not in candidate_ids[case.case_id][:10]
    ]
    return metrics


def run(baseline: Path) -> dict:
    original, corpus = load_baseline(baseline)
    names, bm25 = make_lexical_index(corpus)
    begin = time.perf_counter()
    lexical = {
        case.case_id: lexical_candidates(case.question, names, bm25, limit=10)
        for case in (*CASES, *HOLDOUT)
    }
    query_cost_ms = round((time.perf_counter() - begin) * 1000, 3)
    report = {
        "schema_version": 1,
        "status": "measured_lexical_shadow",
        "scope": "synthetic_only_not_production_or_safe_abstention",
        "corpus_sha256": original["corpus_sha256"],
        "baseline_sha256": hashlib.sha256(baseline.read_bytes()).hexdigest(),
        "pages": len(corpus),
        "baseline_questions": len(CASES),
        "independent_holdout_questions": len(HOLDOUT),
        "model_loaded": False,
        "network_used": False,
        "private_documents_read": False,
        "ml2_auto_activation": False,
        "production_unchanged": True,
        "automated_answer_abstention": False,
        "index_strategy": "bm25_synthetic_fact_and_document_id_no_embedding",
        "lexical_total_query_ms": query_cost_ms,
        "strategies": {},
    }
    for mode in ("dense", "hybrid"):
        base_rows = original["results"][mode]["case_results"]
        original_ids = {
            case.case_id: base_rows[case.case_id]["returned_source_ids"] for case in CASES
        }
        for pool_size in (3, 6, 10):
            combined = {
                case.case_id: extend_pool(
                    original_ids[case.case_id], lexical[case.case_id], limit=pool_size
                )
                for case in CASES
            }
            # A lexical candidate pool is not a new top-3 ranking.
            assert all(
                combined[c.case_id][: len(original_ids[c.case_id])] == original_ids[c.case_id]
                for c in CASES
            )
            report["strategies"][f"{mode}_pool{pool_size}"] = measure(CASES, combined)
        report["strategies"][f"{mode}_original"] = measure(CASES, original_ids)

    lexical_only = {
        case.case_id: [name for name, score in lexical[case.case_id]] for case in (*CASES, *HOLDOUT)
    }
    report["lexical_baseline"] = measure(CASES, lexical_only)
    report["lexical_holdout"] = measure(HOLDOUT, lexical_only)
    report["lexical_support_audit"] = {
        "interpretation": "zero_lexical_overlap_is_warning_only_not_answer_verification",
        "baseline_positive_false_warnings": [
            c.case_id for c in CASES if c.expected_source and not lexical[c.case_id]
        ],
        "baseline_unsupported_without_lexical_match": [
            c.case_id for c in CASES if not c.expected_source and not lexical[c.case_id]
        ],
        "holdout_positive_false_warnings": [
            c.case_id for c in HOLDOUT if c.expected_source and not lexical[c.case_id]
        ],
        "holdout_unsupported_without_lexical_match": [
            c.case_id for c in HOLDOUT if not c.expected_source and not lexical[c.case_id]
        ],
        "unsupported_still_have_original_dense_candidates": 3,
        "do_not_use_as_automated_gate": True,
    }
    report["p04"] = {
        "expected_in_original_top3": (
            next(c for c in CASES if c.case_id == "P04").expected_source
            in original["results"]["hybrid"]["case_results"]["P04"]["returned_source_ids"]
        ),
        "lexical_candidate_source_ids": [source for source, _ in lexical["P04"][:6]],
        "hybrid_pool6_source_ids": extend_pool(
            original["results"]["hybrid"]["case_results"]["P04"]["returned_source_ids"],
            lexical["P04"],
            limit=6,
        ),
    }
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--run", action="store_true", help="Explicit synthetic-only offline evaluation"
    )
    parser.add_argument("--baseline", default=".tmp/ml33/ml33-batched-20261013.json")
    parser.add_argument("--output", default=".tmp/ml35/evidence-candidate-audit.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0

    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    source = validate_managed_path(ROOT / args.baseline, data_root=ROOT / ".tmp/ml33")
    output = validate_managed_path(ROOT / args.output, data_root=ROOT / ".tmp/ml35")
    if not source.is_file() or output.suffix != ".json" or output.exists():
        parser.error("Required existing synthetic source and new JSON destination under .tmp/ml35")
    report = run(source)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, report)
    print(
        {"status": report["status"], "p04": report["p04"], "output": str(output.relative_to(ROOT))}
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
