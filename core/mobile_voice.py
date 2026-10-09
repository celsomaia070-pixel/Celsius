"""Apoio local para transcrever a voz vinda do celular."""

import io
import threading
import wave
from pathlib import Path
from time import monotonic

import numpy as np

from core.file_security import validate_managed_path, validate_path
from core.operation_control import acquire_cancellable, check_control

_mobile_whisper_model = None
_mobile_whisper_name = None
_mobile_whisper_lock = threading.Lock()
MAX_AUDIO_SECONDS = 30
MODEL_WAIT_SECONDS = 10


def _local_model_path(model_name: str) -> str:
    from faster_whisper.utils import download_model
    from huggingface_hub.constants import HF_HUB_CACHE

    if Path(model_name).is_dir():
        root = validate_path(model_name)
        allowed_root = root
    else:
        allowed_root = Path(HF_HUB_CACHE)
        root = validate_managed_path(
            download_model(model_name, local_files_only=True), data_root=allowed_root
        )
    # O faster-whisper pode baixar o tokenizer se faltar, mesmo com local_files_only.
    for name in ("model.bin", "tokenizer.json"):
        if not validate_managed_path(root / name, data_root=allowed_root).is_file():
            raise FileNotFoundError("Modelo de voz local incompleto.")
    return str(root)


def decode_wav_to_float32(audio: bytes) -> tuple[np.ndarray, int]:
    """Decodifica bytes WAV PCM em amostras mono float32."""

    with wave.open(io.BytesIO(audio), "rb") as wav:
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        sample_rate = wav.getframerate()
        if channels not in (1, 2) or not 8000 <= sample_rate <= 192000:
            raise ValueError("Formato WAV inválido. Use áudio mono ou estéreo.")
        if wav.getnframes() > sample_rate * MAX_AUDIO_SECONDS:
            raise ValueError("Gravação muito longa. Envie até 30 segundos de voz por vez.")
        frames = wav.readframes(wav.getnframes())

    if not frames:
        raise ValueError("Audio vazio.")
    if len(frames) % (channels * sample_width):
        raise ValueError("Gravação WAV incompleta. Grave novamente.")

    if sample_width == 1:
        samples = (np.frombuffer(frames, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif sample_width == 2:
        samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    elif sample_width == 4:
        samples = np.frombuffer(frames, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"WAV com profundidade de {sample_width * 8} bits nao suportada.")

    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)

    return samples.astype(np.float32), sample_rate


def transcribe_mobile_wav(audio: bytes, *, model_name: str = "small") -> str:
    """Transcreve WAV gravado no navegador sem precisar de ffmpeg externo."""

    global _mobile_whisper_model, _mobile_whisper_name

    check_control()
    samples, sample_rate = decode_wav_to_float32(audio)
    if len(samples) < sample_rate * 0.3:
        raise ValueError("Audio muito curto. Fale por mais tempo.")
    if float(np.max(np.abs(samples))) < 0.003:
        raise ValueError("Audio muito silencioso. Fale mais perto do celular.")

    if sample_rate != 16000:
        samples = _resample_linear(samples, sample_rate, 16000)

    acquire_cancellable(_mobile_whisper_lock, deadline=monotonic() + MODEL_WAIT_SECONDS)
    try:
        # Mantém um modelo em cache; só substitui após carregar o novo com sucesso.
        if _mobile_whisper_model is None or _mobile_whisper_name != model_name:
            try:
                from faster_whisper import WhisperModel
            except ModuleNotFoundError as exc:
                raise RuntimeError(
                    "faster-whisper nao esta instalado para transcrever voz local."
                ) from exc
            try:
                model = WhisperModel(
                    _local_model_path(model_name),
                    device="cpu",
                    compute_type="int8",
                    local_files_only=True,
                )
            except OSError as exc:
                raise RuntimeError(
                    "Modelo de voz indisponível em disco. Configure o Whisper local; "
                    "nenhum modelo será baixado durante a conversa."
                ) from exc
            check_control()
            _mobile_whisper_model, _mobile_whisper_name = model, model_name

        check_control()
        segments, _info = _mobile_whisper_model.transcribe(
            samples,
            language="pt",
            beam_size=3,
            vad_filter=True,
            vad_parameters={
                "min_silence_duration_ms": 300,
                "speech_pad_ms": 200,
            },
            initial_prompt="Portugues do Brasil. Comando curto para o Celsius Project AI.",
            word_timestamps=False,
        )
        parts = []
        # Os segmentos são lazy: conservar o lock até terminar a inferência real.
        for segment in segments:
            check_control()
            parts.append(segment.text.strip())
        check_control()
        transcript = " ".join(parts).strip()
    finally:
        _mobile_whisper_lock.release()
    if not transcript:
        raise ValueError("Nao consegui entender a gravacao.")
    return transcript


def _resample_linear(samples: np.ndarray, source_rate: int, target_rate: int) -> np.ndarray:
    if source_rate == target_rate:
        return samples.astype(np.float32)
    duration = len(samples) / float(source_rate)
    target_length = max(1, int(duration * target_rate))
    source_positions = np.linspace(0.0, len(samples) - 1, num=len(samples), dtype=np.float32)
    target_positions = np.linspace(0.0, len(samples) - 1, num=target_length, dtype=np.float32)
    return np.interp(target_positions, source_positions, samples).astype(np.float32)
