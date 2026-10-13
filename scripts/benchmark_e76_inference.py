"""E7.6 opt-in GGUF CPU/GPU inference measurement, using only local installed model.

Requires --real-model and an explicit --mode cpu|gpu. No downloads, external
channels, user documents, tools, RAG files, chat storage, or response text logs.
Runs in a separate process, one model load at a time; strict bounded samples.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402


def summarize(values: list[float]) -> dict:
    if not values:
        return {"samples": 0, "p50_ms": None, "p95_ms": None}
    ordered = sorted(values)
    return {
        "samples": len(ordered),
        "p50_ms": round(statistics.median(ordered), 3),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 3),
    }


def run(*, mode: str, samples: int = 2, max_tokens: int = 32, context: int = 2048) -> dict:
    if mode not in {"cpu", "gpu"} or samples not in (1, 2, 3):
        raise ValueError("Mode cpu/gpu; samples 1..3")
    if max_tokens not in (16, 32, 48, 64) or context not in (1024, 2048, 4096):
        raise ValueError("Context/tokens outside controlled test bounds")

    import psutil
    from llama_cpp import llama_cpp as native

    from core.hardware import detect_gpu
    from core.llama_cpp import LlamaManager
    from core.operation_control import bind_control
    from core.settings import get_settings

    config = get_settings()
    model_path = config.get_model_path(config.llm_model)
    if not model_path.is_file():
        return {
            "status": "skipped",
            "mode": mode,
            "reason": "configured_gguf_not_present",
            "model_id": config.llm_model,
        }
    if mode == "gpu" and not native.llama_supports_gpu_offload():
        return {
            "status": "skipped",
            "mode": mode,
            "reason": "native_backend_does_not_support_gpu_offload",
            "model_id": config.llm_model,
        }

    gpu = detect_gpu()
    if mode == "gpu" and gpu.vram_mb <= 0:
        return {
            "status": "skipped",
            "mode": mode,
            "reason": "gpu_device_not_detected",
            "model_id": config.llm_model,
        }

    process = psutil.Process()
    process_rss_before = process.memory_info().rss
    measured_rss = [process_rss_before]
    stop_sampler = threading.Event()

    def sampler():
        while not stop_sampler.wait(0.025):
            try:
                measured_rss.append(process.memory_info().rss)
            except (psutil.Error, OSError):
                break

    worker = threading.Thread(target=sampler, name="e76-memory", daemon=True)
    manager = LlamaManager()
    worker.start()
    result = {
        "scope": "local_real_gguf_synthetic_prompt",
        "status": "ok",
        "mode": mode,
        "model_id": config.llm_model,
        "configured_model_bytes": model_path.stat().st_size,
        "native_gpu_offload_supported": bool(native.llama_supports_gpu_offload()),
        "reported_gpu_api": gpu.api,
        "reported_gpu_vram_total_mb": gpu.vram_mb,
        "gpu_vram_peak_bytes": None,
        "gpu_vram_peak_status": "unavailable_for_amd_vulkan_no_reliable_process_sampler",
        "model_answers_retained": False,
        "model_prompts_from_user": False,
        "external_network": False,
        "samples": [],
        "process_rss_before_bytes": process_rss_before,
    }
    try:
        start = time.perf_counter()
        with bind_control(None, time.monotonic() + 180):
            loaded = manager.start(
                model_id=config.llm_model,
                n_gpu_layers=0 if mode == "cpu" else -1,
                n_ctx=context,
                n_batch=128,
                n_threads=6,
                use_mmap=True,
                use_mlock=False,
                offload_kqv=mode == "gpu",
                flash_attn=False,
            )
        runtime = manager.runtime_info()
        result["cold_load_ms"] = round((time.perf_counter() - start) * 1000, 3)
        result["rss_loaded_bytes"] = process.memory_info().rss
        result["runtime_summary"] = {
            key: runtime.get(key)
            for key in (
                "loaded",
                "gpu_offload_available",
                "configured_gpu_layers",
                "cpu_fallback",
                "fallback_reason",
                "effective_context",
                "effective_batch",
                "offloaded_layers",
            )
        }
        if not loaded or not runtime["loaded"]:
            raise RuntimeError("Native model failed to start")
        if mode == "gpu" and (
            runtime.get("cpu_fallback") or runtime.get("configured_gpu_layers") == 0
        ):
            result["status"] = "skipped"
            result["reason"] = "gpu_fell_back_to_cpu"
            return result

        # Identical non-sensitive prompt and controls in each mode.
        messages = [
            {
                "role": "system",
                "content": "Responda em português em uma frase curta. /no_think",
            },
            {"role": "user", "content": "Qual é a soma de vinte e cinco com dezessete?"},
        ]
        for index in range(samples):
            started = time.perf_counter()
            first_content_ms = None
            content_fragments = 0
            finish = None
            context_native = manager._llm._ctx.ctx
            native.llama_perf_context_reset(context_native)
            with bind_control(None, time.monotonic() + 150):
                stream = manager.create_chat_completion(
                    messages=messages,
                    stream=True,
                    temperature=0.0,
                    seed=42,
                    max_tokens=max_tokens,
                    allow_reasoning=False,
                    deadline=time.monotonic() + 150,
                )
                try:
                    for chunk in stream:
                        choice = chunk["choices"][0]
                        text_fragment = choice.get("delta", {}).get("content") or ""
                        finish = choice.get("finish_reason") or finish
                        if text_fragment:
                            content_fragments += 1
                            if first_content_ms is None:
                                first_content_ms = (time.perf_counter() - started) * 1000
                finally:
                    stream.close()
            elapsed_ms = (time.perf_counter() - started) * 1000
            perf = native.llama_perf_context(context_native)
            generation_tokens = int(perf.n_eval)
            result["samples"].append(
                {
                    "run": index + 1,
                    "time_to_first_visible_content_ms": (
                        round(first_content_ms, 3) if first_content_ms is not None else None
                    ),
                    "total_ms": round(elapsed_ms, 3),
                    "native_prompt_tokens": int(perf.n_p_eval),
                    "native_generation_tokens": generation_tokens,
                    "native_generation_ms": round(float(perf.t_eval_ms), 3),
                    "tokens_per_second_native": (
                        round(generation_tokens / (float(perf.t_eval_ms) / 1000), 3)
                        if perf.t_eval_ms > 0
                        else None
                    ),
                    "visible_content_chunks": content_fragments,
                    "finish_reason": finish,
                    "rss_after_bytes": process.memory_info().rss,
                }
            )
        result["total_duration_ms"] = summarize(
            [sample["total_ms"] for sample in result["samples"]]
        )
        result["first_content_ms"] = summarize(
            [
                sample["time_to_first_visible_content_ms"]
                for sample in result["samples"]
                if sample["time_to_first_visible_content_ms"] is not None
            ]
        )
        result["measured_tokens_per_sec"] = [
            sample["tokens_per_second_native"] for sample in result["samples"]
        ]
        result["limitations"] = [
            "Only one installed GGUF, one fixed synthetic question, bounded short replies.",
            "CPU/GPU requested modes differ in native offload; layers actually placed unknown.",
            "RSS is sampled process memory, not model-only RAM or GPU VRAM.",
            "Short samples and cached prefix are not end-to-end RAG quality or production SLA.",
            "No model answer text is stored, evaluated or transmitted.",
        ]
        return result
    finally:
        manager.stop()
        stop_sampler.set()
        worker.join(timeout=1)
        result["process_rss_peak_sampled_bytes"] = max(measured_rss)
        result["process_rss_after_stop_bytes"] = process.memory_info().rss


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--real-model", action="store_true")
    parser.add_argument("--mode", choices=("cpu", "gpu"))
    parser.add_argument("--samples", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=32)
    parser.add_argument("--context", type=int, default=2048)
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E76-real-inference.json",
    )
    args = parser.parse_args()
    if not args.real_model:
        print("No model loaded. Use --real-model --mode cpu|gpu to explicitly enable.")
        return 0
    if args.mode is None or args.samples not in (1, 2, 3):
        parser.error("Requires mode cpu/gpu and samples 1..3")
    if args.max_tokens not in (16, 32, 48, 64) or args.context not in (1024, 2048, 4096):
        parser.error("Invalid bounded context or max tokens")
    path = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if path.suffix != ".json":
        parser.error("Output must be .json within .tmp")
    path.parent.mkdir(parents=True, exist_ok=True)
    data = run(
        mode=args.mode,
        samples=args.samples,
        max_tokens=args.max_tokens,
        context=args.context,
    )
    atomic_write_json(path, data)
    print(
        json.dumps(
            {
                "mode": args.mode,
                "status": data["status"],
                "cold_load_ms": data.get("cold_load_ms"),
                "total_p95_ms": data.get("total_duration_ms", {}).get("p95_ms"),
                "gpu_vram_peak_bytes": data.get("gpu_vram_peak_bytes"),
                "output": str(path),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
