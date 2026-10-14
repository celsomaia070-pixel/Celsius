"""Trusted per-principal RAG index scope and chunk integrity for ML.3.10.

The principal comes only from core.resource_access; no owner supplied by
model/metadata can determine a storage path. Old local-only DB is preserved.
Authenticated accounts never open or auto-migrate that legacy DB.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from core.resource_access import current_principal


def rag_owner_id() -> str:
    owner = current_principal().id
    if not isinstance(owner, str) or not owner or len(owner) > 256:
        raise PermissionError("RAG exige identificador confiável de conta.")
    return owner


def rag_db_path(data_dir: Path, owner: str) -> Path:
    base = Path(data_dir)
    if owner == "local":
        return base / "rag_vectors.sqlite3"
    digest = hashlib.sha256(("celsius:rag:v1:" + owner).encode("utf-8")).hexdigest()
    return base / "rag_account_indexes" / f"{digest}.sqlite3"


def chunk_digest(chunk: str) -> str:
    return hashlib.sha256(chunk.encode("utf-8")).hexdigest()


_RESERVED = frozenset(
    {
        "nome_doc",
        "chunk_index",
        "char_count",
        "owner_id",
        "index_source_sha256",
        "chunk_sha256",
        "rag_scope_version",
        "page_verified",
        "source_file_verified",
        "source_sha256",
        "source_record_id",
        "source_file_sha256",
        "source_revision",
        "stored_filename",
        "provenance_mode",
        "source_page",
        "page_text_sha256",
    }
)


def trusted_chunk_metadata(
    *,
    owner: str,
    doc_name: str,
    text: str,
    chunk: str,
    chunk_index: int,
    untrusted_metadata: dict[str, Any] | None,
) -> dict[str, Any]:
    if not isinstance(untrusted_metadata, (dict, type(None))):
        raise ValueError("Metadados RAG inválidos.")
    extra = {k: v for k, v in (untrusted_metadata or {}).items() if k not in _RESERVED}
    extra.update(
        {
            "nome_doc": doc_name,
            "chunk_index": chunk_index,
            "char_count": len(chunk),
            "owner_id": owner,
            "rag_scope_version": 1,
            "index_source_sha256": chunk_digest(text),
            "chunk_sha256": chunk_digest(chunk),
            # The RAG input is already extracted text, not original PDF bytes/pages.
            "page_verified": False,
            "source_file_verified": False,
        }
    )
    return extra


def eligible_chunk(owner: str, text: str, metadata: dict[str, Any] | None) -> bool:
    meta = metadata or {}
    if not isinstance(meta, dict):
        return False
    if owner == "local" and meta.get("rag_scope_version") is None:
        # Keep single-user legacy RAG readable, WITHOUT claiming provenance.
        return True
    return (
        meta.get("owner_id") == owner
        and meta.get("rag_scope_version") == 1
        and meta.get("chunk_sha256") == chunk_digest(text)
        and isinstance(meta.get("index_source_sha256"), str)
        and len(meta["index_source_sha256"]) == 64
    )
