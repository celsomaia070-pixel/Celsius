"""Guarda local dos arquivos que o assistente criou, para baixar depois.

Envios que chegam são temporários: somem assim que o turno termina. Isso é
certo para o que o usuário envia, mas inútil para documentos gerados — um
formulário preenchido precisa continuar baixável dias depois. Este módulo
guarda essas saídas numa pasta à parte que vive além do turno, e expõe no
mesmo formato ``{id, name, size}`` que a tela de chat já mostra.
"""

from __future__ import annotations

import json
import re
import shutil
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from threading import RLock

from core.chat_attachments import AttachmentError, StoredAttachment
from core.file_security import restrict_private_file
from core.file_validation import validate_file_content
from core.json_persistence import atomic_write_json
from core.resource_access import current_principal, owns

_VALID_ID = re.compile(r"^[a-f0-9]{32}$")

# Ferramentas registram a saída aqui enquanto o turno roda. Fica None fora
# do chat web, então a versão de tela simples não gera anexos.
_active_sink: ContextVar[_OutputSink | None] = ContextVar("celsius_output_sink", default=None)


@dataclass
class OutputAttachmentStore:
    """Guarda arquivos gerados acháveis por id após o turno que os criou."""

    root: Path
    allowed_extensions: set[str]
    max_bytes: int
    max_age_days: int = 30

    def __post_init__(self) -> None:
        self.root = Path(self.root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self.prune()

    def register(self, path: str | Path, name: str = "") -> StoredAttachment:
        """Copia um arquivo gerado para a guarda e devolve o acesso público."""

        source = Path(path).resolve()
        if not source.is_file():
            raise AttachmentError(f"Arquivo gerado nao encontrado: {source.name}")
        display = Path(name or source.name).name.strip() or source.name
        suffix = Path(display).suffix.lower()
        if suffix not in self.allowed_extensions:
            raise AttachmentError(f"Formato '{suffix or 'sem extensao'}' nao pode ser entregue.")
        size = source.stat().st_size
        if size > self.max_bytes:
            raise AttachmentError(
                f"O arquivo excede o limite local de {self.max_bytes // (1024 * 1024)} MB."
            )
        try:
            validate_file_content(display, source.read_bytes())
        except Exception as exc:  # noqa: BLE001 - surfaced as a delivery error
            raise AttachmentError(str(exc)) from exc

        attachment_id = uuid.uuid4().hex
        target = (self.root / f"{attachment_id}{suffix}").resolve()
        if target.parent != self.root:
            raise AttachmentError("Destino de arquivo invalido.")
        with self._lock:
            shutil.copyfile(source, target)
            restrict_private_file(target)
            # O nome de exibição mora ao lado do arquivo para o download
            # funcionar após reiniciar, quando o mapa em memória sumiu.
            atomic_write_json(
                self.root / f"{attachment_id}.json",
                {"name": display, "owner_id": current_principal().id},
            )
        return StoredAttachment(attachment_id, display, target, size, current_principal().id)

    def get(self, attachment_id: str) -> StoredAttachment:
        if not _VALID_ID.fullmatch(attachment_id or ""):
            raise AttachmentError("Identificador de anexo invalido.")
        with self._lock:
            matches = [
                path
                for path in self.root.glob(f"{attachment_id}.*")
                if path.suffix.lower() != ".json"
            ]
            if not matches:
                raise AttachmentError("Arquivo nao encontrado ou expirado.")
            path = matches[0]
            name = path.name
            sidecar = self.root / f"{attachment_id}.json"
            owner_id = "local"
            if sidecar.is_file():
                try:
                    stored = json.loads(sidecar.read_text(encoding="utf-8"))
                    owner_id = str(stored.get("owner_id") or "local")
                    name = str(stored.get("name") or name)
                except (json.JSONDecodeError, OSError):
                    raise AttachmentError("Arquivo nao encontrado ou expirado.") from None
            if not owns(owner_id):
                raise AttachmentError("Arquivo nao encontrado ou expirado.")
            return StoredAttachment(attachment_id, name, path, path.stat().st_size, owner_id)

    def prune(self) -> int:
        """Apaga entregas mais velhas que a janela. Devolve a contagem."""

        if self.max_age_days <= 0:
            return 0
        deadline = time.time() - (self.max_age_days * 86_400)
        removed = 0
        with self._lock:
            for path in self.root.iterdir():
                if not path.is_file():
                    continue
                try:
                    if path.stat().st_mtime < deadline:
                        path.unlink()
                        removed += 1
                except OSError:
                    continue
        return removed


@dataclass
class _OutputSink:
    """Liga a guarda à lista que será salva na mensagem."""

    store: OutputAttachmentStore
    collected: list[dict[str, str | int]] = field(default_factory=list)


@contextmanager
def collect_outputs(store: OutputAttachmentStore):
    """Registra como anexos os arquivos gerados dentro deste bloco.

    Devolve a lista que terá um dicionário público por arquivo entregue. Uma
    ferramenta que falhar ao registrar não pode quebrar o turno, então erros
    de registro são engolidos e o arquivo só não é oferecido para baixar.
    """

    sink = _OutputSink(store=store, collected=[])
    token = _active_sink.set(sink)
    try:
        yield sink.collected
    finally:
        _active_sink.reset(token)


def output_delivery_active() -> bool:
    """Diz se este turno deve entregar arquivos gerados como anexos."""
    return _active_sink.get() is not None


def register_output(path: str | Path, name: str = "") -> StoredAttachment | None:
    """Oferece um arquivo gerado ao usuário. Nada faz fora de turno ativo."""

    sink = _active_sink.get()
    if sink is None:
        return None
    try:
        stored = sink.store.register(path, name)
    except AttachmentError:
        return None
    sink.collected.append(stored.public_dict())
    return stored
