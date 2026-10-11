"""Exportação imutável de snapshot monetário reconciliado, sem LLM."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from core.json_persistence import atomic_write_json
from core.resource_access import current_principal, require_module

_EXPORT_ID = re.compile(r"[0-9a-f]{32}\Z")
RETENTION_POLICY_VERSION = 1


class QuoteExportError(ValueError):
    """Exportação recusada por integridade, conflito ou acesso."""


def snapshot_digest(snapshot: dict[str, Any]) -> str:
    data = json.dumps(snapshot, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def quote_export_text(snapshot: dict[str, Any], digest: str) -> str:
    lines = [
        f"Orcamento: {snapshot['number']}",
        f"Proposta: {snapshot['title']}",
        f"Cliente: {snapshot['customer'] or 'Nao informado'}",
        f"Status: {snapshot['status']}",
        f"Revisao: {snapshot['revision']}",
        "",
        "## Itens do orcamento",
    ]
    for index, item in enumerate(snapshot["line_items"], 1):
        label = " ".join(item["description"].split())
        lines.append(
            f"{index}. {label} | Qtd: {item['quantity']} | "
            f"Unit.: R$ {item['unit_price']} | Subtotal: R$ {item['line_total']}"
        )
    lines.extend(
        [
            "",
            f"Total reconciliado: R$ {snapshot['total_exact']}",
            f"Moeda: {snapshot['currency']}",
            f"Versao: {snapshot['revision']}",
            "SHA256 do snapshot:",
            digest,
        ]
    )
    return "\n".join(lines)


def export_directory(data_dir: Path, quote_id: str) -> Path:
    slug = hashlib.sha256(quote_id.encode("utf-8")).hexdigest()[:32]
    return Path(data_dir).resolve() / "quote_exports" / slug


def create_quote_export(
    *,
    data_dir: Path,
    quote_id: str,
    snapshot: dict[str, Any],
    output_format: str,
    revalidate,
) -> dict[str, str | int]:
    if output_format not in ("pdf", "docx"):
        raise QuoteExportError("Formato de exportacao nao suportado.")
    require_module("quotes", "execute")
    owner_id = current_principal().id
    digest = snapshot_digest(snapshot)
    payload = quote_export_text(snapshot, digest)
    folder = export_directory(data_dir, quote_id)
    folder.mkdir(parents=True, exist_ok=True)
    export_id = uuid.uuid4().hex
    final = folder / f"{export_id}.{output_format}"
    metadata_file = folder / f"{export_id}.json"
    temp_name = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=".quote-", suffix=f".{output_format}", dir=folder, delete=False
        ) as temp:
            temp_name = temp.name
        from processors.report import GeradorRelatorio

        attrs = {
            "Origem": "Celsius local",
            "Numero": snapshot["number"],
            "Revisao": str(snapshot["revision"]),
            "Moeda": "BRL",
            "Snapshot_SHA256": digest,
        }
        if output_format == "pdf":
            GeradorRelatorio.exportar_pdf(snapshot["title"], payload, temp_name, attrs)
        else:
            GeradorRelatorio.exportar_docx(snapshot["title"], payload, temp_name, attrs)
        # Revalidar a cotacao apos renderizar o arquivo para recusar conflito.
        latest = revalidate()
        if latest["revision"] != snapshot["revision"] or snapshot_digest(latest) != digest:
            raise QuoteExportError("Orcamento alterado durante a exportacao; recarregue.")
        require_module("quotes", "execute")
        if current_principal().id != owner_id:
            raise PermissionError("Conta alterada durante a exportacao.")
        byte_sha = hashlib.sha256(Path(temp_name).read_bytes()).hexdigest()
        metadata = {
            "export_id": export_id,
            "quote_id": quote_id,
            "format": output_format,
            "owner_id": owner_id,
            "revision": snapshot["revision"],
            "snapshot_sha256": digest,
            "file_sha256": byte_sha,
            "created_at": datetime.now().isoformat(),
            "retention_policy_version": RETENTION_POLICY_VERSION,
        }
        os.replace(temp_name, final)
        temp_name = None
        atomic_write_json(metadata_file, metadata)
        return {
            "export_id": export_id,
            "format": output_format,
            "revision": snapshot["revision"],
            "sha256": byte_sha,
            "snapshot_sha256": digest,
            "download_url": f"/api/v1/quotes/{quote_id}/exports/{export_id}",
        }
    except Exception:
        final.unlink(missing_ok=True)
        metadata_file.unlink(missing_ok=True)
        raise
    finally:
        if temp_name is not None:
            Path(temp_name).unlink(missing_ok=True)


def resolve_quote_export(
    *,
    data_dir: Path,
    quote_id: str,
    export_id: str,
    current_revision: int,
    current_snapshot_sha256: str,
) -> Path:
    require_module("quotes", "read")
    if not _EXPORT_ID.fullmatch(export_id):
        raise QuoteExportError("Exportacao nao encontrada.")
    folder = export_directory(data_dir, quote_id)
    meta_path = folder / f"{export_id}.json"
    if not meta_path.is_file():
        raise QuoteExportError("Exportacao nao encontrada.")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if (
            meta["export_id"] != export_id
            or meta["quote_id"] != quote_id
            or meta["owner_id"] != current_principal().id
            or meta["revision"] != current_revision
            or meta["snapshot_sha256"] != current_snapshot_sha256
            or meta["format"] not in ("pdf", "docx")
        ):
            raise QuoteExportError("Exportacao indisponivel para esta conta ou revisao.")
        path = folder / f"{export_id}.{meta['format']}"
        if (
            not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != meta["file_sha256"]
        ):
            raise QuoteExportError("Arquivo da exportacao ausente ou alterado.")
    except (KeyError, ValueError, TypeError) as exc:
        if isinstance(exc, QuoteExportError):
            raise
        raise QuoteExportError("Metadados da exportacao invalidos.") from exc
    return path
