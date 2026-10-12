"""E5.4: revision of manual memories with real SQLite and synthetic user facts."""

import pytest
from fastapi.testclient import TestClient

from core.memory import MemoryService, ORIGEM_CONVERSA
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import EventHub, create_app


@pytest.fixture
def service(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        memorias_file=tmp_path / "memorias.json",
    )
    settings.mobile.pairing_token = "memory-review-test-token"

    class DummyEmbedding:
        def encode(self, values):
            return [[0.5, 0.5] for _ in values]

    monkeypatch.setattr(MemoryService, "_model_instance", property(lambda self: DummyEmbedding()))
    return MemoryService(settings)


def test_correction_is_persistent_and_does_not_change_neighbor(service):
    first = service.add("A cor do projeto Aurora e azul.")
    second = service.add("Prefiro suco de uva.")
    assert first["id"] != second["id"]
    changed = service.correct_memory(
        first["id"], "A cor do projeto Aurora e azul.", "A cor do projeto Aurora e verde."
    )
    assert changed["id"] == first["id"]
    assert changed["texto"] == "A cor do projeto Aurora e verde."
    assert [m["texto"] for m in MemoryService(service.settings).get_all()] == [
        "A cor do projeto Aurora e verde.",
        "Prefiro suco de uva.",
    ]
    assert service.search("Aurora") == ["A cor do projeto Aurora e verde."]


def test_stale_correction_cannot_overwrite_or_delete_new_value(service):
    first = service.add("Minha cidade e Marilia.")
    second = MemoryService(service.settings)
    second.correct_memory(first["id"], first["texto"], "Minha cidade e Campinas.")
    with pytest.raises(ValueError, match="Atualize a lista"):
        service.correct_memory(first["id"], first["texto"], "Minha cidade e Santos.")
    with pytest.raises(ValueError, match="Atualize a lista"):
        service.delete_memory(first["id"], first["texto"])
    assert [m["texto"] for m in service.get_all()] == ["Minha cidade e Campinas."]


def test_delete_only_selected_manual_memory(service):
    first = service.add("Gosto de leitura.")
    second = service.add("Gosto de pedalar.")
    assert service.delete_memory(first["id"], first["texto"]) is True
    assert service.get_all_texts() == [second["texto"]]
    with pytest.raises(ValueError):
        service.delete_memory(first["id"], first["texto"])


def test_auto_memory_is_not_reviewable_by_manual_operations(service):
    auto = service.add_unique(
        "Fato automaticamente extraido da conversa",
        origem=ORIGEM_CONVERSA,
        conversation_id="synthetic-conversation",
    )
    assert auto is not None
    with pytest.raises(PermissionError, match="automaticas"):
        service.correct_memory(auto["id"], auto["texto"], "Novo valor inventado")
    with pytest.raises(PermissionError, match="automaticas"):
        service.delete_memory(auto["id"], auto["texto"])
    assert service.get_all()[0]["texto"] == auto["texto"]


def test_viewer_cannot_change_memories(service):
    record = service.add("Dados originais.")
    with bind_principal(Principal(id="local", role="viewer")):
        with pytest.raises(PermissionError):
            service.correct_memory(record["id"], record["texto"], "Dados alterados.")
        with pytest.raises(PermissionError):
            service.delete_memory(record["id"], record["texto"])
    assert service.get_all()[0]["texto"] == "Dados originais."


def test_reject_blank_duplicate_and_incorrect_id_without_mutation(service):
    record = service.add("Prefiro agua.")
    duplicate = service.add("Prefiro cafe.")
    with pytest.raises(ValueError, match="ja existe"):
        service.correct_memory(record["id"], record["texto"], duplicate["texto"])
    with pytest.raises(ValueError):
        service.correct_memory(record["id"], record["texto"], " ")
    with pytest.raises(ValueError):
        service.correct_memory(-1, record["texto"], "Nova preferencia")
    assert len(service.get_all()) == 2


def test_api_update_delete_and_conflict_with_local_fake_data(service):
    headers = {"Authorization": "Bearer memory-review-test-token"}
    app = create_app(settings=service.settings, event_hub=EventHub(), memory_service=service)
    with TestClient(app) as client:
        new = client.post("/api/v1/memories", headers=headers, json={"text": "Eu gosto de macas."})
        assert new.status_code == 201, new.text
        mid = new.json()["memory"]["id"]
        assert type(mid) is int
        corrected = client.patch(
            f"/api/v1/memories/{mid}",
            headers=headers,
            json={"expected_text": "Eu gosto de macas.", "text": "Eu gosto de peras."},
        )
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["memory"]["text"] == "Eu gosto de peras."
        stale = client.patch(
            f"/api/v1/memories/{mid}",
            headers=headers,
            json={"expected_text": "Eu gosto de macas.", "text": "Eu gosto de laranjas."},
        )
        assert stale.status_code == 409
        bad = client.patch(
            f"/api/v1/memories/{mid}",
            headers=headers,
            json={"expected_text": "Eu gosto de peras.", "text": " "},
        )
        assert bad.status_code == 409
        deleted = client.request(
            "DELETE",
            f"/api/v1/memories/{mid}",
            headers=headers,
            json={"expected_text": "Eu gosto de peras."},
        )
        assert deleted.status_code == 200, deleted.text
        assert client.get("/api/v1/memories", headers=headers).json()["items"] == []
        assert (
            client.request(
                "DELETE",
                f"/api/v1/memories/{mid}",
                headers=headers,
                json={"expected_text": "Eu gosto de peras."},
            ).status_code
            == 409
        )
