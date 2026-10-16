"""Teste opt-in de voz local, com textos fictícios e sem alterar o Celsius.

Execute num ambiente Python 3.10–3.13 separado, com kokoro-onnx e psutil.
Os modelos devem estar baixados: este script nunca faz download ou lê chats.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import socket
import statistics
import sys
import threading
import time
import types
import wave
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
VOICES = ("pf_dora", "pm_alex", "pm_santa")
TEXT = (
    "Olá! Eu sou o Celsius. Posso ajudar você a organizar documentos, "
    "consultar informações e acompanhar suas tarefas."
)
LONG_PARTS = (
    "Este é um exemplo fictício de relatório, usado apenas para testar a voz.",
    "Há três produtos abaixo do estoque mínimo. A sugestão é conferir o histórico de vendas.",
    "O valor ilustrativo da compra é de mil duzentos e cinquenta reais e trinta centavos.",
)


def storage_helpers():
    # O core.__init__ carrega o aplicativo. Aqui só precisamos dos helpers de
    # segurança e persistência, sem importar modelos, preferências ou dados reais.
    if "core" not in sys.modules:
        package = types.ModuleType("core")
        package.__path__ = [str(ROOT / "core")]
        sys.modules["core"] = package
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    return validate_managed_path, atomic_write_json


def validate_inputs(model: Path, voices: Path, output: Path, threads: int, repeats: int):
    validate, _ = storage_helpers()
    model = validate(model, data_root=ROOT / "voices" / "kokoro")
    voices = validate(voices, data_root=ROOT / "voices" / "kokoro")
    output = validate(output, data_root=ROOT / "voices" / "kokoro")
    if threads not in (1, 2, 4) or repeats not in (1, 2, 3):
        raise ValueError("Use 1, 2 ou 4 threads; de 1 a 3 repetições.")
    if model.suffix != ".onnx" or voices.suffix not in (".bin", ".npz"):
        raise ValueError("Informe arquivos locais ONNX e BIN/NPZ.")
    if not model.is_file() or not voices.is_file():
        raise FileNotFoundError("Baixe os modelos explicitamente antes do teste.")
    if output.exists() and any(output.iterdir()):
        raise FileExistsError("A pasta de saída deve estar vazia para preservar testes anteriores.")
    return model, voices, output


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


@contextmanager
def offline_guard():
    def denied(*_args, **_kwargs):
        raise RuntimeError("Rede bloqueada durante a síntese local.")

    with (
        patch.object(socket.socket, "connect", denied),
        patch.object(socket.socket, "connect_ex", denied),
        patch.object(socket, "create_connection", denied),
        patch.object(socket, "getaddrinfo", denied),
    ):
        yield


def run(model: Path, voices: Path, output: Path, *, threads=2, repeats=2) -> dict:
    model, voices, output = validate_inputs(model, voices, output, threads, repeats)
    _, atomic_write_json = storage_helpers()
    output.mkdir(parents=True, exist_ok=True)
    import_started = time.perf_counter()
    import numpy as np
    import onnxruntime as rt
    import psutil
    from kokoro_onnx import Kokoro

    import_ms = (time.perf_counter() - import_started) * 1000
    rt.disable_telemetry_events()
    process = psutil.Process()
    baseline_rss = process.memory_info().rss
    peak = [baseline_rss]
    stop = threading.Event()

    def sample_memory():
        while not stop.wait(0.025):
            peak[0] = max(peak[0], process.memory_info().rss)

    sampler = threading.Thread(target=sample_memory, daemon=True)
    sampler.start()
    result = {
        "real_inference": True,
        "synthetic_text_only": True,
        "network_blocked_during_synthesis": True,
        "llm_concurrency_tested": False,
        "human_pronunciation_approved": False,
        "python": sys.version.split()[0],
        "threads": threads,
        "logical_cpus": psutil.cpu_count(),
        "ram_total_gib": round(psutil.virtual_memory().total / 1024**3, 2),
        "system_cpu_percent_before": psutil.cpu_percent(interval=0.2),
        "versions": {
            name: importlib.metadata.version(name)
            for name in (
                "kokoro-onnx",
                "onnxruntime",
                "numpy",
                "phonemizer",
                "espeakng-loader",
                "psutil",
            )
        },
        "assets": {
            path.name: {"sha256": sha256(path), "bytes": path.stat().st_size}
            for path in (model, voices)
        },
        "import_ms": round(import_ms, 2),
        "measurements": [],
    }
    try:
        with offline_guard():
            options = rt.SessionOptions()
            options.intra_op_num_threads = threads
            options.inter_op_num_threads = 1
            options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
            started = time.perf_counter()
            session = rt.InferenceSession(
                str(model), sess_options=options, providers=["CPUExecutionProvider"]
            )
            engine = Kokoro.from_session(session, str(voices))
            result["load_ms"] = round((time.perf_counter() - started) * 1000, 2)
            result["providers"] = session.get_providers()
            if any(name not in engine.voices for name in VOICES):
                raise ValueError("O pacote não contém todas as vozes brasileiras esperadas.")
            print(f"Modelo carregado: {result['load_ms']} ms; CPU, {threads} threads", flush=True)

            def synthesize(text: str, voice: str, name: str, cold=False):
                cpu_before = process.cpu_times()
                started = time.perf_counter()
                audio, rate = engine.create(text, voice=voice, lang="pt-br", speed=1.0)
                elapsed = time.perf_counter() - started
                cpu_after = process.cpu_times()
                audio = np.asarray(audio).ravel()
                if not len(audio) or not np.isfinite(audio).all() or np.max(np.abs(audio)) < 0.0001:
                    raise RuntimeError("O modelo produziu áudio vazio, inválido ou silencioso.")
                duration = len(audio) / rate
                path = output / f"{name}.wav"
                with wave.open(str(path), "wb") as wav:
                    wav.setnchannels(1)
                    wav.setsampwidth(2)
                    wav.setframerate(rate)
                    wav.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())
                cpu = cpu_after.user + cpu_after.system - cpu_before.user - cpu_before.system
                item = {
                    "voice": voice,
                    "sample": name,
                    "cold_inference": cold,
                    "synthesis_ms": round(elapsed * 1000, 2),
                    "audio_seconds": round(duration, 3),
                    "rtf": round(elapsed / duration, 4),
                    "process_cpu_percent_machine": round(
                        cpu / elapsed / (psutil.cpu_count() or 1) * 100, 2
                    ),
                    "rss_mib_after": round(process.memory_info().rss / 1024**2, 2),
                    "sample_rate": rate,
                    "audio": path.name,
                    "clipping_fraction": round(float(np.mean(np.abs(audio) >= 1)), 6),
                }
                result["measurements"].append(item)
                print(
                    f"{name}: {item['synthesis_ms']} ms, áudio {duration:.1f}s, RTF {item['rtf']}",
                    flush=True,
                )
                return np.clip(audio, -1, 1), rate

            for voice in VOICES:
                for index in range(repeats):
                    synthesize(TEXT, voice, f"{voice}_{index + 1}", cold=not result["measurements"])

            chunks = []
            first_chunk_ms = None
            for index, text in enumerate(LONG_PARTS):
                audio, rate = synthesize(text, "pm_alex", f"relatorio_trecho_{index + 1}")
                chunks.append(audio)
                if index == 0:
                    first_chunk_ms = result["measurements"][-1]["synthesis_ms"]
            combined = np.concatenate(chunks)
            with wave.open(str(output / "relatorio_pm_alex.wav"), "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes((combined * 32767).astype("<i2").tobytes())
            result["first_report_chunk_ms"] = first_chunk_ms
            result["first_chunk_metric"] = (
                "trecho completo disponível; não inclui rede, LLM ou reprodução"
            )
            result["status"] = "completed"
    finally:
        stop.set()
        sampler.join(timeout=2)
        result["rss_baseline_after_imports_mib"] = round(baseline_rss / 1024**2, 2)
        result["rss_peak_mib"] = round(peak[0] / 1024**2, 2)
        result["rss_peak_growth_mib"] = round((peak[0] - baseline_rss) / 1024**2, 2)
        if "status" not in result:
            result["status"] = "failed"
        atomic_write_json(output / "medicoes.json", result)
    warm = [
        x["synthesis_ms"]
        for x in result["measurements"]
        if not x["cold_inference"] and x["sample"].startswith(VOICES)
    ]
    result["warm_median_ms"] = round(statistics.median(warm), 2) if warm else None
    atomic_write_json(output / "medicoes.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="Autoriza a inferência local real")
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--voices", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), default=2)
    parser.add_argument("--repeats", type=int, choices=(1, 2, 3), default=2)
    args = parser.parse_args()
    if not args.run:
        parser.error("Use --run para executar o teste. Nada foi carregado.")
    result = run(args.model, args.voices, args.output, threads=args.threads, repeats=args.repeats)
    print(
        f"Concluído: mediana aquecida {result['warm_median_ms']} ms; pico {result['rss_peak_mib']} MiB"
    )


if __name__ == "__main__":
    main()
