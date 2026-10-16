"""Cliente de voz local com processo persistente e fila limitada entre chamadas."""

from __future__ import annotations

import asyncio
import atexit
import base64
import contextlib
import io
import json
import math
import os
import queue
import re
import subprocess
import threading
import time
import uuid
import wave
from pathlib import Path
from typing import Any

from core.file_security import validate_managed_path

BRAZILIAN_VOICES = ("pf_dora", "pm_alex", "pm_santa")


def _kokoro_portuguese_pronunciation(text: str) -> str:
    """Marca a tônica de Celsius apenas no texto enviado ao sintetizador local."""
    return re.sub(r"(?<!\w)celsius(?!\w)", "Célsius", text, flags=re.IGNORECASE)


MAX_RESPONSE = 8 * 1024 * 1024
_brokers: dict[tuple[str, int], KokoroProcess] = {}
_brokers_lock = threading.Lock()


def runtime_paths(base_dir: Path) -> tuple[Path, Path, Path, Path]:
    root = Path(base_dir).resolve()
    assets = root / "voices" / "kokoro"
    executable = assets / "runtime" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    return (
        validate_managed_path(executable, data_root=assets),
        validate_managed_path(root / "tools/kokoro_runtime.py", data_root=root / "tools"),
        validate_managed_path(assets / "kokoro-v1.0.int8.onnx", data_root=assets),
        validate_managed_path(assets / "voices-v1.0.bin", data_root=assets),
    )


def kokoro_available(base_dir: Path) -> bool:
    try:
        return all(path.is_file() for path in runtime_paths(base_dir))
    except (OSError, PermissionError):
        return False


