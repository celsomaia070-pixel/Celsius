"""E7.6: real Celsius RAG pipeline with SYNTHETIC deterministic embeddings.

Uses the production RAGService + SQLite vectors + BM25 + fusion, but replaces
the embedding and reranker networks with deterministic in-memory test doubles.
Therefore recall is a consistency assertion, NOT measured model quality.
No network, no user documents, no GGUF inference or production data access.
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import re
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402


def percentiles(values: list[float]) -> dict:
    if not values:
        raise ValueError("Missing durations")
    ordered = sorted(values)
    return {
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3),
        "max_ms": round(ordered[-1], 3),
        "samples": len(ordered),
    }


class SyntheticEncoder:
    """Stable, no-network testing double, never a claimed semantic model."""

    def encode(self, texts, **_kwargs):
        import numpy as np

        vectors = np.zeros((len(texts), 1024), dtype="float32")
        for index, text in enumerate(texts):
            matched = re.search(r"celsiotag(\d{4})", text.lower())
            if matched:
                vectors[index, int(matched.group(1)) % 1024] = 1.0
            else:
                vectors[index, 1023] = 1.0
        return vectors


class SyntheticReranker:
    def predict(self, pairs, **_kwargs):
        import numpy as np

        scores = []
        for question, document in pairs:
            tag = re.search(r"celsiotag\d{4}", question.lower())
            scores.append(5.0 if tag and tag.group() in document.lower() else -5.0)
        return np.asarray(scores, dtype="float32")


def run(root: Path, *, rows: int = 128, samples: int = 5) -> dict:
    if rows not in (32, 128, 512) or not 5 <= samples <= 20:
        raise ValueError("Rows must be 32, 128 or 512; samples 5..20.")
    import psutil

    from ai.rag import RAGService
    from core.settings import Settings

    proc = psutil.Process()
    settings = Settings(_env_file=None, base_dir=root, data_dir=root / "data")
    settings.rag.enable_reranking = False
    settings.decision.enabled = False
    memory_before = proc.memory_info().rss
    queries = [0, 3, 11, rows // 2, rows - 2, rows - 1]
    with patch("ai.rag.get_decision_client") as decision_factory:
        decision_factory.return_value.enabled = False
        service = RAGService(settings=settings)
        service._model = SyntheticEncoder()
        service._cross_encoder = SyntheticReranker()
        try:
            index_start = time.perf_counter()
            for i in range(rows):
                text = (
                    f"celsiotag{i:04d} registro sintético do protocolo {i:04d}. "
                    "Demonstração local de estoque, atendimento e privacidade."
                )
                if service.index_document(text, f"item{i:04d}") != 1:
                    raise AssertionError("Synthetic RAG indexing did not create one chunk")
            index_ms = round((time.perf_counter() - index_start) * 1000, 3)
            memory_indexed = proc.memory_info().rss
            modes = (
                ("dense_only", False, False),
                ("hybrid_bm25", True, False),
                ("hybrid_rerank_proxy", True, True),
            )
            results = {}
            for name, hybrid, rerank in modes:
                service._enable_hybrid = hybrid
                service._enable_reranking = rerank
                elapsed, hits = [], 0
                first_latency = None
                for i in queries:
                    query = f"Localizar protocolo celsiotag{i:04d}"
                    for _ in range(samples):
                        start = time.perf_counter()
                        outputs = service.search_context(query, top_k=3)
                        latency = (time.perf_counter() - start) * 1000
                        elapsed.append(latency)
                        if first_latency is None:
                            first_latency = round(latency, 3)
                        # Only a precise *source* match is a hit.
                        expected_source = f"[Fonte: item{i:04d}, trecho 0]"
                        hits += int(any(expected_source in result for result in outputs))
                total = len(queries) * samples
                results[name] = {
                    **percentiles(elapsed),
                    "first_query_ms": first_latency,
                    "source_recall_at_3": round(hits / total, 4),
                    "retrieved_sources_correct": hits,
                    "queries": total,
                    "is_synthetic_proxy_not_model_quality": True,
                    "rss_after_mode_bytes": proc.memory_info().rss,
                }
            if any(result["source_recall_at_3"] < 1 for result in results.values()):
                raise AssertionError("Deterministic synthetic retrieval regression")
            return {
                "scope": "real_rag_pipeline_synthetic_embeddings_and_reranker",
                "rows": rows,
                "samples_per_query": samples,
                "index_ms": index_ms,
                "indexed_chunks": service.collection.count(),
                "vector_sqlite_bytes": service.collection.path.stat().st_size,
                "rss_before_bytes": memory_before,
                "rss_after_index_bytes": memory_indexed,
                "rss_after_run_bytes": proc.memory_info().rss,
                "results": results,
                "external_network": False,
                "documents_from_user": False,
                "real_embedding_quality": "not_measured",
                "real_reranker_quality": "not_measured",
                "limitations": [
                    "Synthetic deterministic embedding and reranking only; no network models.",
                    "Recall checks known marker-to-source mappings, not production accuracy.",
                    "RSS snapshots are process-wide, not sampled memory peak or GPU VRAM.",
                    "p95 uses nearest rank on a warm local SQLite/vector/RAG workload.",
                ],
            }
        finally:
            service.close()
            # sqlite3 connections created during RAG queries may hold file
            # handles until cyclic garbage collection runs on Windows.
            gc.collect()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, choices=(32, 128, 512), default=128)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E76-rag-synthetic.json",
    )
    args = parser.parse_args()
    if not 5 <= args.samples <= 20:
        parser.error("Only 5..20 samples per query")
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix != ".json":
        parser.error("Report must be .json inside repository .tmp")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-e76-rag-", dir=ROOT / ".tmp") as scratch:
        result = run(Path(scratch), rows=args.rows, samples=args.samples)
        gc.collect()
    atomic_write_json(output, result)
    print(
        json.dumps(
            {
                "rows": result["rows"],
                "index_ms": result["index_ms"],
                "modes": {
                    mode: {
                        "p95_ms": item["p95_ms"],
                        "proxy_recall_at_3": item["source_recall_at_3"],
                    }
                    for mode, item in result["results"].items()
                },
                "output": str(output),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
