"""Cobertura da fala em trechos: não cortar palavras e preservar terminações WAV."""

from __future__ import annotations
import io
import math
import struct
import wave

import pytest
from core.tts import split_tts_fast_start, naturalize_tts_text
from core.extra_voice_tts import ExtraVoiceProcess


@pytest.mark.parametrize(
    "text,first,following",
    [
        ("Celsius demonstra a importância da inteligência artificial nas empresas. " * 4, 37, 53),
        ("Eu vou apresentar uma palavra extraordinariamentecompridíssimaaoextremo hoje.", 20, 22),
        ("Precisamos conversar sobre estoques orçamentos relacionamentos e oportunidades.", 21, 28),
        ("Bom dia. A reunião está confirmada. Até logo!", 16, 33),
    ],
)
def test_chunks_preserve_complete_words(text, first, following):
    segments = split_tts_fast_start(text, first_limit=first, followup_limit=following)
    assert segments
    assert " ".join(segments) == naturalize_tts_text(text)
    assert all(segment for segment in segments)
    assert all(not segment.startswith(" ") and not segment.endswith(" ") for segment in segments)


def test_extra_engine_keeps_warm_longer_without_affecting_kokoro(tmp_path):
    from core.kokoro_tts import KokoroProcess

    assert KokoroProcess(tmp_path).idle_seconds == 120
    assert ExtraVoiceProcess(tmp_path, "supertonic3").idle_seconds == 900
    assert ExtraVoiceProcess(tmp_path, "piper").idle_seconds == 900
    assert ExtraVoiceProcess(tmp_path, "chatterbox-v3").idle_seconds == 300


def test_worker_wav_has_safe_head_tail_and_no_double_volume():
    from importlib.util import spec_from_file_location, module_from_spec
    from pathlib import Path
    import numpy as np

    worker = Path(__file__).resolve().parents[1] / "tools" / "extra_voice_runtime.py"
    spec = spec_from_file_location("celsius_voice_runtime_test", worker)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    rate = 44100
    samples = np.ones(rate // 2, dtype="float32") * 0.3
    data = module.make_wav(samples, rate, 1)
    with wave.open(io.BytesIO(data), "rb") as wav:
        assert wav.getframerate() == rate
        values = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        assert values[0] == 0 and values[-1] == 0
        assert np.max(np.abs(values)) >= 9000
        assert abs(len(values) / rate - (0.5 + 0.055 + 0.18)) < 0.003
    low = module.make_wav(samples, rate, 0.5)
    with wave.open(io.BytesIO(low), "rb") as wav:
        lowvals = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
    assert 0.47 < np.max(np.abs(lowvals)) / np.max(np.abs(values)) < 0.53
