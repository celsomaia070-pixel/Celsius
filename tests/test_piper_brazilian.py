"""Regression tests for local pt-BR Piper voices in Celsius."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from core.tts import TTS_VOICE_PROFILES, TTSVoiceConfig, create_tts_provider, tts_profile_info
from core.extra_voice_tts import ExtraVoiceTTSProvider, engine_available
from core.web_api.settings_api import VoicePayload


def test_piper_ptbr_profiles_are_explicit_and_safe(tmp_path):
    profiles = {p.id: p for p in TTS_VOICE_PROFILES}
    assert "piper_br_cadu" in profiles and "piper_br_faber" in profiles
    for voice in ("cadu", "faber", "jeff"):
        p = profiles[f"piper_br_{voice}"]
        assert p.provider == "piper" and p.voice == voice and p.experimental is False
        assert (
            VoicePayload(provider="piper", profile=p.id, voice=voice, pitch="+0Hz").voice == voice
        )
        assert tts_profile_info(p, tmp_path)["available"] is False
        tts = create_tts_provider(TTSVoiceConfig(provider="piper", voice=voice, base_dir=tmp_path))
        assert isinstance(tts, ExtraVoiceTTSProvider)
    assert not engine_available(tmp_path, "piper")
    with pytest.raises(ValidationError):
        VoicePayload(provider="piper", profile="piper_br_cadu", voice="faber")
    with pytest.raises(ValidationError):
        VoicePayload(provider="piper", profile="piper_br_cadu", voice="cadu", pitch="+2st")


def test_piper_runtime_discovered_when_models_exist():
    root = Path(__file__).resolve().parents[1]
    if not (root / "voices" / "piper").is_dir():
        pytest.skip("Piper models not installed.")
    assert engine_available(root, "piper")
