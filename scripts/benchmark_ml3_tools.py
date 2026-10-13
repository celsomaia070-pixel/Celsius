"""ML.3.1/ML.3.2: avaliação offline da recuperação de ferramentas.

Somente prompts públicos sintéticos do Golden Set. Nunca executa ferramentas,
lê bancos/conversas nem habilita ML.2. Sem --run não carrega o encoder.
Relatórios contêm IDs, contagens e hashes, nunca textos de consultas.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import statistics
import sys
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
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


def quality(cases, predictions: dict[str, list[str]], *, ks=(1, 3, 6)) -> dict:
    """Hit@k (qualquer ferramenta válida), Precision@k e MRR com rótulos explícitos."""
    grouped = defaultdict(list)
    negatives = 0
    negative_errors = 0
    for case in cases:
        offered = list(dict.fromkeys(predictions.get(case.id, ())))
        grouped[case.category].append((case, offered))
        if case.expect_no_tool:
            negatives += 1
            negative_errors += int(bool(offered))

    def aggregate(rows):
        positive = [(case, offered) for case, offered in rows if case.required_tools]
        measurements = {}
        for k in ks:
            hits = []
            precision = []
            reciprocal = []
            for case, offered in positive:
                top = offered[:k]
                positions = [idx + 1 for idx, name in enumerate(top) if name in case.required_tools]
                hits.append(int(bool(positions)))
                precision.append(len(positions) / k)
                reciprocal.append(1 / min(positions) if positions else 0.0)
            measurements[f"hit_at_{k}"] = round(sum(hits) / len(hits), 5) if hits else None
            measurements[f"precision_at_{k}"] = (
                round(sum(precision) / len(precision), 5) if precision else None
            )
            measurements[f"mrr_at_{k}"] = (
                round(sum(reciprocal) / len(reciprocal), 5) if reciprocal else None
            )
        false_candidates = sum(
            len([name for name in offered if name not in case.required_tools])
            for case, offered in positive
        )
        total_candidates = sum(len(offered) for _, offered in positive)
        measurements.update(
            cases=len(rows),
            operational_with_labels=len(positive),
            hit_any=(
                round(
                    sum(bool(set(offered) & case.required_tools) for case, offered in positive)
                    / len(positive),
                    5,
                )
                if positive
                else None
            ),
            candidate_precision=(
                round(1 - false_candidates / total_candidates, 5) if total_candidates else None
            ),
            mean_candidates=(round(total_candidates / len(positive), 3) if positive else None),
            operational_without_candidate=sum(not offered for _, offered in positive),
        )
        return measurements

    all_rows = [row for group in grouped.values() for row in group]
    return {
        "overall": aggregate(all_rows),
        "by_category": {key: aggregate(rows) for key, rows in sorted(grouped.items())},
        "general_no_tool_cases": negatives,
        "general_no_tool_false_positives": negative_errors,
    }


def shadow_select(
    prompt: str, scores: dict[str, float], *, top_k: int, min_score: float
) -> list[str]:
    """Run real tool-offering policy with temporary synthetic-only settings.

    No actions executed; restores all settings after the experiment.
    """
    from ai import react, tool_retrieval
    from core.settings import get_settings

    agent = get_settings().agent
    with (
        patch.object(agent, "tool_retrieval_top_k", top_k),
        patch.object(agent, "tool_retrieval_min_score", min_score),
        patch.object(tool_retrieval, "score_tools", return_value=scores),
    ):
        return [tool.nome for tool in react._filtrar_ferramentas(prompt)]


def audit_catalog(tools) -> dict:
    from ai.tool_retrieval import tool_semantic_text

    texts = [(tool.nome, tool_semantic_text(tool)) for tool in tools]
    lengths = [len(text) for _, text in texts]
    schema_count = sum(isinstance(getattr(t, "schema", None), dict) for t in tools)
    duplicates = len(texts) - len({text for _, text in texts})
    empty = [name for name, text in texts if not text.strip()]
    return {
        "registered_tools": len(tools),
        "schema_count": schema_count,
        "missing_descriptions": sum(not str(getattr(t, "descricao", "")).strip() for t in tools),
        "empty_semantic_text_ids": empty,
        "duplicate_semantic_text_count": duplicates,
        "mean_semantic_chars": round(statistics.mean(lengths), 2) if lengths else None,
        "max_semantic_chars": max(lengths, default=0),
        "catalog_content_sha256": hashlib.sha256(
            "\n".join(f"{name}\0{text}" for name, text in sorted(texts)).encode()
        ).hexdigest(),
        "catalog_version_field_present_count": sum(
            any(hasattr(t, field) for field in ("version", "versao", "schema_version"))
            for t in tools
        ),
    }


def evaluate(
    scratch: Path,
    *,
    cache: Path | None = None,
    use_encoder: bool = True,
    catalog_only: bool = False,
) -> dict:
    from ai import react, tool_retrieval
    from ai.tools import REGISTRO_FERRAMENTAS
    from core.module_tool_access import tool_available
    from core.operation_control import bind_control
    from core.settings import get_settings
    from evals.cases import CASES
    from evals.harness import select_lexical_only

    with (
        isolated_settings(scratch, catalog_cache=cache),
        block_network(),
        bind_control(None, time.monotonic() + 900),
        sample_memory() as memory,
    ):
        # Disabled ML.2 classifiers stay disabled in a fresh synthetic configuration.
        get_settings().decision.enabled = False
        eligible = [tool for tool in REGISTRO_FERRAMENTAS if tool_available(tool.nome)]
        labels = set().union(*(c.required_tools for c in CASES))
        names = {t.nome for t in REGISTRO_FERRAMENTAS}
        report = {
            "schema_version": 1,
            "measured_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "synthetic_offline_selection_only_no_execution_no_private_sources",
            "production_settings_changed": False,
            "ml2_auto_activation": False,
            "cases": len(CASES),
            "categories": dict(sorted(Counter(c.category for c in CASES).items())),
            "registered": audit_catalog(REGISTRO_FERRAMENTAS),
            "eligible_tool_count": len(eligible),
            "required_tool_ids_missing_from_registry": sorted(labels - names),
            "memory": memory,
            "source_sha256": {
                str(relative): hashlib.sha256((ROOT / relative).read_bytes()).hexdigest()
                for relative in (
                    "ai/react.py",
                    "ai/tool_retrieval.py",
                    "ai/tools.py",
                    "core/static_embedding_cache.py",
                    "evals/cases.py",
                    "scripts/benchmark_ml3_tools.py",
                )
            },
        }
        lexical_predictions = {}
        lexical_times = []
        for case in CASES:
            start = time.perf_counter()
            lexical_predictions[case.id] = select_lexical_only(case.prompt)
            lexical_times.append((time.perf_counter() - start) * 1000)
        report["lexical"] = {
            "quality": quality(CASES, lexical_predictions),
            "query_latency": latency(lexical_times),
        }
        if not use_encoder:
            report["status"] = "lexical_only"
            return report

        start = time.perf_counter()
        from core.embeddings import create_sentence_transformer
        from core.static_embedding_cache import _model_identity

        try:
            encoder = create_sentence_transformer(get_settings().embedding_model)
        except Exception as exc:
            report["status"] = "encoder_unavailable"
            report["encoder_error_type"] = type(exc).__name__
            return report
        report["encoder_load_ms"] = round((time.perf_counter() - start) * 1000, 3)
        report["encoder_device"] = str(encoder.device)
        report["encoder_name"] = get_settings().embedding_model
        report["verified_cache_identity"] = (
            _model_identity(encoder, get_settings().embedding_model) is not None
        )

        calls = []
        original_encode = encoder.encode

        def count_encode(texts, **kwargs):
            start = time.perf_counter()
            try:
                return original_encode(texts, **kwargs)
            finally:
                calls.append(
                    {
                        "role": "query"
                        if "prompt" in kwargs or "prompt_name" in kwargs
                        else "static",
                        "batch_size": len(texts),
                        "ms": round((time.perf_counter() - start) * 1000, 3),
                    }
                )

        tool_retrieval.reset_tool_embeddings()
        with (
            patch.object(tool_retrieval, "get_embedding_model", return_value=encoder),
            patch.object(encoder, "encode", side_effect=count_encode),
        ):
            start = time.perf_counter()
            encoded = tool_retrieval._tool_embeddings(eligible)
            report["catalog_first_ms"] = round((time.perf_counter() - start) * 1000, 3)
            start = time.perf_counter()
            encoded_warm = tool_retrieval._tool_embeddings(eligible)
            report["catalog_warm_ms"] = round((time.perf_counter() - start) * 1000, 3)
            report["catalog_vectors"] = len(encoded)
            assert encoded.keys() == encoded_warm.keys()
            import numpy as np

            fingerprint = hashlib.sha256()
            for name in sorted(encoded):
                fingerprint.update(name.encode("utf-8") + b"\x00")
                fingerprint.update(np.asarray(encoded[name], dtype="<f4").tobytes())
            report["catalog_vector_sha256"] = fingerprint.hexdigest()
            report["catalog_cache_directory_isolated"] = cache is not None
            if len(encoded) != len(eligible):
                report["status"] = "catalog_unavailable"
                return report

            dense, hybrid, reranked = {}, {}, {}
            parameter_grid = {
                f"k{k}_floor{floor:.2f}": (k, floor)
                for k in (2, 3, 4, 6)
                for floor in (0.38, 0.50, 0.60)
            }
            shadow_predictions = {label: {} for label in parameter_grid}
            query_times = []
            current_decision_times = []
            for index, case in enumerate(() if catalog_only else CASES, 1):
                start = time.perf_counter()
                scores = tool_retrieval.score_tools(case.prompt, eligible)
                query_times.append((time.perf_counter() - start) * 1000)
                dense[case.id] = [name for name, _ in tool_retrieval.top_tools(scores)]
                # Same production _filtrar_ferramentas policy, but reuse already
                # measured query vector; no second encoder invocation.
                start = time.perf_counter()
                with patch.object(tool_retrieval, "score_tools", return_value=scores):
                    hybrid[case.id] = [
                        tool.nome for tool in react._filtrar_ferramentas(case.prompt)
                    ]
                current_decision_times.append((time.perf_counter() - start) * 1000)
                for label, (k, floor) in parameter_grid.items():
                    shadow_predictions[label][case.id] = shadow_select(
                        case.prompt, scores, top_k=k, min_score=floor
                    )
                # Diagnostic-only ordering, never sent to model or runtime.
                priority = {name: rank for rank, name in enumerate(dense[case.id])}
                reranked[case.id] = sorted(
                    hybrid[case.id],
                    key=lambda name: (
                        priority.get(name, math.inf),
                        lexical_predictions[case.id].index(name)
                        if name in lexical_predictions[case.id]
                        else math.inf,
                        name,
                    ),
                )
                if index % 25 == 0:
                    print(f"ML.3: {index}/{len(CASES)} consultas sintéticas", flush=True)
            if not catalog_only:
                report["dense"] = {"quality": quality(CASES, dense)}
                report["current_hybrid"] = {"quality": quality(CASES, hybrid)}
                report["diagnostic_ranked_hybrid"] = {"quality": quality(CASES, reranked)}
                report["query_latency"] = latency(query_times)
                report["policy_selection_latency_reusing_scores"] = latency(current_decision_times)
                report["shadow_parameter_sweep"] = {
                    "scope": "synthetic_only_not_applied_to_celsius",
                    "base_top_k": get_settings().agent.tool_retrieval_top_k,
                    "base_min_score": get_settings().agent.tool_retrieval_min_score,
                    "variants": {
                        label: {
                            "top_k": parameter_grid[label][0],
                            "min_score": parameter_grid[label][1],
                            "quality": quality(CASES, predictions),
                        }
                        for label, predictions in shadow_predictions.items()
                    },
                }
        report["encoder_calls"] = {
            role: {
                "calls": sum(c["role"] == role for c in calls),
                "items": sum(c["batch_size"] for c in calls if c["role"] == role),
                "latency": latency([c["ms"] for c in calls if c["role"] == role]),
            }
            for role in ("static", "query")
        }
        report["status"] = "catalog_only" if catalog_only else "measured"
        return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Autoriza benchmark local, sem execução")
    parser.add_argument("--lexical-only", action="store_true")
    parser.add_argument("--catalog-only", action="store_true", help="Mede cache sem consultas")
    parser.add_argument("--output", default=".tmp/ml3-tools/baseline.json")
    parser.add_argument("--catalog-cache", help="Somente sob .tmp/ml3-tools")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0

    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml3-tools", data_root=ROOT)
    output = validate_managed_path(ROOT / args.output, data_root=area)
    cache = (
        validate_managed_path(ROOT / args.catalog_cache, data_root=area)
        if args.catalog_cache
        else None
    )
    if output.exists():
        raise FileExistsError("Relatório existente: escolha outro --output")
    area.mkdir(parents=True, exist_ok=True)
    if args.lexical_only and args.catalog_only:
        parser.error("--lexical-only e --catalog-only sao mutuamente exclusivos")
    with tempfile.TemporaryDirectory(dir=area) as scratch:
        report = evaluate(
            Path(scratch),
            cache=cache,
            use_encoder=not args.lexical_only,
            catalog_only=args.catalog_only,
        )
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "cases": report["cases"],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] in ("measured", "lexical_only", "catalog_only") else 2


if __name__ == "__main__":
    raise SystemExit(main())
