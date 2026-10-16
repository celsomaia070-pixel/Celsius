"""Seletor LLM: somente arquivos GGUF locais, inclusive downloads futuros."""

from __future__ import annotations

from fastapi.testclient import TestClient

from core.config import get_model_by_id
from core.settings import Settings
from core.web_api import EventHub, create_app


def _app(tmp_path, monkeypatch):
    # Não acessar os modelos reais do desenvolvedor durante testes.
    local = tmp_path / "resources"
    local.mkdir()
    monkeypatch.setattr(
        Settings, "bundled_resources_dir", property(lambda self: tmp_path / "bundle")
    )
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=local,
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "llm-local-test"
    return create_app(settings=settings, event_hub=EventHub()), local


def _get_models(client):
    response = client.get("/api/v1/models", headers={"Authorization": "Bearer llm-local-test"})
    assert response.status_code == 200
    return {item["id"]: item for item in response.json()["items"]}


def test_only_local_models_and_new_downloads_appear_without_restart(tmp_path, monkeypatch):
    app, folder = _app(tmp_path, monkeypatch)
    qwen = get_model_by_id("qwen3-8b-q4km")
    another = get_model_by_id("deepseek-r1-distill-qwen-7b-q4km")

    with TestClient(app) as client:
        assert _get_models(client) == {}, "Um catálogo sem arquivos não deve aparecer no seletor"

        (folder / qwen.filename).write_bytes(b"gguf-file-test")
        models = _get_models(client)
        assert list(models) == [qwen.id]
        assert models[qwen.id]["ready"] is True

        (folder / "meu-modelo-personalizado.gguf").write_bytes(b"gguf-file-test")
        models = _get_models(client)
        assert "meu-modelo-personalizado" in models
        assert models["meu-modelo-personalizado"]["ready"] is True

        (folder / another.filename).write_bytes(b"gguf-file-test")
        (folder / "parcial.gguf.part").write_bytes(b"incomplete")
        (folder / "mmproj-nao-e-llm.gguf").write_bytes(b"projector")
        models = _get_models(client)
        assert qwen.id in models and another.id in models
        assert "parcial.gguf.part" not in models
        assert not any(item["name"].casefold().startswith("mmproj") for item in models.values())

        (folder / qwen.filename).unlink()
        assert qwen.id not in _get_models(client)


def test_multimodal_download_without_projector_is_not_ready(tmp_path, monkeypatch):
    app, folder = _app(tmp_path, monkeypatch)
    vision = get_model_by_id("qwen2.5-vl-7b-q4km")
    assert vision and vision.has_mmproj
    (folder / vision.filename).write_bytes(b"gguf-file-test")
    with TestClient(app) as client:
        models = _get_models(client)
        assert models[vision.id]["installed"] is True
        assert models[vision.id]["ready"] is False
        (folder / vision.mmproj_file).write_bytes(b"projector-file-test")
        assert _get_models(client)[vision.id]["ready"] is True
