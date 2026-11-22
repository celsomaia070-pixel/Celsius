"""Entrega local HTTP real de saídas, sem modelo ou transporte externo."""

import base64
import json
import time
import urllib.error
import urllib.request
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from core.chat_attachments import AttachmentError
from core.chat_outputs import OutputAttachmentStore
from core.mobile_access import MobileAccessServer, _mobile_html
from core.resource_access import Principal, bind_principal, principal_for_user
from core.settings import Settings
from core.users import UserService
from core.web_api import EventHub, create_app
from core.web_api.mobile_bridge import MobileChatBridge


@pytest.fixture
def delivery(tmp_path):
    outputs = OutputAttachmentStore(tmp_path / "outputs", {".pdf", ".md"}, 1024 * 1024)
    source = tmp_path / "relatório.md"
    source.write_text("# Relatório\nSaída local confirmada.", encoding="utf-8")
    alice, bob = Principal("alice", "user"), Principal("bob", "user")
    with bind_principal(alice):
        own = outputs.register(source)
        unrelated = outputs.register(source)
    with bind_principal(bob):
        foreign = outputs.register(source)
    bridge = MobileChatBridge(
        chat_coordinator=SimpleNamespace(outputs=outputs), whisper_model="none"
    )
    bridge.bind_owner(alice)
    bridge._job_ids.add("own-job")
    return SimpleNamespace(
        bridge=bridge, own=own, unrelated=unrelated, foreign=foreign, outputs=outputs, source=source
    )


def test_delivery_ignores_foreign_jobs_files_and_untrusted_names(delivery):
    bridge = delivery.bridge
    assert bridge.remember_outputs("foreign-job", [delivery.own.public_dict()]) == []
    items = [None, {"id": []}, {"id": "../../secret"}, delivery.foreign.public_dict()]
    items.append({"id": delivery.own.id, "name": "wrong.exe", "path": "C:/secret"})
    assert bridge.remember_outputs("own-job", items) == [delivery.own.public_dict()]
    assert bridge.download_output(delivery.own.id).path == delivery.own.path
    with pytest.raises(AttachmentError):
        bridge.download_output(delivery.unrelated.id)
    with pytest.raises(AttachmentError):
        bridge.download_output(delivery.foreign.id)
    bridge.finish_job("own-job")
    assert bridge.download_output(delivery.own.id).path == delivery.own.path


def test_account_is_revalidated_before_download(delivery, tmp_path):
    users = UserService(tmp_path / "users")
    user = users.register("reader@example.invalid", "synthetic-password")
    bridge = MobileChatBridge(
        chat_coordinator=SimpleNamespace(outputs=delivery.outputs), whisper_model="none"
    )
    bridge.bind_owner(principal_for_user(user), users.get_user)
    with bind_principal(principal_for_user(user)):
        own = delivery.outputs.register(delivery.source)
    bridge._job_ids.add("job")
    assert bridge.remember_outputs("job", [own.public_dict()])
    assert bridge.download_output(own.id).owner_id == user.id
    users.update_user(user.id, is_active=False)
    with pytest.raises(PermissionError):
        bridge.download_output(own.id)


def test_download_rejects_missing_or_escaped_file(delivery, monkeypatch, tmp_path):
    assert delivery.bridge.remember_outputs("own-job", [delivery.own.public_dict()])
    outside = tmp_path / "outside.md"
    outside.write_text("private", encoding="utf-8")
    monkeypatch.setattr(delivery.outputs, "get", lambda _id: replace(delivery.own, path=outside))
    with pytest.raises(PermissionError):
        delivery.bridge.download_output(delivery.own.id)
    monkeypatch.undo()
    delivery.own.path.unlink()
    with pytest.raises(AttachmentError):
        delivery.bridge.download_output(delivery.own.id)


def _request(server, path, *, cookie="", token=""):
    address = f"http://127.0.0.1:{server._httpd.server_address[1]}{path}"
    headers = {"Cookie": cookie} if cookie else {}
    if token:
        headers["Authorization"] = "Bearer " + token
    return urllib.request.urlopen(urllib.request.Request(address, headers=headers), timeout=5)


def test_paired_http_download_and_metadata_match_real_file(delivery):
    bridge = delivery.bridge
    files = bridge.remember_outputs("own-job", [delivery.own.public_dict()])
    server = MobileAccessServer(
        "127.0.0.1",
        0,
        "synthetic-secret",
        bridge.handle_command,
        attachment_callback=bridge.download_output,
        access_callback=bridge._require_account,
    ).start()
    try:
        with urllib.request.urlopen(server.url, timeout=5) as response:
            cookie = response.headers["Set-Cookie"].split(";", 1)[0]
        server.publish_response("Relatório pronto.", attachments=files)
        with _request(server, "/api/last-response", cookie=cookie) as response:
            data = json.loads(response.read())
        assert data["attachments"] == files
        assert "path" not in data["attachments"][0]
        with _request(server, "/api/attachments/" + delivery.own.id, cookie=cookie) as response:
            assert response.read() == delivery.source.read_bytes()
            assert response.headers["Cache-Control"] == "no-store"
            assert response.headers["X-Content-Type-Options"] == "nosniff"
            assert "%C3%B3" in response.headers["Content-Disposition"]
        with pytest.raises(urllib.error.HTTPError) as caught:
            _request(server, "/api/attachments/" + delivery.own.id)
        assert caught.value.code == 401
        for identifier in (delivery.foreign.id, delivery.unrelated.id, "bad", "..%2Fsecret"):
            with pytest.raises(urllib.error.HTTPError) as caught:
                _request(server, "/api/attachments/" + identifier, cookie=cookie)
            assert caught.value.code == 404
        server.publish_response("Nova resposta sem arquivos.")
        assert server.latest_response()["attachments"] == []
        server.publish_response("", attachments=files)
        assert server.latest_response()["attachments"] == files
    finally:
        server.stop()


