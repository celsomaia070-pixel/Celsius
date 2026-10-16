"""E7.7: measured offline REAL embedding retrieval, with synthetic ground truth.

Opt-in only. Never downloads, opens personal documents, uses customer data or
calls real services. Queries and documents are invented; report stores only
aggregated metrics and case IDs, never texts or generated responses.
"""

from __future__ import annotations

import argparse
import gc
import json
import math
import os
import re
import socket
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402

# Invented facts; no personal, AEE, client, or school records.
# Explicit source labels, no fragile substring-based success detection.
CORPUS = (
    ("inventory", "O armazém utiliza etiquetas para contar produtos e registrar novas entradas."),
    (
        "scheduling",
        "Os horários de atendimento são reservados em uma agenda digital com lembretes.",
    ),
    ("billing", "O faturamento emite documentos fiscais eletrônicos para vendas concluídas."),
    (
        "privacy",
        "Informações confidenciais ficam armazenadas somente no computador, sem envio à nuvem.",
    ),
    ("solar", "Painéis fotovoltaicos convertem luz do sol em energia para o imóvel."),
    (
        "accessibility",
        "A interface oferece leitura em voz alta e atalhos para quem não usa o mouse.",
    ),
    ("backup", "Uma cópia de segurança permite restaurar dados após defeito do computador."),
    ("logistics", "O transporte acompanha a entrega e a localização dos veículos de carga."),
    ("payments", "O pagamento instantâneo é confirmado pelo QR Code da transferência bancária."),
    ("education", "Um plano de ensino reúne objetivos, atividades e recursos da sala de aula."),
    ("support", "O atendimento técnico investiga falhas do aplicativo e orienta o reparo."),
    ("training", "O treinamento apresenta exercícios para aprender recursos de informática."),
)
QUESTIONS = (
    ("inventory", "Como saber quantas mercadorias chegaram ao depósito?"),
    ("scheduling", "Onde posso marcar um horário para ser atendido?"),
    ("billing", "Como gerar a nota de uma venda?"),
    ("privacy", "Quero evitar transferir dados sensíveis para servidores externos."),
    ("solar", "Qual equipamento aproveita a radiação solar para produzir eletricidade?"),
    ("accessibility", "Como utilizar a tela sem precisar controlar o cursor?"),
    ("backup", "Qual recurso recupera arquivos depois de um problema no disco?"),
    ("logistics", "Onde verifico o andamento do envio de mercadorias?"),
    ("payments", "Como confirmar um recebimento por código de pagamento?"),
    ("education", "Como organizar os conteúdos que serão ensinados durante as aulas?"),
    ("support", "O programa parou de funcionar; quem pode diagnosticar a falha?"),
    ("training", "Há tarefas para praticar o uso do computador?"),
)


def metrics(durations: list[float]) -> dict:
    if not durations:
        return {"p50_ms": None, "p95_ms": None, "samples": 0}
    durations = sorted(durations)
    return {
        "p50_ms": round(statistics.median(durations), 3),
        "p95_ms": round(durations[math.ceil(0.95 * len(durations)) - 1], 3),
        "samples": len(durations),
    }


def extract_source_ids(contexts: list[str]) -> list[str]:
    """Accept exact RAG source markers only; never infer from matched content."""
    sources = []
    for entry in contexts:
        match = re.match(r"^\[Fonte: e77_([a-z]+), trecho \d+\]", entry)
        if match:
            sources.append(match.group(1))
    return sources


def retrieval_score(expected: str, returned: list[str]) -> dict:
    return {
        "hit_at_1": int(bool(returned) and returned[0] == expected),
        "hit_at_3": int(expected in returned[:3]),
        "reciprocal_rank": (
            round(1 / (returned.index(expected) + 1), 4) if expected in returned[:3] else 0.0
        ),
    }


def local_cache_available(model_name: str) -> bool:
    """Preflight cache only; no repository access or download."""
    from huggingface_hub import try_to_load_from_cache

    cached = try_to_load_from_cache(model_name, "config.json")
    return isinstance(cached, str) and Path(cached).is_file()


