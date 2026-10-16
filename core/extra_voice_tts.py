"""Provedores locais Supertonic 3/Chatterbox V3 com worker persistente e cancelamento."""

from __future__ import annotations

import asyncio
import contextlib
import io
import math
import os
import queue
import re
import subprocess
import threading
import wave
from pathlib import Path

from core.file_security import validate_managed_path
from core.kokoro_tts import KokoroProcess, _kokoro_portuguese_pronunciation, _percent
from core.tts import prepare_tts_text_for_speech, split_tts_fast_start

ENGINES = ("supertonic3", "chatterbox-v3", "piper")
PIPER_STYLES = ("cadu", "faber", "jeff")
STYLES = tuple(f"{gender}{n}" for gender in ("M", "F") for n in range(1, 6))


def parse_pitch_semitones(value: str) -> float:
    """Aceita +2st (semitons) ou +35Hz (aproximação pela frequência-base de 200Hz)."""
    match = re.fullmatch(r"\s*([+-]?\d+(?:\.\d+)?)\s*(st|Hz)\s*", value or "", re.IGNORECASE)
    if not match:
        raise ValueError("Use tom +2st, -2st ou +20Hz (limite de cinco semitons).")
    amount, unit = float(match.group(1)), match.group(2).lower()
    steps = (
        amount if unit == "st" else 12 * math.log2((200 + amount) / 200) if amount > -200 else -100
    )
    if not math.isfinite(steps) or not -5 <= steps <= 5:
        raise ValueError("O ajuste de tom deve ficar entre -5st e +5st.")
    return steps


_cache: dict[tuple[str, str], ExtraVoiceProcess] = {}
_cache_lock = threading.Lock()


def engine_files(base_dir: Path, engine: str) -> tuple[Path, Path, Path]:
    if engine not in ENGINES:
        raise ValueError("Mecanismo de voz inválido")
    root = Path(base_dir).resolve()
    folder = (
        root
        / "voices"
        / {"supertonic3": "supertonic", "chatterbox-v3": "chatterbox", "piper": "piper"}[engine]
    )
    python = validate_managed_path(
        folder / "runtime" / ("Scripts/python.exe" if os.name == "nt" else "bin/python"),
        data_root=folder,
    )
    worker = validate_managed_path(
        root / "tools" / "extra_voice_runtime.py", data_root=root / "tools"
    )
    if engine == "supertonic3":
        resource = folder / "assets" / "onnx" / "duration_predictor.onnx"
    elif engine == "piper":
        resource = folder / "models"
    else:
        resource = folder / "hf_cache" / "hub" / "models--ResembleAI--chatterbox" / "snapshots"
    return python, worker, resource


def engine_available(base_dir: Path, engine: str) -> bool:
    try:
        python, worker, resource = engine_files(base_dir, engine)
        if engine == "supertonic3":
            # O modelo é composto por módulos e estilos; verificar todos na pasta fixa.
            folder = Path(base_dir).resolve() / "voices" / "supertonic" / "assets"
            from_filename = [folder / "voice_styles" / f"{v}.json" for v in STYLES]
            return (
                python.is_file()
                and worker.is_file()
                and resource.is_file()
                and all(p.is_file() for p in from_filename)
            )
        if engine == "piper":
            return (
                python.is_file()
                and worker.is_file()
                and resource.is_dir()
                and all(
                    (resource / f"pt_BR-{v}-medium.onnx").is_file()
                    and (resource / f"pt_BR-{v}-medium.onnx.json").is_file()
                    for v in PIPER_STYLES
                )
            )
        candidates = list(resource.glob("*/t3_mtl23ls_v3.safetensors")) if resource.is_dir() else []
        return python.is_file() and worker.is_file() and bool(candidates)
    except (OSError, ValueError, PermissionError):
        return False


