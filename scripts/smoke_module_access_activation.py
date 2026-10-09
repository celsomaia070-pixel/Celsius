"""Valida a flag instalada via HTTP autenticado com dados sintéticos."""

from __future__ import annotations

import gc
import json
import secrets
import tempfile
import time
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch


def run() -> dict:
    from fastapi.testclient import TestClient
    from pypdf import PdfReader

    from core.agenda import AgendaService
    from core.business_records import BusinessRecordService
    from core.chat_service import ChatCoordinator
    from core.documents import DocumentLibraryService
    from core.file_security import validate_path
    from core.inventory import get_inventory_service
    from core.json_persistence import atomic_write_json
    from core.memory import MemoryService
    from core.settings import Settings
    from core.web_api.app import create_app
    from core.web_api.events import EventHub

    root = Path(__file__).resolve().parents[1]
    config = validate_path(root / ".env")

    def forbidden(*args, **kwargs):
        raise AssertionError("This smoke check must not load a model")

    with (
        tempfile.TemporaryDirectory(prefix="celsius-activation-") as folder,
        ExitStack() as cleanup,
    ):
        scratch = Path(folder)
        settings = Settings(
            _env_file=config,
            base_dir=scratch,
            data_dir=scratch / "data",
            logs_dir=scratch / "logs",
            inventory_file=scratch / "inventory.json",
            memorias_file=scratch / "memories.json",
            chats_file=scratch / "chats.json",
        )
        assert settings.agent.explicit_module_access, "The installed rollout flag is not active"
        settings.modules.set_enabled(["chat", "settings"])
        settings.memory.auto_extract_facts = False
        settings.decision.enabled = False
        settings.telemetry.enabled = False
        settings.mobile.enabled = False
        settings.security.allowed_file_roots = [str(scratch)]
        hub = EventHub()
        with patch("core.settings._settings", settings):
            cleanup.callback(gc.collect)
            from datetime import datetime, timedelta

            records = BusinessRecordService(data_file=scratch / "business_records.json")
            appointment = records.save_record(
                "agenda",
                "Compromisso de teste distante",
                {
                    "data_hora": (datetime.now() + timedelta(days=400)).strftime("%d/%m/%Y %H:%M"),
                    "status": "Confirmado",
                    "responsavel": "Pessoa de teste",
                    "local": "Local de teste",
                },
            )
            cleanup.enter_context(
                patch("core.agenda.get_agenda_service", return_value=AgendaService(records))
            )
            atomic_write_json(
                settings.memorias_file,
                [{"texto": "O Celsius faz parte da incubadora Tech Unimar."}],
            )
            memories = MemoryService(settings)
            cleanup.enter_context(patch("core.memory.get_memory_service", return_value=memories))
            cleanup.enter_context(
                patch("core.memory.create_sentence_transformer", side_effect=forbidden)
            )
            records.save_record(
                "knowledge",
                "Matemática discreta",
                {"nome_arquivo": "matematica_discreta.pdf", "status": "Pendente"},
            )
            documents = DocumentLibraryService(settings=settings, record_service=records)
            cleanup.callback(documents.shutdown)
            cleanup.enter_context(
                patch("core.documents.get_document_library_service", return_value=documents)
            )
            cleanup.enter_context(
                patch("ai.rag.create_sentence_transformer", side_effect=forbidden)
            )
            get_inventory_service().adicionar_item("Item de teste", "Teste", 7, 2, 20)
            chat = ChatCoordinator(
                settings=settings,
                event_hub=hub,
                ensure_model_ready=forbidden,
                image_responder=forbidden,
            )
            cleanup.callback(chat._executor.shutdown, wait=True, cancel_futures=True)
            cleanup.callback(chat.shutdown)
            app = create_app(settings=settings, chat_coordinator=chat, event_hub=hub)
            cleanup.callback(app.state.whatsapp_service.db.close)
            password = secrets.token_urlsafe(24)
            user = app.state.user_service.register("smoke@example.invalid", password)
            app.state.user_service.update_sidebar_preferences(
                user.id, {"enabled": ["chat", "settings"]}
            )
            token = app.state.user_service.authenticate(user.email, password).access_token

            with TestClient(app) as client:
                assert client.get("/api/v1/health").status_code == 200
                assert client.get("/api/v1/chat/access-modules").status_code == 401
                client.headers["Authorization"] = f"Bearer {token}"
                catalog = client.get("/api/v1/chat/access-modules").json()
                assert catalog["enabled"] and "inventory" in {i["id"] for i in catalog["items"]}

                def submit(message, *, conversation_id="", access_modules=()):
                    response = client.post(
                        "/api/v1/chat/messages",
                        json={
                            "message": message,
                            "conversation_id": conversation_id,
                            "access_modules": list(access_modules),
                            "work_mode": True,
                        },
                    )
                    assert response.status_code == 202, response.status_code
                    job = response.json()["job"]
                    deadline = time.monotonic() + 15
                    while job["status"] not in {"completed", "failed", "cancelled"}:
                        assert time.monotonic() < deadline, "Synthetic request timed out"
                        time.sleep(0.02)
                        job = client.get(f"/api/v1/chat/jobs/{job['id']}").json()["job"]
                    future = chat._jobs[job["id"]].future
                    if future is not None:
                        future.result(timeout=5)
                    job = chat.get_job(job["id"])
                    assert job["status"] == "completed", job["status"]
                    assert job["timings"]["model_state"] == "not_used"
                    return job

                for phrase in ("quem é voce?", "TAREFA: olá me diga as suas capacidades"):
                    assert submit(phrase)["response"]
                started = time.perf_counter()
                project_denial = submit("o projeto celsius faz parte da incubadora do TecUnimar?")
                project_denial_ms = round((time.perf_counter() - started) * 1000, 3)
                assert "Sem permissão para acessar MEMÓRIAS" in project_denial["response"]
                assert not project_denial["access_modules"]
                denied = submit("Olá, consulte meu estoque")
                assert "Sem permissão" in denied["response"]
                prefix = submit("acesse ESTOQUE e gere um relatório de estoque em PDF")
                rejected_selection = client.post(
                    "/api/v1/chat/messages",
                    json={"message": "consulte meu estoque", "access_modules": ["inventory"]},
                )
                assert rejected_selection.status_code == 400
                for job in (prefix,):
                    assert job["access_modules"] == ["inventory"]
                    assert len(job["attachments"]) == 1
                    output = chat.outputs.get(job["attachments"][0]["id"])
                    content = "\n".join(
                        p.extract_text() or "" for p in PdfReader(output.path).pages
                    )
                    assert "Item de teste: 7 unidades" in content
                    download = client.get(f"/api/v1/chat/attachments/{output.id}")
                    assert download.status_code == 200 and download.content.startswith(b"%PDF")
                followup = submit("consulte meu estoque", conversation_id=prefix["conversation_id"])
                assert "Sem permissão" in followup["response"]
                agenda_samples = []
                for phrase in (
                    "Acesse a agenda e traga todos os meus compromissos.",
                    "Acesse, agenda e verifique todos os compromissos listados.",
                    "Acesse, agenda e veja todos os compromissos cadastrados.",
                ):
                    started = time.perf_counter()
                    agenda_job = submit(phrase)
                    agenda_samples.append(
                        {
                            "request": phrase,
                            "http_completion_ms": round((time.perf_counter() - started) * 1000, 3),
                            "timings": agenda_job["timings"],
                        }
                    )
                    assert "Compromisso de teste distante" in agenda_job["response"]
                    assert appointment.id not in agenda_job["response"]
                    assert "AUTORIZAR" not in agenda_job["response"]
                blocked_agenda = submit(
                    "Traga todos os meus compromissos.",
                    conversation_id=agenda_job["conversation_id"],
                )
                assert "Sem permissão" in blocked_agenda["response"]
                local_source_samples = {}
                for source, phrase, expected in (
                    (
                        "memory",
                        "Acesse Memórias e verifique se o Celsius faz parte da incubadora do Tech Unimar.",
                        "O Celsius faz parte da incubadora Tech Unimar.",
                    ),
                    (
                        "knowledge",
                        "Acesse documentos e verifique quais documentos estão anexados nesse módulo.",
                        "Matemática discreta",
                    ),
                ):
                    samples = []
                    for _ in range(3):
                        started = time.perf_counter()
                        local_job = submit(phrase)
                        samples.append(
                            {
                                "http_completion_ms": round(
                                    (time.perf_counter() - started) * 1000, 3
                                ),
                                "timings": local_job["timings"],
                            }
                        )
                        assert local_job["access_modules"] == [source]
                        assert expected in local_job["response"]
                        assert "AUTORIZAR" not in local_job["response"]
                    local_source_samples[source] = samples
                denied_again = submit(
                    "o projeto celsius faz parte da incubadora do TecUnimar?",
                    conversation_id=local_job["conversation_id"],
                )
                assert "Sem permissão para acessar MEMÓRIAS" in denied_again["response"]
    return {
        "policy_from_installed_dotenv": True,
        "authenticated_http": True,
        "unauthenticated_denied": True,
        "fast_identity_and_capabilities": True,
        "inventory_denial": True,
        "private_project_facts_denied_without_source": True,
        "project_denial_http_ms": project_denial_ms,
        "prefix_pdf_download_verified_with_neutral_sidebar": True,
        "selection_without_prefix_rejected": True,
        "next_message_does_not_inherit_access": True,
        "agenda_all_records_without_confirmation_or_internal_ids": True,
        "agenda_samples": agenda_samples,
        "local_source_queries_without_model_or_embeddings": True,
        "local_source_samples": local_source_samples,
        "scope": "real HTTP contracts and local tools; synthetic stores; no model or live transport",
    }


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False, indent=2))
