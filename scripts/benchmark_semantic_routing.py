"""Avaliação offline da camada de decisão com perguntas sintéticas e config isolada."""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from contextlib import ExitStack
from datetime import date
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="docs/semantic-routing-measurements.json")
    args = parser.parse_args()
    scratch_root = ROOT / "data/latency_benchmarks"
    scratch_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_root) as directory, ExitStack() as stack:
        scratch = Path(directory)
        env = {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"}
        for variable, filename in (
            ("DATA_DIR", ""),
            ("PREFERENCES_FILE", "preferences.json"),
            ("CUSTOMER_PROFILE_FILE", "profile.json"),
            ("INVENTORY_FILE", "inventory.json"),
            ("MEMORIAS_FILE", "memory.json"),
            ("CHATS_FILE", "chats.json"),
        ):
            env["CELSIUS_" + variable] = str(scratch / filename)
        stack.enter_context(patch.dict(os.environ, env))
        from core import message_intent
        from core.embeddings import try_get_sentence_transformer
        from core.file_security import validate_path
        from core.json_persistence import atomic_write_json
        from core.settings import get_settings
        from evals import harness

        settings = get_settings()
        settings.decision.enabled = False
        settings.telemetry.enabled = False
        output = validate_path(ROOT / args.output, allow_create=True)
        report = {
            "date": date.today().isoformat(),
            "scope": "offline decision layer; no tool effects",
        }

        started = time.perf_counter()
        encoder = try_get_sentence_transformer(settings.embedding_model)
        report["encoder_load_ms"] = (time.perf_counter() - started) * 1000
        encodings = []
        if encoder is not None:
            original_encode = encoder.encode

            def measured_encode(texts, **kwargs):
                started = time.perf_counter()
                try:
                    return original_encode(texts, **kwargs)
                finally:
                    encodings.append(
                        {
                            "texts": len(texts),
                            "query": "prompt_name" in kwargs or "prompt" in kwargs,
                            "batch_size": kwargs.get("batch_size", 32),
                            "elapsed_ms": (time.perf_counter() - started) * 1000,
                        }
                    )

            stack.enter_context(patch.object(encoder, "encode", measured_encode))

        def evaluate(label):
            started = time.perf_counter()
            result = harness.run(label)
            lexical = harness.run(
                label + "_lexical",
                select=harness.select_lexical_only,
                mode=harness._mode_lexical_only,
            )
            by_id = {case.id: set(case.offered_tools) for case in lexical.cases}
            report[label] = {
                "elapsed_ms": (time.perf_counter() - started) * 1000,
                "encoder_available": result.encoder_available,
                "embedding_model": result.embedding_model,
                "metrics": {
                    k: v
                    for k, v in result.metrics.items()
                    if k not in harness.LLM_BACKED_METRICS and k != "llm_backed_cases"
                },
                "semantic_gains": {
                    c.id: sorted((set(c.offered_tools) - by_id[c.id]) & set(c.expected_tools))
                    for c in result.cases
                    if (set(c.offered_tools) - by_id[c.id]) & set(c.expected_tools)
                },
                "cases": [
                    {
                        "id": c.id,
                        "intent": message_intent.classify_intent(c.prompt).kind,
                        "tools": c.offered_tools,
                        "hits": c.hits,
                        "mode": c.actual_mode,
                        "mode_ok": c.mode_ok,
                    }
                    for c in result.cases
                ],
            }
            atomic_write_json(output, report)
            print(label, report[label]["metrics"], flush=True)

        evaluate("current")
        from ai.tool_retrieval import _tool_embeddings
        from ai.tools import REGISTRO_FERRAMENTAS

        encoding_count = len(encodings)
        started = time.perf_counter()
        for tools in (
            REGISTRO_FERRAMENTAS[:2],
            REGISTRO_FERRAMENTAS[2:4],
            list(reversed(REGISTRO_FERRAMENTAS[:4])),
        ):
            assert set(_tool_embeddings(tools)) == {tool.nome for tool in tools}
        report["warm_subset_cache"] = {
            "elapsed_ms": (time.perf_counter() - started) * 1000,
            "new_encoder_calls": len(encodings) - encoding_count,
        }
        report["encoding_calls"] = encodings
        atomic_write_json(output, report)


if __name__ == "__main__":
    main()