class KokoroProcess:
    """Uma requisição ativa e até duas aguardando; nunca compartilha o áudio entre pedidos."""

    def __init__(self, base_dir: Path, threads: int = 2, idle_seconds: int = 120):
        if threads not in (1, 2, 4):
            raise ValueError("Kokoro aceita 1, 2 ou 4 threads.")
        self.paths = runtime_paths(base_dir)
        self.threads = threads
        self.idle_seconds = max(120, min(int(idle_seconds), 1800))
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(3)
        self.closed = threading.Event()
        self.process: subprocess.Popen[bytes] | None = None
        self.responses: queue.Queue[dict[str, Any]] | None = None
        self.last_used = 0.0
        self.idle_timer: threading.Timer | None = None

    @staticmethod
    def _read(stdout, responses):
        try:
            while line := stdout.readline(MAX_RESPONSE + 1):
                if len(line) > MAX_RESPONSE:
                    raise ValueError("Resposta de voz maior que o limite.")
                packet = json.loads(line)
                if not isinstance(packet, dict):
                    raise ValueError("Resposta de voz inválida.")
                responses.put(packet, timeout=0.2)
        except (OSError, ValueError, queue.Full):
            pass
        finally:
            with contextlib.suppress(queue.Full):
                responses.put({"error": "process_exited"}, timeout=0.2)

    def _wait(self, deadline, cancelled):
        responses = self.responses
        if responses is None:
            raise RuntimeError("O processo de voz ainda não foi iniciado.")
        while True:
            if cancelled.is_set() or self.closed.is_set():
                raise RuntimeError("Síntese local interrompida.")
            if time.monotonic() >= deadline:
                raise TimeoutError("O Kokoro excedeu o prazo para este trecho de voz.")
            try:
                return responses.get(timeout=0.05)
            except queue.Empty:
                continue

    def _start(self, deadline, cancelled):
        if self.process is not None and self.process.poll() is None:
            return
        self._stop()
        python, worker, model, voices = self.paths
        if not all(path.is_file() for path in self.paths):
            raise RuntimeError(
                "Kokoro local não instalado. Consulte tools/setup_kokoro_runtime.py."
            )
        # O filho só recebe o ambiente básico do sistema, sem tokens ou configuração do Celsius.
        env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() in {"SYSTEMROOT", "WINDIR", "TEMP", "TMP", "PATH"}
        }
        self.process = subprocess.Popen(
            [
                str(python),
                "-I",
                "-u",
                str(worker),
                "--model",
                str(model),
                "--voices",
                str(voices),
                "--threads",
                str(self.threads),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=str(worker.parent.parent),
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.responses = queue.Queue(maxsize=2)
        threading.Thread(
            target=self._read,
            args=(self.process.stdout, self.responses),
            name="CelsiusKokoroReader",
            daemon=True,
        ).start()
        ready = self._wait(deadline, cancelled)
        if ready.get("type") != "ready":
            raise RuntimeError("Não foi possível iniciar o modelo Kokoro local.")

    def _stop(self):
        process, self.process = self.process, None
        if process is None:
            return
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=2)
        for pipe in (process.stdin, process.stdout):
            if pipe:
                pipe.close()

    def _expire(self):
        if self.lock.acquire(blocking=False):
            try:
                if time.monotonic() - self.last_used >= self.idle_seconds - 1:
                    self._stop()
            finally:
                self.lock.release()

    def synthesize(self, text, voice, speed, volume, cancelled, timeout=45, pitch=0.0):
        if not self.slots.acquire(blocking=False):
            raise RuntimeError("A voz local está ocupada. Aguarde a fala atual e tente novamente.")
        acquired = False
        deadline = time.monotonic() + timeout
        try:
            while not acquired:
                if cancelled.is_set() or self.closed.is_set():
                    raise RuntimeError("Síntese local interrompida.")
                if time.monotonic() >= deadline:
                    raise TimeoutError("A fila de voz local excedeu o prazo.")
                acquired = self.lock.acquire(timeout=0.05)
            try:
                self._start(deadline, cancelled)
                process = self.process
                if process is None or process.stdin is None:
                    raise RuntimeError("O canal do processo de voz não está disponível.")
                identifier = uuid.uuid4().hex
                request = {
                    "id": identifier,
                    "text": text,
                    "voice": voice,
                    "speed": speed,
                    "volume": volume,
                    "pitch": pitch,
                }
                process.stdin.write((json.dumps(request, ensure_ascii=False) + "\n").encode())
                process.stdin.flush()
                response = self._wait(deadline, cancelled)
                if response.get("id") != identifier or "audio" not in response:
                    raise RuntimeError("O Kokoro não conseguiu gerar este trecho de voz.")
                audio = base64.b64decode(response["audio"], validate=True)
                if not audio.startswith(b"RIFF") or audio[8:12] != b"WAVE":
                    raise RuntimeError("O Kokoro retornou áudio inválido.")
                if cancelled.is_set():
                    raise RuntimeError("Síntese local interrompida.")
                return audio
            except BaseException:
                self._stop()
                raise
            finally:
                self.last_used = time.monotonic()
                if self.idle_timer:
                    self.idle_timer.cancel()
                self.idle_timer = threading.Timer(self.idle_seconds, self._expire)
                self.idle_timer.daemon = True
                self.idle_timer.start()
        finally:
            if acquired:
                self.lock.release()
            self.slots.release()

    def close(self):
        self.closed.set()
        if self.idle_timer:
            self.idle_timer.cancel()
        if self.lock.acquire(timeout=0.2):
            try:
                self._stop()
            finally:
                self.lock.release()


def get_broker(base_dir: Path, threads: int = 2) -> KokoroProcess:
    key = (str(Path(base_dir).resolve()), threads)
    with _brokers_lock:
        if key not in _brokers or _brokers[key].closed.is_set():
            _brokers[key] = KokoroProcess(base_dir, threads)
        return _brokers[key]


def shutdown_kokoro():
    with _brokers_lock:
        for broker in _brokers.values():
            broker.close()
        _brokers.clear()


atexit.register(shutdown_kokoro)


def _percent(value: str, *, default: float, minimum: float, maximum: float) -> float:
    try:
        number = 1 + float(value.rstrip("%")) / 100
        if not math.isfinite(number):
            return default
        return max(minimum, min(maximum, number))
    except (TypeError, ValueError):
        return default


class KokoroTTSProvider:
    """Sem fallback para a nuvem: ausência de arquivos ou falha é informada ao usuário."""

    def __init__(self, config):
        self.config = config
        self.events = set()
        self.events_lock = threading.Lock()
        self.cancelled = threading.Event()

    def cancel(self):
        # O worker nativo é descartável; stop também impede uma fala ainda não iniciada.
        self.cancelled.set()
        with self.events_lock:
            for event in self.events:
                event.set()

    async def synthesize(self, text: str) -> bytes:
        from core.tts import prepare_tts_text_for_speech, resolve_tts_profile, split_tts_fast_start

        if self.cancelled.is_set():
            raise RuntimeError("Síntese local interrompida.")
        voice = self.config.voice
        if voice not in BRAZILIAN_VOICES:
            profile = resolve_tts_profile(self.config.profile)
            voice = profile.voice if profile and profile.provider == "kokoro-onnx" else "pm_alex"
        speech = _kokoro_portuguese_pronunciation(prepare_tts_text_for_speech(text))
        if not speech.strip():
            return b""
        if len(speech) > 20000:
            raise ValueError("Divida o texto em trechos menores para a voz local.")
        broker = get_broker(
            self.config.base_dir or Path(__file__).resolve().parents[1], self.config.local_threads
        )
        cancelled = threading.Event()
        with self.events_lock:
            self.events.add(cancelled)
            if self.cancelled.is_set():
                cancelled.set()
        output = io.BytesIO()
        try:
            with wave.open(output, "wb") as combined:
                combined.setnchannels(1)
                combined.setsampwidth(2)
                combined.setframerate(24000)
                for chunk in split_tts_fast_start(speech, first_limit=160, followup_limit=300):
                    audio = await asyncio.to_thread(
                        broker.synthesize,
                        chunk,
                        voice,
                        _percent(self.config.rate, default=1, minimum=0.5, maximum=2),
                        _percent(self.config.volume, default=1, minimum=0, maximum=2),
                        cancelled,
                    )
                    with wave.open(io.BytesIO(audio), "rb") as segment:
                        if (
                            segment.getnchannels(),
                            segment.getsampwidth(),
                            segment.getframerate(),
                        ) != (1, 2, 24000):
                            raise RuntimeError("Formato inesperado de áudio local.")
                        combined.writeframes(segment.readframes(segment.getnframes()))
            if cancelled.is_set():
                raise asyncio.CancelledError()
            return output.getvalue()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        finally:
            with self.events_lock:
                self.events.discard(cancelled)
