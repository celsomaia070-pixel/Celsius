"""Regressões para Supertonic 3 e Chatterbox V3, sem baixar modelos nos testes."""

from __future__ import annotations

import asyncio
import io
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from core import tts
from core.extra_voice_tts import ExtraVoiceTTSProvider, STYLES, engine_available
from core.web_api.settings_api import VoicePayload


def fake_wav(rate):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x01\x00" * 300)
    return output.getvalue()


def test_profiles_all_visible_and_distinct():
    profiles = tts.available_tts_profiles()
    assert len([p for p in profiles if p.provider == "supertonic3"]) == 10
    assert len([p for p in profiles if p.provider == "chatterbox-v3"]) == 1
    assert len([p for p in profiles if p.provider == "kokoro-onnx"]) == 3
    assert len({p.id for p in profiles}) == len(profiles)
    assert {p.voice for p in tts.available_tts_profiles("supertonic3")} == set(STYLES)


def test_missing_models_are_not_marked_available(tmp_path):
    assert engine_available(tmp_path, "supertonic3") is False
    assert engine_available(tmp_path, "chatterbox-v3") is False


def test_new_voice_payload_only_accepts_defined_profile_and_voice():
    valid = VoicePayload(provider="supertonic3", profile="supertonic3_m2", voice="M2")
    assert valid.provider == "supertonic3"
    valid_chat = VoicePayload(provider="chatterbox-v3", profile="chatterbox_v3_pt", voice="v3_pt")
    assert valid_chat.voice == "v3_pt"
    with pytest.raises(ValidationError):
        VoicePayload(provider="supertonic3", profile="supertonic3_m2", voice="../../etc")
    with pytest.raises(ValidationError):
        VoicePayload(provider="chatterbox-v3", profile="chatterbox_v3_pt", voice="M1")


@pytest.mark.parametrize(
    "engine,voice,rate", [("supertonic3", "M3", 44100), ("chatterbox-v3", "v3_pt", 24000)]
)
async def test_engine_provider_returns_real_wav_header_and_fixes_name(
    engine, voice, rate, monkeypatch, tmp_path
):
    requests = []

    def synthesize(text, received_voice, *_args, **_kwargs):
        requests.append((text, received_voice))
        return fake_wav(rate)

    monkeypatch.setattr(
        "core.extra_voice_tts.get_extra_broker", lambda *_: SimpleNamespace(synthesize=synthesize)
    )
    config = tts.TTSVoiceConfig(provider=engine, voice=voice, base_dir=tmp_path)
    result = await ExtraVoiceTTSProvider(config).synthesize("Olá, sou o Celsius.")
    assert tts.audio_mime_type(result) == "audio/wav"
    assert requests == [("Olá, sou o Célsius.", voice)]


def test_factory_creates_both_local_engines_without_loading_models(tmp_path):
    for engine in ("supertonic3", "chatterbox-v3"):
        provider = tts.create_tts_provider(tts.TTSVoiceConfig(provider=engine, base_dir=tmp_path))
        assert isinstance(provider, ExtraVoiceTTSProvider)


async def test_cancelled_preview_skips_broker(monkeypatch, tmp_path):
    monkeypatch.setattr(
        "core.extra_voice_tts.get_extra_broker",
        lambda *_: pytest.fail("cancelled synthesis must not start"),
    )
    provider = ExtraVoiceTTSProvider(
        tts.TTSVoiceConfig(provider="supertonic3", voice="M1", base_dir=tmp_path)
    )
    provider.cancel()
    with pytest.raises(RuntimeError, match="cancelada"):
        await provider.synthesize("Teste")


def test_local_pitch_units_and_validation():
    from core.extra_voice_tts import parse_pitch_semitones

    assert parse_pitch_semitones("+0Hz") == 0
    assert parse_pitch_semitones("-3st") == -3
    assert parse_pitch_semitones("+2st") == 2
    assert parse_pitch_semitones("+20Hz") > 0
    for invalid in ("+10st", "-1000Hz", "muito", "NaNst", "+1;rm"):
        with pytest.raises(ValueError):
            parse_pitch_semitones(invalid)
    good = VoicePayload(
        provider="supertonic3",
        profile="supertonic3_m3",
        voice="M3",
        rate="+25%",
        pitch="-2st",
        volume="-30%",
    )
    assert (good.rate, good.pitch, good.volume) == ("+25%", "-2st", "-30%")
    with pytest.raises(ValidationError):
        VoicePayload(provider="supertonic3", profile="supertonic3_m3", voice="M3", pitch="+10st")


async def test_extra_engine_transmits_all_three_voice_adjustments(monkeypatch, tmp_path):
    captured = []

    def synthesize(text, voice, speed, volume, cancelled, **kwargs):
        captured.append((text, voice, speed, volume, kwargs["pitch"]))
        return fake_wav(44100)

    monkeypatch.setattr(
        "core.extra_voice_tts.get_extra_broker", lambda *_: SimpleNamespace(synthesize=synthesize)
    )
    config = tts.TTSVoiceConfig(
        provider="supertonic3",
        voice="M3",
        rate="+30%",
        pitch="+2st",
        volume="-40%",
        base_dir=tmp_path,
    )
    result = await ExtraVoiceTTSProvider(config).synthesize("Eu sou o Celsius.")
    assert result.startswith(b"RIFF")
    assert captured == [
        ("Eu sou o Célsius.", "M3", pytest.approx(1.3), pytest.approx(0.6), pytest.approx(2.0))
    ]
