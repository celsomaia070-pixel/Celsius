"""Entrega de arquivos do worker Qt à sessão pareada do operador da janela."""

import re
import threading

from core.chat_attachments import AttachmentError, StoredAttachment
from core.file_security import validate_managed_path
from core.resource_access import bind_principal, current_principal, current_resolver


class DesktopMobileOutputs:
    def __init__(self, settings):
        self.root = settings.data_dir / "desktop_mobile_outputs"
        self.extensions = set(settings.all_extensions)
        self.max_bytes = max(1, int(settings.max_file_size_mb)) * 1024 * 1024
        self.principal = current_principal()
        self.resolver = current_resolver()
        self._store = None
        self._delivered: dict[str, None] = {}
        self._lock = threading.RLock()

    def get_store(self):
        """Inicializa somente no worker, quando a resposta pode criar arquivos."""
        from core.chat_outputs import OutputAttachmentStore

        with self._lock:
            if self._store is None:
                with bind_principal(self.principal, self.resolver):
                    current_principal()
                    self._store = OutputAttachmentStore(self.root, self.extensions, self.max_bytes)
            return self._store

    def remember(self, attachments: list[dict]) -> list[dict]:
        # Os metadados vêm do coletor do worker. A janela não relê arquivos;
        # o servidor revalida registro, dono e caminho na hora do download.
        delivered = [
            {"id": item["id"], "name": item["name"], "size": item["size"]}
            for item in attachments[:10]
            if isinstance(item, dict)
            and isinstance(item.get("id"), str)
            and re.fullmatch(r"[a-f0-9]{32}", item["id"])
            and isinstance(item.get("name"), str)
            and isinstance(item.get("size"), int)
        ]
        with self._lock:
            for item in delivered:
                self._delivered[item["id"]] = None
            while len(self._delivered) > 100:
                self._delivered.pop(next(iter(self._delivered)))
        return delivered

    def download(self, attachment_id: str) -> StoredAttachment:
        with self._lock:
            if attachment_id not in self._delivered:
                raise AttachmentError("Arquivo não disponível nesta sessão.")
        with bind_principal(self.principal, self.resolver):
            current_principal()
            stored = self.get_store().get(attachment_id)
            path = validate_managed_path(stored.path, data_root=self.root)
            if (
                not path.is_file()
                or path.suffix.lower() not in self.extensions
                or path.stat().st_size > self.max_bytes
            ):
                raise AttachmentError("Arquivo não disponível nesta sessão.")
            return StoredAttachment(
                stored.id, stored.name, path, path.stat().st_size, stored.owner_id
            )
