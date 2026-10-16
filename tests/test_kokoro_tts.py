"""Contratos locais, concorrência e cancelamento; sem carregar modelos reais."""

import asyncio
import io
import threading
import wave
from types import SimpleNamespace

import pytest

from core import tts
from core.kokoro_tts import KokoroProcess, KokoroTTSProvider, _kokoro_portuguese_pronunciation
from core.settings import VoiceSettings


def test_celsius_name_has_portuguese_stress_only_as_a_whole_word():
    original = "Celsius, celsius e CELSIUS; CelsiusPro e meuCelsius."
    assert _kokoro_portuguese_pronunciation(original) == (
        "Célsius, Célsius e Célsius; CelsiusPro e meuCelsius."
    )


async def test_kokoro_pronounces_name_without_changing_visible_text(monkeypatch, tmp_path):
    spoken = []

    def fake_synthesis(text, *_args):
        spoken.append(text)
        return wav_bytes()

    monkeypatch.setattr(
        "core.kokoro_tts.get_broker", lambda *_args: SimpleNamespace(synthesize=fake_synthesis)
    )
    provider = KokoroTTSProvider(tts.TTSVoiceConfig(provider="kokoro", base_dir=tmp_path))
    original = "Olá, sou o Celsius!"
    assert (await provider.synthesize(original)).startswith(b"RIFF")
    assert spoken == ["Olá, sou o Célsius!"]
    assert original == "Olá, sou o Celsius!"


def wav_bytes(rate=24000):
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x01\x00" * 240)
    return output.getvalue()


def test_factory_is_lazy_and_local_profiles_are_distinct(tmp_path, monkeypatch):
    monkeypatch.setattr("subprocess.Popen", lambda *_a, **_k: pytest.fail("Carga antecipada"))
    provider = tts.create_tts_provider(tts.TTSVoiceConfig(provider="kokoro", base_dir=tmp_path))
    assert isinstance(provider, KokoroTTSProvider)
    profiles = tts.available_tts_profiles("kokoro")
    assert {p.voice for p in profiles} == {"pf_dora", "pm_alex", "pm_santa"}
    assert all(not tts.tts_profile_info(p, tmp_path)["available"] for p in profiles)


def test_audio_contract_distinguishes_wave_and_legacy_mp3():
    assert tts.audio_mime_type(wav_bytes()) == "audio/wav"
    assert tts.audio_mime_type(b"mp3-fixture") == "audio/mpeg"


def test_queue_has_a_hard_limit_and_never_starts_an_extra_process(tmp_path):
    broker = KokoroProcess(tmp_path)
    for _ in range(3):
        assert broker.slots.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError, match="ocupada"):
            broker.synthesize("Teste", "pm_alex", 1, 1, threading.Event())
        assert broker.process is None
    finally:
        for _ in range(3):
            broker.slots.release()
        broker.close()


def test_cancel_while_waiting_releases_admission_slot(tmp_path):
    broker = KokoroProcess(tmp_path)
    cancelled = threading.Event()
    cancelled.set()
    with pytest.raises(RuntimeError, match="interrompida"):
        broker.synthesize("Teste", "pm_alex", 1, 1, cancelled)
    assert all(broker.slots.acquire(blocking=False) for _ in range(3))
    for _ in range(3):
        broker.slots.release()
    broker.close()


def test_timeout_waiting_for_lock_does_not_kill_another_request(tmp_path, monkeypatch):
    broker = KokoroProcess(tmp_path)
    monkeypatch.setattr(broker, "_stop", lambda: pytest.fail("Cancelou outra requisição"))
    broker.lock.acquire()
    try:
        with pytest.raises(TimeoutError):
            broker.synthesize("Teste", "pm_alex", 1, 1, threading.Event(), timeout=0.001)
    finally:
        broker.lock.release()


async def test_async_cancel_reaches_native_worker_without_waiting(monkeypatch, tmp_path):
    started, stopped = threading.Event(), threading.Event()

    def fake_synthesis(_text, _voice, _speed, _volume, cancelled):
        started.set()
        assert cancelled.wait(2), "O cancelamento não chegou ao cliente do processo"
        stopped.set()
        return wav_bytes()

    monkeypatch.setattr(
        "core.kokoro_tts.get_broker", lambda *_a: SimpleNamespace(synthesize=fake_synthesis)
    )
    provider = KokoroTTSProvider(tts.TTSVoiceConfig(provider="kokoro", base_dir=tmp_path))
    task = asyncio.create_task(provider.synthesize("Uma frase para testar a interrupção."))
    assert await asyncio.to_thread(started.wait, 1)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await asyncio.to_thread(stopped.wait, 1)


async def test_provider_rejects_wrong_wave_format(monkeypatch, tmp_path):
    broker = SimpleNamespace(synthesize=lambda *_args: wav_bytes(rate=16000))
    monkeypatch.setattr("core.kokoro_tts.get_broker", lambda *_a: broker)
    provider = KokoroTTSProvider(tts.TTSVoiceConfig(provider="kokoro", base_dir=tmp_path))
    with pytest.raises(RuntimeError, match="Formato inesperado"):
        await provider.synthesize("Teste de formato de áudio.")


async def test_native_stop_before_synthesis_prevents_model_start(monkeypatch, tmp_path):
    monkeypatch.setattr("core.kokoro_tts.get_broker", lambda *_a: pytest.fail("Voz já cancelada"))
    provider = KokoroTTSProvider(tts.TTSVoiceConfig(provider="kokoro", base_dir=tmp_path))
    provider.cancel()
    with pytest.raises(RuntimeError, match="interrompida"):
        await provider.synthesize("Esta fala não deve começar.")


async def test_saved_voice_changes_apply_without_restart(monkeypatch, tmp_path):
    captured = []

    def factory(config):
        captured.append(config)
        return SimpleNamespace(
            synthesize=lambda text: asyncio.sleep(0, result=config.voice.encode())
        )

    monkeypatch.setattr(tts, "create_tts_provider", factory)
    settings = SimpleNamespace(base_dir=tmp_path, voice=VoiceSettings())
    provider = tts.ConfiguredTTSProvider(settings)
    assert await provider.synthesize("Teste") == b"pt-BR-AntonioNeural"
    settings.voice.provider, settings.voice.voice = "kokoro-onnx", "pm_alex"
    assert await provider.synthesize("Teste") == b"pm_alex"
    assert [c.provider for c in captured] == ["edge-tts", "kokoro-onnx"]