@pytest.mark.parametrize(
    "path", ["/api/last-response", "/api/last-audio", "/api/attachments/" + "a" * 32]
)
def test_revoked_pair_cannot_receive_cached_response(path):
    def denied():
        raise PermissionError("Conta desativada.")

    server = MobileAccessServer(
        "127.0.0.1", 0, "synthetic-secret", lambda *_: True, access_callback=denied
    ).start()
    try:
        server.publish_response("Dados privados.")
        with pytest.raises(urllib.error.HTTPError) as caught:
            _request(server, path, token="synthetic-secret")
        assert caught.value.code == 401
    finally:
        server.stop()


def test_mobile_html_constructs_same_origin_download_without_html_injection():
    html = _mobile_html("", True)
    assert 'link.href = "/api/attachments/" + item.id;' in html
    assert 'link.textContent = "Baixar "' in html
    assert "/^[a-f0-9]{32}$/" in html
    assert "showAttachments(bubble, data.attachments)" in html
    assert "data.attachments?.length" in html


def test_inline_completion_is_owned_before_submit_returns():
    class InlineCoordinator:
        def submit(self, *, on_job_created, **_kwargs):
            on_job_created("inline-job", "conversation")
            assert bridge.owns_job("inline-job")
            bridge.finish_job("inline-job")
            return {"id": "inline-job", "conversation_id": "conversation"}

    bridge = MobileChatBridge(chat_coordinator=InlineCoordinator(), whisper_model="none")
    assert bridge.handle_command("quem é você?")["ok"]
    assert not bridge.owns_job("inline-job")
    assert bridge._conversation_id == "conversation"


@pytest.mark.parametrize("voice_result", [None, "dict", "tuple"])
def test_response_completed_inside_callback_remains_visible_to_polling(voice_result):
    def command(*_args):
        server.publish_response("Resposta imediata")
        return {"ok": True}

    def voice(*_args):
        command()
        if voice_result == "dict":
            return {"ok": True, "transcript": "Olá", "command_submitted": True}
        return True, "Olá", "Recebido"

    server = MobileAccessServer(
        "127.0.0.1", 0, "synthetic-secret", command, voice_command_callback=voice
    ).start()
    try:
        path = "/api/voice-command" if voice_result else "/api/command"
        address = f"http://127.0.0.1:{server._httpd.server_address[1]}{path}"
        payload = (
            {"audio_base64": base64.b64encode(b"wav").decode(), "mime_type": "audio/wav"}
            if voice_result
            else {"message": "Olá"}
        )
        request = urllib.request.Request(
            address,
            data=json.dumps(payload).encode(),
            headers={
                "Authorization": "Bearer synthetic-secret",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            ack = json.loads(response.read())
        assert ack["response_version"] == 0
        with _request(server, "/api/last-response?after=0", token="synthetic-secret") as response:
            final = json.loads(response.read())
        assert final["has_new"] and final["text"] == "Resposta imediata"
    finally:
        server.stop()


def test_actual_event_forwarder_keeps_output_attachments(tmp_path):
    class SilentTTS:
        async def synthesize(self, _text):
            return b""

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.mobile.pairing_token = "synthetic-secret"
    settings.mobile.host = "127.0.0.1"
    settings.mobile.port = 0
    settings.mobile.use_https = False
    settings.mobile.allow_lan = False
    settings.features.memory = False
    events = EventHub()
    app = create_app(settings=settings, event_hub=events, tts_provider=SilentTTS())
    source = tmp_path / "proof.md"
    source.write_text("# Entrega\nArquivo produzido localmente.", encoding="utf-8")
    own = app.state.chat_coordinator.outputs.register(source)
    with TestClient(app):
        server = app.state.ensure_mobile_access()
        bridge = server.command_callback.__self__
        bridge._job_ids.add("own-job")
        events.publish("chat.completed", {"job_id": "foreign-job", "text": "Não entregar"})
        events.publish(
            "chat.completed",
            {"job_id": "own-job", "text": "Arquivo pronto", "attachments": [own.public_dict()]},
        )
        deadline = time.monotonic() + 5
        while not server.latest_response()["attachments"] and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.latest_response()["text"] == "Arquivo pronto"
        assert server.latest_response()["attachments"] == [own.public_dict()]
        with _request(
            server,
            "/api/attachments/" + own.id,
            token=server._exchange_pairing_code(server.pairing_code),
        ) as response:
            assert response.read() == source.read_bytes()
