"""Slow document persistence must not stop unrelated authenticated HTTP requests."""

import asyncio
import json
import threading
import time

import httpx

from core.resource_access import current_principal
from core.settings import Settings
from core.web_api import create_app


class GatedDocumentService:
    def __init__(self):
        self.event_hub = None
        self.entered = threading.Event()
        self.release = threading.Event()
        self.owner = None

    def max_bytes_for(self, _filename):
        return 1024

    def submit_upload(self, filename, content, **metadata):
        self.owner = current_principal().id
        self.entered.set()
        assert self.release.wait(3), "Upload gate did not release"
        assert filename == "documento.txt" and content == b"DADO_FICTICIO"
        assert metadata["title"] == "Título fictício"
        return {"id": "synthetic-job", "status": "queued"}, {"id": "synthetic-document"}

    def shutdown(self):
        self.release.set()


async def test_upload_keeps_http_loop_free_and_preserves_authenticated_owner(tmp_path):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.modules.set_enabled([*settings.modules.enabled, "knowledge"])
    settings.features.memory = False
    service = GatedDocumentService()
    app = create_app(settings=settings, document_service=service)
    timer = threading.Timer(1, service.release.set)
    upload = None
    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as client:
            assert (await client.get("/app")).status_code == 200
            credentials = {"email": "owner@example.test", "password": "synthetic-password-2026"}
            registered = await client.post("/api/v1/auth/register", json=credentials)
            assert registered.status_code == 201
            login = await client.post("/api/v1/auth/login", json=credentials)
            assert login.status_code == 200
            owner_id = (await client.get("/api/v1/auth/me")).json()["id"]
            timer.start()
            started = time.perf_counter()
            upload = asyncio.create_task(
                client.post(
                    "/api/v1/documents/upload",
                    content=b"DADO_FICTICIO",
                    headers={
                        "X-Celsius-Filename": "documento.txt",
                        "X-Celsius-Title": "T%C3%ADtulo%20fict%C3%ADcio",
                    },
                )
            )
            assert await asyncio.to_thread(service.entered.wait, 2)
            health = await client.get("/api/v1/health")
            health_observed_ms = (time.perf_counter() - started) * 1000
            progressed_during_upload = not service.release.is_set()
            service.release.set()
            response = await upload
            print(
                json.dumps(
                    {
                        "health_observed_ms": round(health_observed_ms, 3),
                        "health_during_held_upload": progressed_during_upload,
                        "upload_status": response.status_code,
                        "owner_context_preserved": service.owner == owner_id,
                    }
                )
            )
            assert health.status_code == 200
            assert progressed_during_upload, "HTTP loop waited for synchronous document persistence"
            assert response.status_code == 202, response.text
            assert service.owner == owner_id
    finally:
        service.release.set()
        if timer.ident is not None:
            timer.join(2)
        if upload is not None:
            await upload
        app.state.chat_coordinator.shutdown()