def run(base: Path, *, samples: int = 2) -> dict:
    if samples not in (1, 2, 3):
        raise ValueError("Only 1..3 query repetitions are supported")

    # Set offline controls before importing transformers and SentenceTransformer.
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

    import psutil

    from ai.rag import RAGService
    from core.embeddings import resolve_embedding_model_name
    from core.settings import Settings, get_settings

    cfg = get_settings()
    embed_id = resolve_embedding_model_name(cfg.embedding_model)
    reranker_id = cfg.rag.reranker_model
    cached_embed = local_cache_available(embed_id)
    cached_reranker = local_cache_available(reranker_id)
    report = {
        "scope": "real_local_embedding_rag_offline_synthetic_ground_truth",
        "embedding_id": embed_id,
        "reranker_id": reranker_id,
        "embedding_cache_available": cached_embed,
        "reranker_cache_available": cached_reranker,
        "network_access": "blocked_socket_and_offline_env",
        "source": "invented_synthetic_only",
        "documents_from_user": False,
        "samples_per_question": samples,
        "number_of_documents": len(CORPUS),
        "number_of_ground_truth_queries": len(QUESTIONS),
        "queries_or_documents_recorded": False,
        "gpu_vram_peak_bytes": None,
        "gpu_vram_status": "not_measured_no_reliable_amd_vulkan_process_sampler",
    }
    if not cached_embed:
        return {**report, "status": "skipped", "reason": "embedding_not_cached_offline"}

    process = psutil.Process()
    rss = [process.memory_info().rss]
    stop = threading.Event()

    def monitor():
        while not stop.wait(0.05):
            rss.append(process.memory_info().rss)

    sampler = threading.Thread(target=monitor, daemon=True)
    sampler.start()
    service = None
    try:
        # Network call fails rather than silently downloading from cache misses.
        with patch.object(
            socket.socket, "connect", side_effect=RuntimeError("network_disabled_e77")
        ):
            settings = Settings(_env_file=None, base_dir=base, data_dir=base / "data")
            settings.model.embedding_model = cfg.embedding_model
            settings.rag.enable_hybrid_search = True
            settings.rag.enable_reranking = False  # opt-in only after cache preflight
            settings.decision.enabled = False
            with patch("ai.rag.get_decision_client") as decision_factory:
                decision_factory.return_value.enabled = False
                service = RAGService(settings=settings)
                started = time.perf_counter()
                try:
                    model = service._get_model()
                except (OSError, RuntimeError, ValueError) as exc:
                    # File may have config.json but lack full model weights.
                    return {
                        **report,
                        "status": "skipped",
                        "reason": "embedding_incomplete_or_unavailable_offline",
                        "failure_type": type(exc).__name__,
                    }
                report["embedding_load_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["embedding_device"] = str(getattr(model, "device", "unknown"))
                report["rss_after_embedding_load_bytes"] = process.memory_info().rss

                started = time.perf_counter()
                chunks = 0
                for topic, statement in CORPUS:
                    chunks += service.index_document(statement, f"e77_{topic}")
                if chunks != len(CORPUS):
                    raise AssertionError("Unexpected number of corpus chunks")
                report["index_ms"] = round((time.perf_counter() - started) * 1000, 3)
                report["indexed_chunks"] = chunks
                report["vector_sqlite_bytes"] = service.collection.path.stat().st_size

                scenarios = (
                    ("dense_only", False, False),
                    ("hybrid", True, False),
                    *((("hybrid_real_reranker", True, True),) if cached_reranker else ()),
                )
                results = {}
                for label, hybrid, rerank in scenarios:
                    service._enable_hybrid = hybrid
                    service._enable_reranking = rerank
                    # Never substitute a fallback for the real reranker.
                    if rerank and service._get_cross_encoder() is None:
                        report["reranker_status"] = "cache_incomplete_skipped"
                        continue
                    durations = []
                    first_query = None
                    scores = []
                    for expected, question in QUESTIONS:
                        for _ in range(samples):
                            started = time.perf_counter()
                            contexts = service.search_context(question, top_k=3)
                            elapsed = (time.perf_counter() - started) * 1000
                            if first_query is None:
                                first_query = round(elapsed, 3)
                            durations.append(elapsed)
                            sources = extract_source_ids(contexts)
                            scores.append(retrieval_score(expected, sources))
                    results[label] = {
                        **metrics(durations),
                        "first_query_ms": first_query,
                        "hit_at_1": round(sum(s["hit_at_1"] for s in scores) / len(scores), 4),
                        "hit_at_3": round(sum(s["hit_at_3"] for s in scores) / len(scores), 4),
                        "mrr_at_3": round(
                            sum(s["reciprocal_rank"] for s in scores) / len(scores), 4
                        ),
                        "total_queries": len(scores),
                        "rss_after_bytes": process.memory_info().rss,
                    }
                report["retrieval"] = results
                report["reranker_status"] = report.get("reranker_status") or (
                    "cached_and_measured" if "hybrid_real_reranker" in results else "not_cached"
                )
                report["status"] = "measured"
                report["limitations"] = [
                    "Twelve synthetic invented single-chunk documents; no user corpus.",
                    "The model's real embedding is measured; reranker only if cached.",
                    "Recall and MRR are on this small manually curated ground truth only.",
                    "CPU timings depend on system load, model cache and prompt settings.",
                    "RSS is whole-process memory; peak VRAM is unavailable.",
                    "No production service, network or customer data was touched.",
                ]
                return report
    finally:
        if service:
            service.close()
        gc.collect()
        stop.set()
        sampler.join(timeout=1)
        report["rss_peak_sampled_bytes"] = max(rss)
        report["rss_end_bytes"] = process.memory_info().rss


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real-embedding", action="store_true")
    parser.add_argument("--samples", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E77-offline-semantic-rag.json",
    )
    args = parser.parse_args()
    if not args.real_embedding:
        print("No ML models loaded. Use --real-embedding to run a bounded offline test.")
        return 0
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix.lower() != ".json":
        parser.error("Report must be JSON inside repository .tmp.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="celsius-e77-", dir=ROOT / ".tmp") as scratch:
        report = run(Path(scratch), samples=args.samples)
        gc.collect()
    atomic_write_json(output, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "embedding_cache_available": report["embedding_cache_available"],
                "reranker_cache_available": report["reranker_cache_available"],
                "retrieval": {
                    k: {m: v[m] for m in ("p95_ms", "hit_at_1", "hit_at_3", "mrr_at_3")}
                    for k, v in report.get("retrieval", {}).items()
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
