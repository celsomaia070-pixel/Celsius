"""ML.3.4: offline-only reranker preflight and optional synthetic page proxy.

Default invocation is inert. --run reads a prior invented-only ML.3.3 report,
checks local cross-encoder files and reports attainable headroom. --measure
may use a fully cached cross-encoder; it NEVER reindexes data, downloads
models or reads documents outside the synthetic corpus. It uses source IDs
and a reconstructed *fact-bearing synthetic paragraph*, NOT the originally
retrieved passages; therefore proxy scores never authorize production rollout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import statistics
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# These models may be evaluated through SentenceTransformers CrossEncoder.
# Qwen3-Reranker is intentionally excluded (different scoring contract).
SUPPORTED_MODELS = (
    "cross-encoder/ms-marco-MiniLM-L-6-v2",
    "cross-encoder/ms-marco-MiniLM-L-12-v2",
    "BAAI/bge-reranker-base",
)
BASELINE = ROOT / ".tmp/ml33/ml33-batched-20261013.json"
WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")
TOKENIZER_FILES = ("tokenizer.json", "vocab.txt", "spiece.model", "tokenizer.model")


def preflight(model_id: str) -> dict:
    """Check local cache without resolving/downloading a remote snapshot."""
    if model_id not in SUPPORTED_MODELS:
        raise ValueError("Model architecture is not supported by this offline evaluator")
    from huggingface_hub import try_to_load_from_cache

    def cached(filename: str) -> Path | None:
        result = try_to_load_from_cache(model_id, filename)
        if isinstance(result, str):
            path = Path(result)
            if path.is_file() and path.stat().st_size > 0:
                return path
        return None

    config = cached("config.json")
    tokenizer = next((filename for filename in TOKENIZER_FILES if cached(filename)), None)
    weights = next((filename for filename in WEIGHT_FILES if cached(filename)), None)
    # If sharded weights exist, verify *every* shard in weight_map is cached.
    shards = None
    if not weights:
        index = cached("model.safetensors.index.json")
        if index:
            try:
                definition = json.loads(index.read_text(encoding="utf-8"))
                names = definition.get("weight_map", {}).values()
                shards = sorted(set(names))
                if not shards or not all(
                    isinstance(name, str) and "/" not in name and "\\" not in name and cached(name)
                    for name in shards
                ):
                    shards = None
            except (ValueError, OSError, AttributeError, TypeError):
                shards = None
    return {
        "model_id": model_id,
        "config": bool(config),
        "tokenizer": bool(tokenizer),
        "weights": bool(weights or shards),
        "ready": bool(config and tokenizer and (weights or shards)),
        "reason": (
            "ready_for_load_attempt"
            if config and tokenizer and (weights or shards)
            else "local_files_incomplete_no_download"
        ),
    }


def load_baseline(path: Path) -> tuple[dict, dict]:
    """Reject stale/wrong-corpus reports before performing any model inference."""
    from scripts.benchmark_ml33_document_retrieval import CASES, build_corpus

    report = json.loads(path.read_text(encoding="utf-8"))
    corpus = build_corpus()
    checksum = hashlib.sha256(
        "\n".join(f"{k}\0{v}" for k, v in sorted(corpus.items())).encode()
    ).hexdigest()
    if (
        report.get("status") != "measured"
        or report.get("source") != "constructed_literal_fictional_documents"
        or report.get("corpus_sha256") != checksum
        or report.get("case_ids") != [case.case_id for case in CASES]
        or report.get("pages") != len(corpus)
    ):
        raise ValueError("ML.3.3 baseline not trusted: corpus or case labels changed")
    results = report.get("results")
    if not isinstance(results, dict) or set(results) != {"dense", "hybrid"}:
        raise ValueError("ML.3.3 baseline missing expected strategies")
    case_ids = {case.case_id for case in CASES}
    for method in results.values():
        if set(method.get("case_results", {})) != case_ids:
            raise ValueError("ML.3.3 baseline missing case IDs")
        for item in method["case_results"].values():
            source_ids = item.get("returned_source_ids")
            if (
                not isinstance(source_ids, list)
                or len(source_ids) > 3
                or any(not isinstance(src, str) or src not in corpus for src in source_ids)
            ):
                raise ValueError("ML.3.3 candidate IDs not in synthetic corpus")
    return report, corpus


def headroom(baseline: dict) -> dict:
    """Oracle reordering can only change ranks in the same bounded candidate set."""
    from scripts.benchmark_ml33_document_retrieval import CASES

    positives = [case for case in CASES if case.expected_source]
    negatives = [case for case in CASES if case.expected_source is None]
    out = {}
    for strategy, section in baseline["results"].items():
        predictions = section["case_results"]
        eligible = sum(
            case.expected_source in predictions[case.case_id]["returned_source_ids"][:3]
            for case in positives
        )
        hit1 = sum(
            predictions[case.case_id]["returned_source_ids"][:1] == [case.expected_source]
            for case in positives
        )
        negatives_offered = sum(
            bool(predictions[case.case_id]["returned_source_ids"]) for case in negatives
        )
        out[strategy] = {
            "labeled_questions": len(positives),
            "hit_at_1_existing_count": hit1,
            "oracle_hit_at_1_limit_count": eligible,
            "oracle_hit_at_1_limit": round(eligible / len(positives), 4),
            "max_additional_first_place_count": eligible - hit1,
            "max_additional_first_place_percentage_points": round(
                (eligible - hit1) / len(positives) * 100, 2
            ),
            "cannot_recover_within_top3_count": len(positives) - eligible,
            "unsupported_questions": len(negatives),
            "unsupported_with_candidates": negatives_offered,
            "abstention_evaluation": "not_performed_by_reranking",
        }
    return out


def proxy_text(source: str, corpus: dict[str, str]) -> str:
    """Invented fact-bearing paragraph, not necessarily the retrieved chunk."""
    if source not in corpus:
        raise ValueError("Unknown source ID")
    return corpus[source].split("\n\n")[-1]


def score_proxy_candidates(
    question: str, candidates: list[str], corpus: dict[str, str], scorer
) -> list[str]:
    """Apply a real score per candidate; preserve ties and candidate membership."""
    if not candidates:
        return []
    pairs = [(question, proxy_text(source, corpus)) for source in candidates]
    raw = scorer.predict(pairs, show_progress_bar=False)
    scores = [float(item) for item in raw]
    if len(scores) != len(candidates) or not all(math.isfinite(score) for score in scores):
        raise ValueError("Invalid cross-encoder score shape/non-finite values")
    return [candidates[i] for i in sorted(range(len(candidates)), key=lambda i: (-scores[i], i))]


def run(baseline_path: Path, *, model_id: str, measure: bool = False) -> dict:
    """Opt-in shadow evaluation; never operates on real indexed documents."""
    from scripts.benchmark_ml0_decision import block_network, sample_memory
    from scripts.benchmark_ml33_document_retrieval import CASES, evaluate_cases

    original, corpus = load_baseline(baseline_path)
    state = preflight(model_id)
    report = {
        "schema_version": 1,
        "scope": "offline_synthetic_page_proxy_or_preflight_only",
        "source": "verified_ml33_synthetic_ids_no_private_documents",
        "baseline_sha256": hashlib.sha256(baseline_path.read_bytes()).hexdigest(),
        "corpus_sha256": original["corpus_sha256"],
        "model_preflight": state,
        "baseline_quality": {key: value["overall"] for key, value in original["results"].items()},
        "oracle_reordering_headroom": headroom(original),
        "request_real_measurement": bool(measure),
        "ml2_auto_activation": False,
        "product_selection_unchanged": True,
        "real_model_measured": False,
        "production_rollout_authorized": False,
        "texts_or_queries_exported": False,
        "full_passage_reranking": False,
    }
    if not measure:
        report["status"] = "preflight_only"
        return report
    if not state["ready"]:
        report["status"] = "blocked_model_not_cached"
        return report

    with (
        patch.dict(
            os.environ,
            {
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "HF_DATASETS_OFFLINE": "1",
                "HF_HUB_DISABLE_TELEMETRY": "1",
            },
        ),
        block_network(),
        sample_memory() as memory,
    ):
        from sentence_transformers import CrossEncoder

        started = time.perf_counter()
        try:
            scorer = CrossEncoder(model_id, local_files_only=True)
        except (OSError, RuntimeError, ValueError, ImportError) as exc:
            report["status"] = "blocked_local_model_load_failed"
            report["failure_type"] = type(exc).__name__
            return report
        report["model_load_ms"] = round((time.perf_counter() - started) * 1000, 3)
        result = {}
        for strategy, section in original["results"].items():
            durations = []
            predictions = {}
            for case in CASES:
                incoming = section["case_results"][case.case_id]["returned_source_ids"]
                started = time.perf_counter()
                predictions[case.case_id] = score_proxy_candidates(
                    case.question, incoming, corpus, scorer
                )
                durations.append((time.perf_counter() - started) * 1000)
            result[strategy] = {
                "quality": evaluate_cases(CASES, predictions),
                "latency": {
                    "queries": len(durations),
                    "p50_ms": round(statistics.median(durations), 3),
                    "p95_ms": round(sorted(durations)[math.ceil(len(durations) * 0.95) - 1], 3),
                },
                "candidate_pool_unchanged": all(
                    sorted(predictions[c.case_id])
                    == sorted(section["case_results"][c.case_id]["returned_source_ids"])
                    for c in CASES
                ),
            }
        report["proxy_results"] = result
        report["memory"] = memory
        report["real_model_measured"] = True
        report["status"] = "measured_synthetic_page_proxy_only"
        return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Explicitly run offline preflight")
    parser.add_argument(
        "--measure-cached", action="store_true", help="Real CrossEncoder on synthetic page proxy"
    )
    parser.add_argument("--model", choices=SUPPORTED_MODELS, default=SUPPORTED_MODELS[0])
    parser.add_argument("--baseline", default=".tmp/ml33/ml33-batched-20261013.json")
    parser.add_argument("--output", default=".tmp/ml34/offline-reranker-preflight.json")
    args = parser.parse_args(argv)
    if not args.run:
        if args.measure_cached:
            parser.error("--measure-cached requires --run")
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    source = validate_managed_path(ROOT / args.baseline, data_root=ROOT / ".tmp/ml33")
    dest = validate_managed_path(ROOT / args.output, data_root=ROOT / ".tmp/ml34")
    if dest.suffix != ".json" or dest.exists():
        parser.error("Output must be a new .json report inside .tmp/ml34")
    if not source.is_file():
        parser.error("The verified ML.3.3 synthetic baseline is missing")
    report = run(source, model_id=args.model, measure=args.measure_cached)
    dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(dest, report)
    print(
        {
            "status": report["status"],
            "real_model_measured": report["real_model_measured"],
            "model_cached": report["model_preflight"]["ready"],
            "output": str(dest.relative_to(ROOT)),
        },
        flush=True,
    )
    # Missing cache is a documented blocked outcome, not fake reranker success.
    return 0 if report["status"] in ("preflight_only", "measured_synthetic_page_proxy_only") else 2


if __name__ == "__main__":
    raise SystemExit(main())
