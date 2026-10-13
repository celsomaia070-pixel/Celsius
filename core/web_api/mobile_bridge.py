"""Bridge the HTTPS mobile voice client to the shared web chat coordinator."""

from __future__ import annotations

import random
import re
import threading
import time
import unicodedata
from collections.abc import Callable
from dataclasses import replace

from core.chat_attachments import AttachmentError, StoredAttachment
from core.chat_service import ChatBusyError, ChatCoordinator
from core.file_security import validate_managed_path

WAKE_ACKNOWLEDGEMENTS = (
    "Pode falar",
    "Estou ouvindo",
    "Sim",
    "Opa",
    "Pois nao",
    "To aqui",
)


def _normalize_speech(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", value or "")
    return "".join(char for char in normalized if not unicodedata.combining(char)).lower()


class WakeWordController:
    """Require the wake word before forwarding ambient mobile speech."""

    def __init__(
        self, *, timeout_seconds: float = 12.0, clock: Callable[[], float] = time.monotonic
    ):
        self.timeout_seconds = timeout_seconds
        self._clock = clock
        self._armed_until = 0.0
        self._lock = threading.Lock()

    def process(self, transcript: str) -> dict:
        clean_transcript = (transcript or "").strip()
        normalized = _normalize_speech(clean_transcript)
        wake_match = re.search(r"\bcelsius\b", normalized)

        with self._lock:
            now = self._clock()
            if wake_match:
                command = clean_transcript[wake_match.end() :].strip(" ,.:;!?-")
                if command:
                    self._armed_until = 0.0
                    return {
                        "wake_detected": True,
                        "command_submitted": True,
                        "command": command,
                        "acknowledgement": "",
                    }
                self._armed_until = now + self.timeout_seconds
                return {
                    "wake_detected": True,
                    "command_submitted": False,
                    "command": "",
                    "acknowledgement": random.choice(WAKE_ACKNOWLEDGEMENTS),
                }

            if now <= self._armed_until and clean_transcript:
                self._armed_until = 0.0
                return {
                    "wake_detected": False,
                    "command_submitted": True,
                    "command": clean_transcript,
                    "acknowledgement": "",
                }

        return {
            "wake_detected": False,
            "command_submitted": False,
            "command": "",
            "acknowledgement": "",
        }


class MobileChatBridge:
    """Keep mobile text and voice inside the same Celsius conversation."""

    def __init__(
        self,
        *,
        chat_coordinator: ChatCoordinator,
        whisper_model: str,
        transcriber: Callable | None = None,
        wake_controller: WakeWordController | None = None,
        local_access_allowed: Callable[[], bool] | None = None,
    ):
        self.chat_coordinator = chat_coordinator
        self.whisper_model = whisper_model
        self.transcriber = transcriber or self._transcribe
        self.wake_controller = wake_controller or WakeWordController()
        self.local_access_allowed = local_access_allowed or (lambda: True)
        self._conversation_id = ""
        self._job_ids: set[str] = set()
        self._delivered_ids: dict[str, None] = {}
        self._lock = threading.Lock()
        from core.resource_access import LOCAL

        self.principal = LOCAL
        self.principal_resolver = None

    def bind_owner(self, principal, resolver=None) -> None:
        with self._lock:
            if self.principal.id != principal.id and (
                self.principal.id != "local" or self._conversation_id or self._job_ids
            ):
                raise PermissionError("O celular já está vinculado a outra conta nesta sessão.")
            self.principal = principal
            self.principal_resolver = resolver

    def _require_account(self) -> None:
        from core.resource_access import bind_principal, current_principal

        with bind_principal(self.principal, self.principal_resolver):
            if self.principal.id == "local" and not self.local_access_allowed():
                raise PermissionError("Refaça o pareamento do celular com uma conta autenticada.")
            if current_principal().role == "viewer":
                raise PermissionError("Esta conta permite apenas consultas pela interface web.")

    @staticmethod
    def _transcribe(audio: bytes, *, model_name: str) -> str:
        from core.mobile_voice import transcribe_mobile_wav

        return transcribe_mobile_wav(audio, model_name=model_name)

    def handle_command(self, message: str, _source: str = "phone") -> dict:
        return self._submit(message)

    def owns_job(self, job_id: str) -> bool:
        with self._lock:
            return bool(job_id and job_id in self._job_ids)

    def _register_job(self, job_id: str, conversation_id: str) -> None:
        with self._lock:
            self._conversation_id = conversation_id
            self._job_ids.add(job_id)

    def finish_job(self, job_id: str) -> None:
        with self._lock:
            self._job_ids.discard(job_id)

    def remember_outputs(self, job_id: str, attachments: list) -> list[dict]:
        """Entrega somente saídas registradas de um turno pertencente ao celular."""
        from core.resource_access import bind_principal

        self._require_account()
        if not self.owns_job(job_id) or not isinstance(attachments, list):
            return []
        delivered = []
        with bind_principal(self.principal, self.principal_resolver):
            for item in attachments[:10]:
                if not isinstance(item, dict):
                    continue
                attachment_id = item.get("id")
                if not isinstance(attachment_id, str):
                    continue
                try:
                    stored = self.chat_coordinator.outputs.get(attachment_id)
                    self._validate_output(stored)
                except (AttachmentError, OSError, PermissionError):
                    continue
                delivered.append(stored.public_dict())
        with self._lock:
            for item in delivered:
                attachment_id = item["id"]
                if isinstance(attachment_id, str):
                    self._delivered_ids[attachment_id] = None
            # Limita a sessão sem liberar o restante dos arquivos da conta.
            while len(self._delivered_ids) > 100:
                self._delivered_ids.pop(next(iter(self._delivered_ids)))
        return delivered

    def _validate_output(self, stored: StoredAttachment) -> StoredAttachment:
        store = self.chat_coordinator.outputs
        path = validate_managed_path(stored.path, data_root=store.root)
        if (
            not path.is_file()
            or path.suffix.lower() not in store.allowed_extensions
            or path.stat().st_size > store.max_bytes
        ):
            raise AttachmentError("Arquivo não disponível.")
        return replace(stored, path=path, size=path.stat().st_size)

    def download_output(self, attachment_id: str) -> StoredAttachment:
        from core.resource_access import bind_principal

        self._require_account()
        with self._lock:
            if attachment_id not in self._delivered_ids:
                raise AttachmentError("Arquivo não disponível.")
        # O pareamento não conserva privilégios de uma conta desativada.
        with bind_principal(self.principal, self.principal_resolver):
            return self._validate_output(self.chat_coordinator.outputs.get(attachment_id))

    def handle_voice(self, audio: bytes, _mime_type: str) -> dict:
        try:
            self._require_account()
            transcript = self.transcriber(audio, model_name=self.whisper_model).strip()
        except Exception as exc:
            return {
                "ok": False,
                "transcript": "",
                "message": f"Erro ao transcrever voz do celular: {exc}",
                "command_submitted": False,
            }

        decision = self.wake_controller.process(transcript)
        payload = {"ok": True, "transcript": transcript, **decision}
        if decision["command_submitted"]:
            payload.update(self._submit(str(decision["command"])))
        elif decision["wake_detected"]:
            payload["message"] = str(decision["acknowledgement"])
        else:
            payload["message"] = "Aguardando a palavra Celsius."
        return payload

    def _submit(self, message: str) -> dict:
        from core.resource_access import bind_principal

        try:
            self._require_account()
            with self._lock:
                conversation_id = self._conversation_id
            with bind_principal(self.principal, self.principal_resolver):
                job = self.chat_coordinator.submit(
                    message=message,
                    conversation_id=conversation_id,
                    source="mobile",
                    on_job_created=self._register_job,
                )
            return {
                "ok": True,
                "message": "Comando enviado ao Celsius.",
                "command_submitted": True,
                "job_id": str(job["id"]),
                "conversation_id": str(job["conversation_id"]),
            }
        except ChatBusyError as exc:
            return {"ok": False, "message": str(exc), "command_submitted": False}
        except (LookupError, RuntimeError, ValueError, PermissionError) as exc:
            return {"ok": False, "message": str(exc), "command_submitted": False}
