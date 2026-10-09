"""Avalia respostas detalhadas com GGUF local: --model --samples 2.

Execute em processo separado, com os modelos dos demais serviços descarregados.
Mantém a configuração do modelo e usa dados temporários, sem canais ou ferramentas.
Exporta somente fatos verificados mecanicamente, tempos e contagens (não é um SLA).
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.file_security import validate_path
from core.json_persistence import atomic_write_json
from evals.detailed_answers import CASES, SIMPLE_CASES, sample_result


def run_benchmark(
    original,
    *,
    samples=2,
    seed=42,
    context=None,
    batch=None,
    on_sample=None,
    corpus="detailed",
    thinking_baseline=False,
):
    if not 1 <= samples <= 10:
        raise ValueError("samples deve estar entre 1 e 10")
    if context not in {None, 8192, 16384, 24576} or batch not in {None, 256, 512, 1024}:
        raise ValueError("perfil experimental fora dos limites")
    if corpus not in {"detailed", "simple"} or (thinking_baseline and corpus != "simple"):
        raise ValueError("corpus/controle incompatíveis")
    from core.turn_routing import plan_turn

    cases = CASES if corpus == "detailed" else SIMPLE_CASES
    if any(
        not plan_turn(case.question, allow_unscoped_reads=False).general_answer for case in cases
    ):
        raise ValueError("O corpus exige recursos além de uma resposta geral.")
    import psutil

    import core.settings as configuration
    from core.chat_service import ChatCoordinator
    from core.llama_cpp import get_llama_manager
    from core.operation_control import cancellable_lock
    from core.web_api.events import EventHub

    root = validate_path(original.base_dir / "data" / "latency_benchmarks", allow_create=True)
    root.mkdir(parents=True, exist_ok=True)
    report = {
        "scope": "synthetic_private_copy_real_model",
        "seed": seed,
        "external_channels": False,
        "responses_recorded": False,
        "not_a_quality_score_or_sla": True,
        "corpus": corpus,
        "thinking_baseline": thinking_baseline,
        "parameters": {
            key: getattr(original.model, key)
            for key in ("num_ctx", "num_predict", "n_batch", "n_threads", "n_gpu_layers")
        },
        "turns": [],
        "experimental_override": {"context": context, "batch": batch},
        "source_hashes": {
            name: hashlib.sha256(
                (Path(__file__).resolve().parents[1] / name).read_bytes()
            ).hexdigest()
            for name in (
                "ai/general_response.py",
                "core/response_budget.py",
                "core/operation_control.py",
                "core/message_intent.py",
                "core/model_router.py",
                "core/llama_cpp.py",
                "core/chat_service.py",
                "core/turn_metrics.py",
                "evals/detailed_answers.py",
                "scripts/benchmark_detailed_answers.py",
            )
        },
    }

    process = psutil.Process()

    def memory():
        return {
            "process_rss_bytes": process.memory_info().rss,
            "system_available_bytes": psutil.virtual_memory().available,
        }

    report["memory_before_load"] = memory()
    previous = configuration._settings
    with tempfile.TemporaryDirectory(dir=root) as directory:
        local = Path(directory)
        settings = original.model_copy(
            deep=True,
            update={
                "base_dir": local,
                "data_dir": local / "data",
                "logs_dir": local / "logs",
                "memorias_file": local / "memory.json",
                "inventory_file": local / "inventory.json",
                "chats_file": local / "chats.json",
            },
        )
        settings.mobile.enabled = False
        settings.features.memory = False
        settings.agent.explicit_module_access = True
        if context is not None:
            settings.model.num_ctx = context
        if batch is not None:
            settings.model.n_batch = batch
        settings.security.allowed_file_roots = (str(local), str(original.resources_dir))
        configuration._settings = settings
        coordinator = None
        manager = None
        completion = None
        saved_policy = None
        try:
            settings.initialize()
            coordinator = ChatCoordinator(settings=settings, event_hub=EventHub())
            if thinking_baseline:
                from dataclasses import replace

                import ai.general_response as general

                saved_policy = general.general_response_budget
                general.general_response_budget = lambda question, config: replace(
                    saved_policy(question, config), allow_reasoning=True
                )
            manager = get_llama_manager()
            start = time.perf_counter()
            coordinator._ensure_model_ready(lambda _: None)
            report["cold_model_readiness_ms"] = (time.perf_counter() - start) * 1000
            with cancellable_lock(manager._inference_lock, deadline=time.monotonic() + 60):
                pass
            report["memory_loaded"] = memory()
            report["effective_start_parameters"] = manager.runtime_info()
            from llama_cpp import llama_cpp as native

            calls = []
            completion = manager.create_chat_completion

            def measured(**kwargs):
                ctx = manager._llm._ctx.ctx
                native.llama_perf_context_reset(ctx)
                call = {
                    "message_count": len(kwargs["messages"]),
                    "message_chars": sum(len(m.get("content", "")) for m in kwargs["messages"]),
                    "tools": len(kwargs.get("tools") or []),
                    "allow_reasoning": kwargs.get("allow_reasoning", True),
                    "max_tokens": kwargs.get("max_tokens"),
                    "first_chunk_ms": None,
                    "memory_before_inference": memory(),
                }
                kwargs["seed"] = seed
                start = time.perf_counter()
                stream = completion(**kwargs)
                call["call_setup_ms"] = (time.perf_counter() - start) * 1000
                start = time.perf_counter()
                try:
                    for chunk in stream:
                        if call["first_chunk_ms"] is None:
                            call["first_chunk_ms"] = (time.perf_counter() - start) * 1000
                            call["memory_first_chunk"] = memory()
                        yield chunk
                finally:
                    stream.close()
                    call["stream_ms"] = (time.perf_counter() - start) * 1000
                    call["memory_after_inference"] = memory()
                    perf = native.llama_perf_context(ctx)
                    call.update(
                        {
                            key: getattr(perf, key)
                            for key in ("t_p_eval_ms", "t_eval_ms", "n_p_eval", "n_eval")
                        }
                    )
                    calls.append(call)

            manager.create_chat_completion = measured
            for run in range(samples):
                conversations = {}
                for case in cases:
                    calls.clear()
                    job = coordinator.submit(
                        message=case.question,
                        conversation_id=conversations.get(case.follows, ""),
                        work_mode=True,
                    )
                    from core.response_budget import general_response_budget

                    deadline = (
                        time.monotonic()
                        + general_response_budget(case.question, settings).seconds
                        + 40
                    )
                    while job["status"] not in {"completed", "failed", "cancelled"}:
                        if time.monotonic() > deadline:
                            coordinator.cancel(job["id"])
                            raise TimeoutError("Ensaio excedeu o prazo; cancelamento solicitado.")
                        time.sleep(0.1)
                        job = coordinator.get_job(job["id"])
                    conversations[case.id] = job["conversation_id"]
                    if job["access_modules"] or any(call["tools"] for call in calls):
                        raise RuntimeError("O ensaio tentou acessar módulos ou ferramentas.")
                    report["turns"].append({"run": run, **sample_result(case, job, calls)})
                    if on_sample:
                        on_sample(report)
                    print(f"{run}/{case.id}: {job['status']}", flush=True)
            report["native"] = manager.runtime_info()
        finally:
            try:
                if coordinator:
                    coordinator.shutdown()
                if manager:
                    if completion:
                        manager.create_chat_completion = completion
                    manager.stop()
            finally:
                if saved_policy:
                    general.general_response_budget = saved_policy
                configuration._settings = previous
    report["memory_after_unload"] = memory()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true", help="autoriza carregar o GGUF configurado")
    parser.add_argument("--samples", type=int, default=2, choices=range(1, 11))
    parser.add_argument("--context", type=int, choices=(8192, 16384, 24576))
    parser.add_argument("--batch", type=int, choices=(256, 512, 1024))
    parser.add_argument("--corpus", choices=("detailed", "simple"), default="detailed")
    parser.add_argument("--thinking-baseline", action="store_true")
    args = parser.parse_args()
    if not args.model:
        print("Corpus sintético disponível. Use --model para medir o modelo real.")
        return
    from core.settings import get_settings

    settings = get_settings()
    output = validate_path(
        settings.base_dir
        / "data"
        / "latency_benchmarks"
        / f"detailed-{datetime.now():%Y%m%d-%H%M%S-%f}.json",
        allow_create=True,
    )
    atomic_write_json(
        output,
        run_benchmark(
            settings,
            samples=args.samples,
            context=args.context,
            batch=args.batch,
            on_sample=lambda report: atomic_write_json(output, report),
            corpus=args.corpus,
            thinking_baseline=args.thinking_baseline,
        ),
    )
    print(f"Medição salva em {output}")


if __name__ == "__main__":
    main()