class ExtraVoiceProcess(KokoroProcess):
    """Reutiliza a fila de três vagas, resposta WAV, timeout e cancelamento do Kokoro."""

    def __init__(self, base_dir: Path, engine: str):
        # Evita recarga demorada do Supertonic após poucos minutos sem fala.
        super().__init__(
            base_dir, threads=2, idle_seconds=900 if engine in {"supertonic3", "piper"} else 300
        )
        self.engine = engine
        self.python, self.worker, self.resource = engine_files(base_dir, engine)

    def _start(self, deadline, cancelled):
        if self.process is not None and self.process.poll() is None:
            return
        self._stop()
        if not engine_available(self.worker.parent.parent, self.engine):
            raise RuntimeError(f"Voz local {self.engine} não instalada nesta máquina.")
        # Bibliotecas de áudio usam diretórios do perfil para dados linguísticos (spaCy).
        # Não encaminhar tokens, chaves nem configurações sensíveis do Celsius.
        allowed = {
            "SYSTEMROOT",
            "WINDIR",
            "TEMP",
            "TMP",
            "PATH",
            "USERPROFILE",
            "LOCALAPPDATA",
            "APPDATA",
            "PROGRAMDATA",
            "HOMEDRIVE",
            "HOMEPATH",
        }
        env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        env["PYTHONIOENCODING"] = "utf-8"
        env["HF_HUB_DISABLE_TELEMETRY"] = "1"
        self.process = subprocess.Popen(
            [str(self.python), "-I", "-u", str(self.worker), "--engine", self.engine],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            cwd=str(self.worker.parent.parent),
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        self.responses = queue.Queue(maxsize=2)
        threading.Thread(
            target=self._read,
            args=(self.process.stdout, self.responses),
            name="CelsiusExtraVoiceReader",
            daemon=True,
        ).start()
        ready = self._wait(deadline, cancelled)
        if ready.get("type") != "ready":
            raise RuntimeError(f"Não foi possível carregar o motor local {self.engine}.")


def get_extra_broker(base_dir: Path, engine: str) -> ExtraVoiceProcess:
    key = (str(Path(base_dir).resolve()), engine)
    with _cache_lock:
        if key not in _cache or _cache[key].closed.is_set():
            _cache[key] = ExtraVoiceProcess(base_dir, engine)
        return _cache[key]


def shutdown_extra_voices():
    with _cache_lock:
        for proc in _cache.values():
            proc.close()
        _cache.clear()


import atexit

atexit.register(shutdown_extra_voices)


def warm_selected_local_voice(settings) -> None:
    """Aquece o modelo ativo em segundo plano, sem usar conteúdo de conversas."""
    engine = getattr(settings.voice, "provider", "")
    if engine not in {"supertonic3", "piper"} or not engine_available(settings.base_dir, engine):
        return
    voice = getattr(settings.voice, "voice", "M1")
    choices = STYLES if engine == "supertonic3" else PIPER_STYLES
    if voice not in choices:
        return
    # Uma voz com problemas não deve impedir o servidor de iniciar.
    with contextlib.suppress(RuntimeError, TimeoutError, OSError, ValueError):
        # O mesmo worker usado na próxima fala; a inicialização não bloqueia o chat.
        get_extra_broker(settings.base_dir, engine).synthesize(
            "Olá.",
            voice,
            1.0,
            0.7,
            threading.Event(),
            timeout=50,
        )


class ExtraVoiceTTSProvider:
    def __init__(self, config):
        self.config = config
        self.cancelled = threading.Event()
        self.events = set()
        self.event_lock = threading.Lock()

    def cancel(self):
        self.cancelled.set()
        with self.event_lock:
            for ev in self.events:
                ev.set()

    async def synthesize(self, text: str) -> bytes:
        if self.cancelled.is_set():
            raise RuntimeError("Fala cancelada")
        engine = self.config.provider
        voice = self.config.voice
        if engine == "supertonic3" and voice not in STYLES:
            raise ValueError("Perfil Supertonic inválido")
        if engine == "chatterbox-v3" and voice != "v3_pt":
            raise ValueError("Perfil Chatterbox inválido")
        if engine == "piper" and voice not in PIPER_STYLES:
            raise ValueError("Perfil Piper inválido")
        speech = _kokoro_portuguese_pronunciation(prepare_tts_text_for_speech(text))
        if not speech:
            return b""
        if len(speech) > 20000:
            raise ValueError("Texto longo demais para síntese local")
        broker = get_extra_broker(
            self.config.base_dir or Path(__file__).resolve().parents[1], engine
        )
        cancelled = threading.Event()
        with self.event_lock:
            self.events.add(cancelled)
            if self.cancelled.is_set():
                cancelled.set()
        output = io.BytesIO()
        try:
            with wave.open(output, "wb") as combined:
                combined.setnchannels(1)
                combined.setsampwidth(2)
                combined.setframerate(
                    {"supertonic3": 44100, "chatterbox-v3": 24000, "piper": 22050}[engine]
                )
                # Chatterbox é muito mais lento: limitar chunks evita esperas gigantes.
                for chunk in split_tts_fast_start(
                    speech,
                    first_limit=110 if engine == "chatterbox-v3" else 350,
                    followup_limit=160 if engine == "chatterbox-v3" else 380,
                ):
                    data = await asyncio.to_thread(
                        broker.synthesize,
                        chunk,
                        voice,
                        _percent(
                            self.config.rate,
                            default=1,
                            minimum=0.7 if engine == "supertonic3" else 0.5,
                            maximum=2,
                        ),
                        _percent(self.config.volume, default=1, minimum=0, maximum=2),
                        cancelled,
                        timeout=180
                        if engine == "chatterbox-v3"
                        else (90 if abs(parse_pitch_semitones(self.config.pitch)) >= 0.01 else 45),
                        pitch=parse_pitch_semitones(self.config.pitch),
                    )
                    with wave.open(io.BytesIO(data), "rb") as wav:
                        if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (
                            1,
                            2,
                            {"supertonic3": 44100, "chatterbox-v3": 24000, "piper": 22050}[engine],
                        ):
                            raise RuntimeError("Formato de áudio local incompatível")
                        combined.writeframes(wav.readframes(wav.getnframes()))
            if cancelled.is_set():
                raise asyncio.CancelledError()
            return output.getvalue()
        except asyncio.CancelledError:
            cancelled.set()
            raise
        finally:
            with self.event_lock:
                self.events.discard(cancelled)
