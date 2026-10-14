"""Preparo de anexos partilhado pelos pedidos de chat da tela e da web."""

from __future__ import annotations

import re
import shutil
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from threading import RLock

from core.file_security import restrict_private_file
from core.file_validation import UnsafeFileContentError, validate_file_content
from core.resource_access import current_principal, owns

StatusCallback = Callable[[str], None]


def prepare_prompt_attachments(
    prompt_dict: dict,
    *,
    settings,
    fn_status: StatusCallback | None = None,
) -> None:
    attachments = prompt_dict.pop("anexos", []) or []
    if not attachments:
        return

    from processors import processar_arquivo

    doc_parts = []
    existing_doc = str(prompt_dict.get("documento", "")).strip()
    if existing_doc:
        doc_parts.append(existing_doc)

    doc_names = []
    document_paths = []
    document_files = []
    first_image = ""
    for file_path, file_name in attachments:
        path = Path(file_path)
        suffix = path.suffix.lower()
        if suffix in settings.image_extensions and not first_image:
            if fn_status:
                fn_status(f"Preparando imagem anexada: {file_name}...")
            first_image = str(path)
            continue

        try:
            if fn_status:
                fn_status(f"Extraindo conteudo do arquivo: {file_name}...")
            processed = processar_arquivo(str(path), base_dir=path.parent)
        except Exception as exc:
            processed = f"Erro ao processar anexo '{file_name}': {exc}"
        doc_names.append(file_name)
        document_paths.append(str(path))
        document_files.append({"nome": file_name, "caminho": str(path)})
        doc_parts.append(f"### Anexo: {file_name}\n{processed}")

    if first_image:
        prompt_dict["caminho_imagem"] = first_image

    if doc_parts:
        if fn_status:
            fn_status("Organizando conteudo extraido...")
        prompt_dict["documento"] = "\n\n".join(doc_parts)
        if doc_names:
            prompt_dict["nome_documento"] = ", ".join(doc_names)
            prompt_dict["caminho_documento"] = "; ".join(document_paths)
            prompt_dict["documentos_anexados"] = document_files


class AttachmentError(ValueError):
    """Erro quando um anexo da web quebra as regras locais de envio."""


def retain_task_document_attachments(prompt: dict, workspace: str | Path) -> dict:
    """Mantém os originais enviados usáveis após a limpeza dos temporários."""
    retained = []
    root = Path(workspace).resolve() / "inputs"
    for item in prompt.get("documentos_anexados") or []:
        from core.file_security import validate_agent_path
        from core.module_access_context import remember_output
        from core.operation_control import check_control

        check_control()
        source = Path(item["caminho"]).resolve()
        validate_agent_path(source)
        validate_file_content(source.name, source.read_bytes())
        check_control()
        root.mkdir(parents=True, exist_ok=True)
        target = root / f"{uuid.uuid4().hex}{source.suffix.lower()}"
        shutil.copy2(source, target)
        restrict_private_file(target)
        remember_output(target)
        check_control()
        retained.append({"nome": item["nome"], "caminho": str(target)})
    if not retained:
        return {}
    return {
        "documentos_anexados": retained,
        "caminho_documento": "; ".join(item["caminho"] for item in retained),
    }


@dataclass(frozen=True)
class StoredAttachment:
    id: str
    name: str
    path: Path
    size: int
    owner_id: str = "local"

    def public_dict(self) -> dict[str, str | int]:
        return {"id": self.id, "name": self.name, "size": self.size}


class AttachmentStore:
    """Guarda envios pareados numa pasta temporária local dedicada."""

    _VALID_ID = re.compile(r"^[a-f0-9]{32}$")

    def __init__(
        self,
        root: Path,
        *,
        allowed_extensions,
        max_size_mb: int,
        max_pdf_size_mb: int | None = None,
    ):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.allowed_extensions = {str(ext).lower() for ext in allowed_extensions}
        self.max_bytes = max(1, int(max_size_mb)) * 1024 * 1024
        # PDF has a separately configured, larger safe ceiling. Every other
        # attachment keeps the ordinary per-file ceiling.
        self.max_pdf_bytes = (
            self.max_bytes
            if max_pdf_size_mb is None
            else max(1, int(max_pdf_size_mb)) * 1024 * 1024
        )
        self._items: dict[str, StoredAttachment] = {}
        self._lock = RLock()

    def max_bytes_for(self, filename: str) -> int:
        return self.max_pdf_bytes if Path(filename).suffix.lower() == ".pdf" else self.max_bytes

    def save(self, filename: str, content: bytes) -> StoredAttachment:
        clean_name = Path(filename or "").name.strip()
        if not clean_name or clean_name in {".", ".."}:
            raise AttachmentError("Nome de arquivo invalido.")
        suffix = Path(clean_name).suffix.lower()
        if suffix not in self.allowed_extensions:
            raise AttachmentError(f"Formato '{suffix or 'sem extensao'}' nao suportado.")
        if not content:
            raise AttachmentError("O arquivo enviado esta vazio.")
        ceiling = self.max_bytes_for(clean_name)
        if len(content) > ceiling:
            raise AttachmentError(
                f"O arquivo excede o limite local de {ceiling // (1024 * 1024)} MB."
            )
        try:
            validate_file_content(clean_name, content)
        except UnsafeFileContentError as exc:
            raise AttachmentError(str(exc)) from exc

        attachment_id = uuid.uuid4().hex
        path = (self.root / f"{attachment_id}{suffix}").resolve()
        if path.parent != self.root:
            raise AttachmentError("Destino de arquivo invalido.")
        path.write_bytes(content)
        restrict_private_file(path)
        stored = StoredAttachment(
            attachment_id, clean_name, path, len(content), current_principal().id
        )
        with self._lock:
            self._items[attachment_id] = stored
        return stored

    def resolve(self, attachment_ids: list[str]) -> list[StoredAttachment]:
        resolved = []
        with self._lock:
            for attachment_id in attachment_ids:
                if not self._VALID_ID.fullmatch(attachment_id or ""):
                    raise AttachmentError("Identificador de anexo invalido.")
                stored = self._items.get(attachment_id)
                if stored is None or not owns(stored.owner_id) or not stored.path.is_file():
                    raise AttachmentError("Anexo nao encontrado ou expirado.")
                resolved.append(stored)
        return resolved

    def discard(self, attachment_ids: list[str]) -> None:
        with self._lock:
            if any(
                item is not None and not owns(item.owner_id)
                for item in (self._items.get(key) for key in attachment_ids)
            ):
                raise AttachmentError("Anexo nao encontrado ou expirado.")
            items = [self._items.pop(attachment_id, None) for attachment_id in attachment_ids]
        for stored in items:
            if stored is not None:
                stored.path.unlink(missing_ok=True)
