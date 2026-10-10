"""Mede contexto de documento/ferramenta com GGUF local e dados sintéticos.

Use --model --samples 3; --reset-prefix é o controle sem reutilização do prefixo.
Não executa ferramentas ou acessa documentos do usuário. Não é avaliação de qualidade/SLA.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.file_security import validate_path
from core.json_persistence import atomic_write_json


def run_benchmark(settings, *, samples=3, reset_prefix=False, brief=False, on_sample=None):
    if not 1 <= samples <= 10:
        raise ValueError("samples deve estar entre 1 e 10")
    import psutil
    from llama_cpp import llama_cpp as native

    from ai.context_budget import WorkingMemory, prepare_agent_context
    from core.llama_cpp import LlamaManager
    from core.model_router import model_start_kwargs
    from core.operation_control import cancellable_lock
    from core.turn_metrics import TurnMetrics, bind_metrics

    manager = LlamaManager()
    report = {
        "scope": "synthetic_document_tool_context_real_model",
        "external_channels": False,
        "tools_executed": 0,
        "responses_recorded": False,
        "not_a_quality_score_or_sla": True,
        "reset_prefix": reset_prefix,
        "brief": brief,
        "samples": [],
        "source_hashes": {
            path: hashlib.sha256(
                (Path(__file__).resolve().parents[1] / path).read_bytes()
            ).hexdigest()
            for path in (
                "core/llama_cpp.py",
                "ai/context_budget.py",
                "scripts/benchmark_agent_context.py",
            )
        },
    }
    tools = [
        {
            "type": "function",
            "function": {
                "name": "ler_arquivo",
                "description": "Lê um arquivo local autorizado.",
                "parameters": {
                    "type": "object",
                    "properties": {"caminho": {"type": "string"}},
                    "required": ["caminho"],
                },
            },
        }
    ]
    source = (
        "\n".join(
            f"Item sintético {index}: separação de dados, cálculo local e revisão das evidências."
            for index in range(60)
        )
        + "\nReserva: 25%. Tempo total: 240 minutos. Tempo por unidade: 12 minutos."
    )
    base = [
        {
            "role": "system",
            "content": "Responda em português usando somente a evidência fornecida. "
            "O arquivo já foi lido. Não invoque ferramentas. Confira o cálculo antes de responder.",
        },
        {"role": "user", "content": "Leia o documento sintético já autorizado."},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "synthetic_read",
                    "type": "function",
                    "function": {"name": "ler_arquivo", "arguments": '{"caminho":"sintetico.txt"}'},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "synthetic_read", "content": source},
        {"role": "assistant", "content": "O conteúdo está disponível."},
    ]
    try:
        start = time.perf_counter()
        manager.start(**model_start_kwargs(settings.llm_model, settings=settings))
        with cancellable_lock(manager._inference_lock, deadline=time.monotonic() + 60):
            pass
        report["cold_readiness_ms"] = (time.perf_counter() - start) * 1000
        report["runtime"] = manager.runtime_info()
        if not report["runtime"]["loaded"]:
            raise RuntimeError("Modelo indisponível")
        for sample in range(samples):
            messages = base + [
                {
                    "role": "user",
                    "content": f"Rodada {sample + 1}. Em uma frase: com a reserva de 25%, quantas unidades "
                    "cabem nos 240 minutos, se cada unidade usa 12 minutos?",
                }
            ]
            deadline = time.monotonic() + 120
            metrics = TurnMetrics()
            with bind_metrics(metrics):
                start = time.perf_counter()
                prepared, output, budget = prepare_agent_context(
                    messages,
                    tools,
                    manager,
                    1024,
                    num_ctx=settings.num_ctx,
                    working_memory=WorkingMemory(),
                    deadline=deadline,
                )
                prepare_ms = (time.perf_counter() - start) * 1000
                counter_times = {}
                for cached in (False, True):
                    durations = []
                    for _ in range(5):
                        if not cached:
                            manager._prompt_formatter_key = None
                        start = time.perf_counter()
                        manager.prompt_token_count(prepared, tools=tools, deadline=deadline)
                        durations.append((time.perf_counter() - start) * 1000)
                    counter_times["cached" if cached else "recompiled"] = durations
                if reset_prefix:
                    manager._llm.reset()
                ctx = manager._llm._ctx.ctx
                native.llama_perf_context_reset(ctx)
                chunks = []
                tool_calls = False
                start = time.perf_counter()
                first = None
                finish = None
                stream = manager.create_chat_completion(
                    messages=prepared,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=output,
                    stream=True,
                    temperature=0.1,
                    seed=42,
                    allow_reasoning=not brief,
                    deadline=deadline,
                )
                try:
                    for chunk in stream:
                        choice = chunk["choices"][0]
                        delta = choice.get("delta", {})
                        tool_calls |= bool(delta.get("tool_calls"))
                        text = delta.get("content") or ""
                        if text and first is None:
                            first = (time.perf_counter() - start) * 1000
                        chunks.append(text)
                        finish = choice.get("finish_reason") or finish
                finally:
                    stream.close()
                elapsed = (time.perf_counter() - start) * 1000
                perf = native.llama_perf_context(ctx)
                answer = "".join(chunks)
                visible = answer.split("</think>")[-1] if "</think>" in answer else answer
                if "<think>" in visible:
                    visible = ""
                result = {
                    "sample": sample,
                    "prepare_ms": prepare_ms,
                    "counter_ms": counter_times,
                    "first_chunk_ms": first,
                    "total_ms": elapsed,
                    "finish_reason": finish,
                    "requested_tool_call": tool_calls,
                    "expected_number_present": bool(
                        re.search(r"\b(?:15|quinze)\b", visible.lower())
                    ),
                    "budget": budget,
                    "rss_bytes": psutil.Process().memory_info().rss,
                    "native": {
                        key: getattr(perf, key)
                        for key in ("t_p_eval_ms", "t_eval_ms", "n_p_eval", "n_eval")
                    },
                }
                report["samples"].append(result)
                if on_sample:
                    on_sample(report)
                print(
                    f"{sample}: finish={finish}, ferramenta={tool_calls}, "
                    f"fato={result['expected_number_present']}, tokens_prefill={perf.n_p_eval}",
                    flush=True,
                )
    finally:
        manager.stop()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", action="store_true")
    parser.add_argument("--samples", type=int, default=3, choices=range(1, 11))
    parser.add_argument("--reset-prefix", action="store_true")
    parser.add_argument("--brief", action="store_true", help="controle sintético sem raciocínio")
    args = parser.parse_args()
    if not args.model:
        print("Use --model para medir o GGUF configurado, sem executar ferramentas.")
        return
    from core.settings import get_settings

    settings = get_settings()
    output = validate_path(
        settings.base_dir
        / "data"
        / "latency_benchmarks"
        / f"agent-context-{datetime.now():%Y%m%d-%H%M%S-%f}.json",
        allow_create=True,
    )
    report = run_benchmark(
        settings,
        samples=args.samples,
        reset_prefix=args.reset_prefix,
        brief=args.brief,
        on_sample=lambda partial: atomic_write_json(output, partial),
    )
    atomic_write_json(output, report)
    print(f"Medição salva em {output}")


if __name__ == "__main__":
    main()
