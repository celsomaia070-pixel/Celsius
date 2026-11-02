"""Owner-scoped committed document metadata without importing the ML engine."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from core.file_security import validate_managed_path
from core.module_tool_access import protect_source
from core.operation_control import check_control
from core.rag_isolation import eligible_chunk, rag_db_path, rag_owner_id
from core.rag_source_provenance import SourceLedger
from core.vector_store import LocalVectorCollection


def trusted_rag_chunk(
    settings: Any,
    owner: str,
    chunk_id: str,
    text: str,
    meta: dict,
    *,
    ledger: SourceLedger | None = None,
) -> bool:
    """Require current source proof or the existing unverified chunk rules."""
    if not eligible_chunk(owner, text, meta):
        return False
    if meta.get("provenance_mode") == "managed":
        return (ledger or SourceLedger(settings.data_dir)).valid_passage(chunk_id, text, meta)
    return True


@protect_source("knowledge")
def managed_structured_source(settings: Any, chunk_id: str):
    """Explicit experimental bridge; legacy unverified chunks are not evidence."""
    from core.resource_access import require_module
    from core.structured_evidence import SourceSnapshot

    if not isinstance(chunk_id, str) or not chunk_id or len(chunk_id) > 256:
        raise ValueError("Bounded chunk identifier required.")
    check_control()
    owner = rag_owner_id()
    path = validate_managed_path(rag_db_path(settings.data_dir, owner), data_root=settings.data_dir)
    row = LocalVectorCollection.read_passage(path, chunk_id)
    if row is None:
        return None
    text, meta = row
    if meta.get("provenance_mode") != "managed":
        return None
    ledger_path = validate_managed_path(
        settings.data_dir / "documents" / "rag_source_ledger.sqlite3", data_root=settings.data_dir
    )
    if not ledger_path.is_file() or not trusted_rag_chunk(settings, owner, chunk_id, text, meta):
        return None
    if LocalVectorCollection.read_passage(path, chunk_id) != row:
        return None
    check_control()
    require_module("knowledge", "read")
    if rag_owner_id() != owner:
        raise PermissionError("A conta mudou durante a leitura da evidência.")
    revision = hashlib.sha256(
        json.dumps(
            [
                meta["source_record_id"],
                meta["source_revision"],
                meta["source_file_sha256"],
                meta["stored_filename"],
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    try:
        return SourceSnapshot(chunk_id, owner, revision, text, document_id=meta["source_record_id"])
    except ValueError:
        return None


@protect_source("knowledge")
def document_summaries(settings: Any) -> list[dict[str, Any]]:
    """Return lightweight document metadata without loading embedding models."""
    owner = rag_owner_id()
    data_dir = getattr(settings, "data_dir", settings.base_dir)
    path = validate_managed_path(rag_db_path(data_dir, owner), data_root=data_dir)
    # The encoder lock can be held for minutes; catalog reads use their own
    # read-only connection and still validate every passage's current proof.
    all_data = LocalVectorCollection.read_document_snapshot(path)
    documents = all_data.get("documents") or []
    metadatas = all_data.get("metadatas") or [{} for _ in documents]
    grouped: dict[str, dict[str, Any]] = {}
    ledger = None
    for item_id, document, metadata in zip(all_data["ids"], documents, metadatas, strict=True):
        metadata = metadata or {}
        if (
            isinstance(metadata, dict)
            and metadata.get("provenance_mode") == "managed"
            and ledger is None
        ):
            ledger = SourceLedger(settings.data_dir)
        if not trusted_rag_chunk(settings, owner, item_id, document, metadata, ledger=ledger):
            continue
        name = str(metadata.get("nome_doc", "desconhecido"))
        summary = grouped.setdefault(
            name,
            {
                "name": name,
                "chunk_count": 0,
                "char_count": 0,
                "metadata": {},
            },
        )
        summary["chunk_count"] += 1
        summary["char_count"] += len(document or "")
        for key, value in metadata.items():
            if key not in {"nome_doc", "chunk_index", "char_count"}:
                summary["metadata"].setdefault(key, value)
    return sorted(grouped.values(), key=lambda item: item["name"].casefold())
