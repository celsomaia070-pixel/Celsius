"""Integração HTTP com áudio sintético: perfis, prévia e persistência da escolha."""

import asyncio
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from fastapi import HTTPException

from core.settings import Settings
from core.web_api import EventHub, create_app
from core.web_api.features import SpeechRequest, synthesize_voice
from tests.test_kokoro_tts import wav_bytes


@pytest.fixture
def voice_client(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "voice-test-pairing"
    app = create_app(settings=settings, event_hub=EventHub())
    with TestClient(app) as client:
        client.get("/app", headers={"Authorization": "Bearer voice-test-pairing"})
        result = client.post(
            "/api/v1/auth/register",
            json={
                "email": "voice@example.test",
                "password": "Ficticia-12345!",
            },
        )
        assert result.status_code == 201
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "voice@example.test", "password": "Ficticia-12345!"},
            ).status_code
            == 200
        )
        yield client, app, settings


def test_saved_kokoro_and_return_to_edge_keep_real_provider(voice_client, monkeypatch):
    client, _, settings = voice_client
    captured = []

    def factory(config):
        captured.append(config)
        data = wav_bytes() if config.provider == "kokoro-onnx" else b"fake-mp3"
        return SimpleNamespace(synthesize=lambda text: asyncio.sleep(0, result=data))

    monkeypatch.setattr("core.tts.create_tts_provider", factory)
    payload = client.get("/api/v1/settings").json()
    for profile, provider, voice in [
        ("kokoro_pm_alex", "kokoro-onnx", "pm_alex"),
        ("natural_male_br", "edge-tts", "pt-BR-AntonioNeural"),
    ]:
        payload["voice"].update(profile=profile, provider=provider, voice=voice)
        assert client.put("/api/v1/settings", json=payload).status_code == 200
        response = client.post("/api/v1/voice/synthesize", json={"text": "Teste fictício"})
        assert response.status_code == 200
        assert response.headers["content-type"] == (
            "audio/wav" if provider == "kokoro-onnx" else "audio/mpeg"
        )
        assert settings.voice.provider == provider
    assert [config.provider for config in captured] == ["kokoro-onnx", "edge-tts"]


def test_preview_is_allowlisted_and_does_not_change_saved_voice(voice_client, monkeypatch):
    client, _, settings = voice_client
    captured = []

    def factory(config):
        captured.append(config)
        return SimpleNamespace(synthesize=lambda text: asyncio.sleep(0, result=wav_bytes()))

    monkeypatch.setattr("core.web_api.features.create_tts_provider", factory)
    response = client.post(
        "/api/v1/voice/synthesize", json={"text": "Prévia", "profile": "kokoro_pf_dora"}
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "audio/wav"
    assert response.headers["x-celsius-external-service"] == "false"
    assert captured[0].voice == "pf_dora"
    assert settings.voice.provider == "edge-tts"
    assert (
        client.post(
            "/api/v1/voice/synthesize", json={"text": "Teste", "profile": "../../external"}
        ).status_code
        == 422
    )


def test_missing_local_runtime_is_honestly_reported(voice_client):
    client, _, settings = voice_client
    settings.voice.provider = "kokoro-onnx"
    data = client.get("/api/v1/voice").json()
    assert data["available"] is False
    assert data["requires_internet"] is False
    profiles = client.get("/api/v1/voice/profiles").json()["profiles"]
    assert all(not p["available"] for p in profiles if p["provider"] == "kokoro-onnx")


async def test_disconnect_cancels_only_this_synthesis():
    started, cancelled = asyncio.Event(), asyncio.Event()

    async def synthesize(_text):
        started.set()
        try:
            await asyncio.Event().wait()
        finally:
            cancelled.set()

    async def receive():
        await started.wait()
        return {"type": "http.disconnect"}

    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=SimpleNamespace(voice=SimpleNamespace(provider="kokoro-onnx")),
                tts_provider=SimpleNamespace(synthesize=synthesize),
            )
        ),
        receive=receive,
    )
    with pytest.raises(HTTPException) as error:
        await asyncio.wait_for(synthesize_voice(SpeechRequest(text="Prévia"), request), 1)
    assert error.value.status_code == 499
    assert cancelled.is_set()
