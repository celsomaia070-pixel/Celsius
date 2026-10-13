"""ML.0: decisão offline com casos sintéticos, sem LLM nem efeitos de ferramentas.

Execute em processo separado. O relatório contém IDs e medidas, nunca mensagens,
documentos ou configurações pessoais. Modelo ausente não é resultado semântico.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import os
import socket
import statistics
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def latency(values: list[float]) -> dict:
    ordered = sorted(values)
    return {
        "samples": len(values),
        "p50_ms": round(statistics.median(ordered), 3) if ordered else None,
        "p95_ms": round(ordered[math.ceil(len(ordered) * 0.95) - 1], 3) if ordered else None,
    }


def source_hashes() -> dict[str, str]:
    from core.file_security import validate_managed_path

    files = (
        "core/message_intent.py",
        "core/turn_routing.py",
        "core/agent_modes.py",
        "core/embeddings.py",
        "core/static_embedding_cache.py",
        "ai/react.py",
        "ai/tool_retrieval.py",
        "evals/cases.py",
        "scripts/benchmark_ml0_decision.py",
    )
    return {
        name: hashlib.sha256(
            validate_managed_path(ROOT / name, data_root=ROOT).read_bytes()
        ).hexdigest()
        for name in files
    }


@contextmanager
def sample_memory():
    import psutil

    process = psutil.Process()
    cpu_before = process.cpu_times()
    started = time.perf_counter()
    memory = {"rss_start_bytes": process.memory_info().rss}
    memory["rss_peak_sampled_bytes"] = memory["rss_start_bytes"]
    stop = threading.Event()

    def sample():
        while not stop.wait(0.1):
            memory["rss_peak_sampled_bytes"] = max(
                memory["rss_peak_sampled_bytes"], process.memory_info().rss
            )

    monitor = threading.Thread(target=sample, daemon=True)
    monitor.start()
    try:
        yield memory
    finally:
        stop.set()
        monitor.join(timeout=1)
        memory["rss_end_bytes"] = process.memory_info().rss
        memory["rss_peak_sampled_bytes"] = max(
            memory["rss_peak_sampled_bytes"], memory["rss_end_bytes"]
        )
        cpu_after = process.cpu_times()
        memory["process_cpu_user_seconds"] = round(cpu_after.user - cpu_before.user, 3)
        memory["process_cpu_system_seconds"] = round(cpu_after.system - cpu_before.system, 3)
        memory["observed_wall_seconds"] = round(time.perf_counter() - started, 3)


@contextmanager
def isolated_settings(scratch: Path, *, catalog_cache: Path | None = None):
    from core import settings as config

    # Remover só CELSIUS preserva o cache local do encoder, sem herdar contas ou rollout.
    env = {key: value for key, value in os.environ.items() if not key.startswith("CELSIUS_")}
    env.update(
        HF_HUB_OFFLINE="1",
        TRANSFORMERS_OFFLINE="1",
        HF_DATASETS_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        CELSIUS_BASE_DIR=str(scratch),
    )
    with patch.dict(os.environ, env, clear=True):
        cfg = config.Settings(
            _env_file=None,
            base_dir=scratch,
            data_dir=catalog_cache or scratch / "data",
            resources_dir=scratch / "models",
            logs_dir=scratch / "logs",
            inventory_file=scratch / "inventory.json",
            memorias_file=scratch / "memory.json",
            chats_file=scratch / "chats.json",
            audio_temp_file=scratch / "voice.mp3",
            audio_mic_file=scratch / "mic.wav",
        )
        cfg.decision.enabled = False
        cfg.telemetry.enabled = False
        cfg.agent.explicit_module_access = True
        # O singleton evita que um import indireto leia o .env da instalação normal.
        with patch.object(config, "_settings", cfg):
            yield cfg


@contextmanager
def block_network():
    def denied(*args, **kwargs):
        raise RuntimeError("network_disabled_ml0")

    with (
        patch.object(socket.socket, "connect", denied),
        patch.object(socket.socket, "connect_ex", denied),
    ):
        yield


def measure_fast_routes(repetitions: int = 100) -> dict:
    from core.turn_routing import plan_turn, resolve_turn_mode

    prompts = (
        "quem é voce?",
        "olá me diga as suas capacidades",
        "TAREFA: quem é você?!",
        "TAREFA: Olá, quais são suas capacidades?",
    )
    times = []
    correct = 0
    for _ in range(repetitions):
        for prompt in prompts:
            started = time.perf_counter()
            plan = plan_turn(prompt)
            mode = resolve_turn_mode(plan, work_mode=True)
            times.append((time.perf_counter() - started) * 1000)
            correct += int(plan.path == "quick" and mode == "assistente")
    return {
        **latency(times),
        "unique_prompts": len(prompts),
        "correct_routes": correct,
        "scope": "planning_only_not_response_or_channel_latency",
    }


def measure_selection(select, mode, *, repetitions: int = 1) -> dict:
    from core.message_intent import classify_intent
    from core.operation_control import check_control
    from core.turn_metrics import TurnMetrics, bind_metrics
    from evals.cases import CASES
    from evals.harness import CaseResult, compute_metrics

    rows, results, durations = [], [], []
    for repeat in range(repetitions):
        for case in CASES:
            check_control()
            metrics = TurnMetrics()
            with bind_metrics(metrics):
                started = time.perf_counter()
                intent = classify_intent(case.prompt)
                intent_ms = (time.perf_counter() - started) * 1000
                started = time.perf_counter()
                offered = list(dict.fromkeys(select(case.prompt)))
                selection_ms = (time.perf_counter() - started) * 1000
                started = time.perf_counter()
                actual_mode = mode(case.prompt, case.prompt)
                mode_ms = (time.perf_counter() - started) * 1000
                check_control()
            duration = intent_ms + selection_ms + mode_ms
            durations.append(duration)
            result = CaseResult(
                case.id,
                case.category,
                "",
                sorted(case.required_tools),
                offered,
                sorted(set(offered) & case.required_tools),
                case.expect_mode,
                actual_mode,
                case.expect_no_tool,
            )
            if repeat == 0:
                results.append(result)
            rows.append(
                {
                    "id": case.id,
                    "repeat": repeat,
                    "intent": intent.kind,
                    "tools": offered,
                    "hits": result.hits,
                    "mode": actual_mode,
                    "mode_ok": result.mode_ok,
                    "intent_ms": round(intent_ms, 3),
                    "selection_ms": round(selection_ms, 3),
                    "mode_ms": round(mode_ms, 3),
                    "phases_ms": metrics.public_dict()["phases_ms"],
                }
            )
        print(f"Seleção {getattr(select, '__name__', 'test')}: rodada {repeat + 1}", flush=True)
    return {
        "metrics": compute_metrics(results),
        "paraphrases_hit": sum(bool(c.hits) for c in results if c.category == "E"),
        "paraphrases_total": sum(c.category == "E" for c in results),
        "all_turns": latency(durations),
        "first_turn_ms": round(durations[0], 3),
        # O primeiro catálogo é distinto do encoder carregado e do cache aquecido.
        "after_first_turn": latency(durations[1:]),
        "cases": rows,
    }


def run(scratch: Path, *, repetitions: int = 2, catalog_cache: Path | None = None) -> dict:
    if not 1 <= repetitions <= 3:
        raise ValueError("Use de 1 a 3 repetições")
    from core.operation_control import OperationTimeoutError, bind_control

    with (
        isolated_settings(scratch, catalog_cache=catalog_cache),
        block_network(),
        bind_control(None, time.monotonic() + 900),
        sample_memory() as memory,
    ):
        from core.embeddings import create_sentence_transformer
        from core.settings import get_settings
        from evals import harness

        report = {
            "schema_version": 1,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "scope": "offline_decision_only_synthetic_no_tool_execution",
            "production_settings_used": False,
            "network": "blocked_connect_and_connect_ex_offline_env",
            "llm_task_success": "not_measured",
            "catalog_cache_reused_between_processes": catalog_cache is not None,
            "source_sha256": source_hashes(),
            "memory": memory,
            "fast_routes": measure_fast_routes(),
            "lexical": measure_selection(harness.select_lexical_only, harness._mode_lexical_only),
        }
        started = time.perf_counter()
        try:
            encoder = create_sentence_transformer(get_settings().embedding_model)
        except OperationTimeoutError:
            raise
        except Exception as exc:
            # A mensagem de exceção pode conter caminhos privados; registrar somente o tipo.
            report.update(encoder_available=False, encoder_error_type=type(exc).__name__)
        else:
            report.update(encoder_available=True, encoder_device=str(encoder.device))
        report["encoder_load_ms"] = round((time.perf_counter() - started) * 1000, 3)
        report["embedding_model"] = get_settings().embedding_model
        if report["encoder_available"]:
            from core.static_embedding_cache import _model_identity

            report["static_cache_identity_available"] = (
                _model_identity(encoder, get_settings().embedding_model) is not None
            )
            print("Encoder local carregado; medindo seleção", flush=True)
            encodings = []
            original_encode = encoder.encode

            def measured_encode(texts, **kwargs):
                started = time.perf_counter()
                try:
                    return original_encode(texts, **kwargs)
                finally:
                    encodings.append(
                        {
                            "role": "query"
                            if "prompt" in kwargs or "prompt_name" in kwargs
                            else "static",
                            "count": len(texts),
                            "elapsed_ms": round((time.perf_counter() - started) * 1000, 3),
                        }
                    )

            with patch.object(encoder, "encode", measured_encode):
                report["current"] = measure_selection(
                    harness.select_current, harness._mode_for, repetitions=repetitions
                )
            report["encoder_calls"] = encodings
            for role in ("query", "static"):
                report[f"{role}_encoding"] = latency(
                    [call["elapsed_ms"] for call in encodings if call["role"] == role]
                )
            report["runtime_threads"] = {
                "torch_intraop": __import__("torch").get_num_threads(),
                "logical_cpus": os.cpu_count(),
            }
            report["status"] = "measured"
        else:
            report["status"] = "unavailable_real_encoder"
        return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Autoriza ensaio local com encoder real")
    parser.add_argument("--output", default=".tmp/ml0-decision/report.json")
    parser.add_argument("--repetitions", type=int, choices=(1, 2, 3), default=2)
    parser.add_argument(
        "--catalog-cache", help="Cache sintético reutilizável sob .tmp/ml0-decision"
    )
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    # Artefatos de medição ficam numa área própria; não sobrescrever relatórios anteriores.
    area = validate_managed_path(ROOT / ".tmp/ml0-decision", data_root=ROOT)
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.exists():
        raise FileExistsError("Escolha outro relatório de saída")
    catalog_cache = (
        validate_managed_path(ROOT / args.catalog_cache, data_root=area)
        if args.catalog_cache
        else None
    )
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=area) as directory:
        report = run(Path(directory), repetitions=args.repetitions, catalog_cache=catalog_cache)
        atomic_write_json(output, report)
    print({key: report[key] for key in ("status", "encoder_available", "encoder_load_ms")})
    return 0 if report["encoder_available"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
