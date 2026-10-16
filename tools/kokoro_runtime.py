"""Processo de voz isolado: entrada JSON por stdin e saída WAV em base64 por stdout."""

from __future__ import annotations

import argparse
import base64
import io
import json
import socket
import sys
import types
import wave
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--voices", type=Path, required=True)
    parser.add_argument("--threads", type=int, choices=(1, 2, 4), default=2)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    # Não inicializa o aplicativo nem lê seus dados no processo de voz.
    package = types.ModuleType("core")
    package.__path__ = [str(root / "core")]
    sys.modules["core"] = package
    from core.file_security import validate_managed_path

    model = validate_managed_path(args.model, data_root=root / "voices/kokoro")
    voices = validate_managed_path(args.voices, data_root=root / "voices/kokoro")
    import numpy as np
    import onnxruntime as rt
    from kokoro_onnx import Kokoro

    rt.disable_telemetry_events()

    def deny_network(*_args, **_kwargs):
        raise RuntimeError("Rede desabilitada no processo de voz local.")

    socket.socket.connect = deny_network
    socket.socket.connect_ex = deny_network
    socket.socket.sendto = deny_network
    socket.create_connection = deny_network
    socket.getaddrinfo = deny_network
    options = rt.SessionOptions()
    options.intra_op_num_threads = args.threads
    options.inter_op_num_threads = 1
    options.execution_mode = rt.ExecutionMode.ORT_SEQUENTIAL
    session = rt.InferenceSession(
        str(model), sess_options=options, providers=["CPUExecutionProvider"]
    )
    engine = Kokoro.from_session(session, str(voices))

    def send(packet):
        sys.stdout.buffer.write((json.dumps(packet, ensure_ascii=True) + "\n").encode("ascii"))
        sys.stdout.buffer.flush()

    send({"type": "ready"})
    while line := sys.stdin.buffer.readline(16385):
        identifier = None
        try:
            if len(line) > 16384:
                break
            request = json.loads(line)
            identifier = request.get("id")
            text, voice = request["text"], request["voice"]
            speed, volume = float(request["speed"]), float(request["volume"])
            if (
                not isinstance(text, str)
                or not 1 <= len(text) <= 1200
                or voice not in ("pf_dora", "pm_alex", "pm_santa")
                or not 0.5 <= speed <= 2
                or not 0 <= volume <= 2
            ):
                raise ValueError("invalid request")
            audio, rate = engine.create(text, voice=voice, speed=speed, lang="pt-br")
            audio = np.asarray(audio).ravel()
            if not len(audio) or not np.isfinite(audio).all() or len(audio) > 24000 * 100:
                raise ValueError("invalid audio")
            output = io.BytesIO()
            with wave.open(output, "wb") as wav:
                wav.setnchannels(1)
                wav.setsampwidth(2)
                wav.setframerate(rate)
                wav.writeframes((np.clip(audio * volume, -1, 1) * 32767).astype("<i2").tobytes())
            send({"id": identifier, "audio": base64.b64encode(output.getvalue()).decode("ascii")})
        except Exception:
            # Erros nunca devolvem o texto, fonemas ou conteúdo do pedido.
            send({"id": identifier, "error": "synthesis_failed"})


if __name__ == "__main__":
    main()
