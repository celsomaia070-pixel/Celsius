"""Worker isolado para as vozes Supertonic 3 e Chatterbox V3 do Celsius.

Canal JSON por stdin/stdout, uma fala por vez; somente arquivos de modelo locais.
Nenhum documento, credencial ou histórico é recebido pelo processo.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import io
import json
import os
import socket
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL_VOICES = ROOT / "voices"
MAX_REQUEST = 8192


def packet(data):
    sys.stdout.buffer.write((json.dumps(data, ensure_ascii=True) + "\n").encode("ascii"))
    sys.stdout.buffer.flush()


def make_wav(samples, sample_rate, volume):
    import numpy as np

    array = np.asarray(samples, dtype="float32").ravel()
    if not 0 < array.size <= sample_rate * 90 or not np.isfinite(array).all():
        raise ValueError("bad_audio")
    # Proteger os ataques e a última sílaba: áudio imediatamente no início/fim
    # era reproduzido com uma borda dura e podia soar cortado no navegador.
    array = np.clip(array * volume, -1, 1)
    fade_frames = min(len(array) // 3, round(sample_rate * 0.006))
    if fade_frames:
        array[:fade_frames] *= np.linspace(0, 1, fade_frames, dtype="float32")
        array[-fade_frames:] *= np.linspace(1, 0, fade_frames, dtype="float32")
    array = np.pad(array, (round(sample_rate * 0.055), round(sample_rate * 0.18)))
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes((array * 32767).astype("<i2").tobytes())
    return output.getvalue()


def natural_wsola_speed(samples, speed):
    """Acelera fala por alinhamento de onda (WSOLA), sem vocoder de fase metálico."""
    import numpy as np
    from audiotsm import wsola
    from audiotsm.io.array import ArrayReader, ArrayWriter

    source = np.asarray(samples, dtype="float32").reshape(1, -1)
    if abs(speed - 1.0) < 0.01 or source.shape[1] < 2048:
        return source.reshape(-1).copy()
    reader = ArrayReader(source)
    writer = ArrayWriter(1)
    wsola(1, speed=speed, frame_length=2048).run(reader, writer)
    result = np.asarray(writer.data, dtype="float32").reshape(-1)
    if result.size < 1 or not np.isfinite(result).all():
        raise RuntimeError("Falha no ajuste natural da velocidade")
    return result


def deny_network(*args, **kwargs):
    raise RuntimeError("Rede desabilitada no processo local de voz")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--engine", choices=("supertonic3", "chatterbox-v3", "piper"), required=True
    )
    args = parser.parse_args()
    engine_name = args.engine
    import numpy as np

    if engine_name == "supertonic3":
        from supertonic import TTS

        folder = LOCAL_VOICES / "supertonic" / "assets"
        if not folder.is_dir():
            raise RuntimeError("Modelo Supertonic local ausente")
        # Sem download automático, o processo de voz não pode acessar a nuvem.
        model = TTS(
            model="supertonic-3",
            model_dir=folder,
            auto_download=False,
            intra_op_num_threads=2,
            inter_op_num_threads=1,
        )
        styles = {
            name: model.get_voice_style(name)
            for name in ("M1", "M2", "M3", "M4", "M5", "F1", "F2", "F3", "F4", "F5")
        }
    elif engine_name == "piper":
        from piper import PiperVoice
        from piper.config import SynthesisConfig

        piper_models = LOCAL_VOICES / "piper" / "models"
        # Não carregar as três vozes antes da primeira fala: cada ONNX é
        # inicializado sob demanda e reutilizado pelo processo persistente.
        styles = dict.fromkeys(("cadu", "faber", "jeff"))
    else:
        os.environ["HF_HOME"] = str(LOCAL_VOICES / "chatterbox" / "hf_cache")
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["OMP_NUM_THREADS"] = "4"
        import torch
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS

        torch.set_num_threads(4)
        root = (
            LOCAL_VOICES
            / "chatterbox"
            / "hf_cache"
            / "hub"
            / "models--ResembleAI--chatterbox"
            / "snapshots"
        )
        candidates = (
            [
                p
                for p in root.iterdir()
                if (
                    p.is_dir()
                    and (p / "t3_mtl23ls_v3.safetensors").is_file()
                    and (p / "s3gen.pt").is_file()
                    and (p / "ve.pt").is_file()
                )
            ]
            if root.is_dir()
            else []
        )
        if not candidates:
            raise RuntimeError("Arquivos locais do Chatterbox V3 ausentes")
        # Chatterbox imprime mensagens na saída padrão durante a carga.
        # O stdout do worker é exclusivamente o protocolo JSON entre processos.
        with contextlib.redirect_stdout(sys.stderr):
            model = ChatterboxMultilingualTTS.from_local(candidates[0], "cpu", t3_model="v3")

    # Importações e pesos carregados antes do bloqueio; geração não deve usar internet.
    socket.socket.connect = deny_network
    socket.socket.connect_ex = deny_network
    socket.create_connection = deny_network
    socket.getaddrinfo = deny_network

    packet({"type": "ready"})
    while line := sys.stdin.buffer.readline(MAX_REQUEST + 1):
        identifier = None
        try:
            if len(line) > MAX_REQUEST:
                break
            request = json.loads(line)
            identifier = request.get("id")
            text, voice = request["text"], request["voice"]
            speed = float(request.get("speed", 1))
            volume = float(request.get("volume", 1))
            pitch = float(request.get("pitch", 0))
            if (
                not isinstance(text, str)
                or not 1 <= len(text) <= 900
                or not 0.5 <= speed <= 2
                or not 0 <= volume <= 2
                or not -5 <= pitch <= 5
                or (engine_name in ("supertonic3", "piper") and voice not in styles)
                or (engine_name == "chatterbox-v3" and voice != "v3_pt")
            ):
                raise ValueError("invalid_request")
            if engine_name == "supertonic3":
                # Preserva a prosódia natural do Supertonic, sem comprimir a
                # fala por vocoder de fase (que gerava som metálico).
                # O modelo articula até +25%; WSOLA faz somente o complemento.
                native_speed = min(speed, 1.25)
                audio, _ = model.synthesize(
                    text,
                    voice_style=styles[voice],
                    lang="pt",
                    total_steps=8,
                    speed=native_speed,
                )
                samples = np.asarray(audio, dtype="float32").ravel()
                if speed > native_speed:
                    samples = natural_wsola_speed(samples, speed / native_speed)
                if abs(pitch) >= 0.01:
                    import librosa

                    samples = librosa.effects.pitch_shift(
                        samples,
                        sr=model.sample_rate,
                        n_steps=pitch,
                    )
                data = make_wav(samples, model.sample_rate, volume)
            elif engine_name == "piper":
                if abs(pitch) > 0.01:
                    raise ValueError("Piper não suporta mudança de tom")
                if styles[voice] is None:
                    styles[voice] = PiperVoice.load(piper_models / f"pt_BR-{voice}-medium.onnx")
                settings = SynthesisConfig(length_scale=1.0 / speed)
                parts = list(styles[voice].synthesize(text, syn_config=settings))
                if not parts:
                    raise RuntimeError("Piper não produziu áudio")
                samples = np.concatenate(
                    [np.asarray(part.audio_float_array).ravel() for part in parts]
                )
                data = make_wav(samples, parts[0].sample_rate, volume)
            else:
                # Chatterbox ajusta o ritmo via pós-processamento, sem modificar o modelo.
                with contextlib.redirect_stdout(sys.stderr):
                    audio = model.generate(text, language_id="pt")
                samples = audio.squeeze().detach().cpu().numpy()
                if abs(speed - 1) >= 0.01 or abs(pitch) >= 0.01:
                    import librosa

                    if abs(speed - 1) >= 0.01:
                        samples = librosa.effects.time_stretch(samples, rate=speed)
                    if abs(pitch) >= 0.01:
                        samples = librosa.effects.pitch_shift(samples, sr=model.sr, n_steps=pitch)
                data = make_wav(samples, model.sr, volume)
            packet({"id": identifier, "audio": base64.b64encode(data).decode("ascii")})
        except Exception:
            packet({"id": identifier, "error": "synthesis_failed"})


if __name__ == "__main__":
    main()
