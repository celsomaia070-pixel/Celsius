"""Inventário de exportações comerciais e retenção v1: estritamente leitura.

Nenhum método deste módulo remove, move, deduplica ou expira um arquivo.
Metadados antigos são inspecionados sem migração do schema ou bancos.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

from core.quote_exports import RETENTION_POLICY_VERSION, export_directory, snapshot_digest

_EXPORT_ID = re.compile(r"[0-9a-f]{32}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_MAX_META_BYTES = 16384
_MAX_SCAN = 1000
_MAX_FOLDERS = 250
_MAX_BYTES_VERIFY = 100 * 1024 * 1024

RETENTION_POLICY_V1: dict[str, Any] = {
    "version": RETENTION_POLICY_VERSION,
    "mode": "preserve_all",
    "automatic_deletion": False,
    "automatic_deduplication": False,
    "expiry_days": None,
    "orphan_action": "manual_review_only",
    "corruption_action": "manual_review_only",
    "external_copies": "outside_control",
}


def _safe_child(folder: Path, name: str) -> Path | None:
    """Rejeita symlinks e qualquer resolução fora da pasta autorizada."""
    path = folder / name
    if path.is_symlink() or not path.resolve().is_relative_to(folder.resolve()):
        return None
    return path


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while block := source.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def _metadata(folder: Path, export_id: str) -> tuple[dict | None, str | None]:
    path = _safe_child(folder, export_id + ".json")
    if path is None:
        return None, "unsafe_link"
    try:
        if not path.is_file():
            return None, "missing_manifest"
        if path.stat().st_size > _MAX_META_BYTES:
            return None, "invalid_manifest"
        meta = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(meta, dict):
            return None, "invalid_manifest"
        if (
            meta.get("export_id") != export_id
            or not isinstance(meta.get("quote_id"), str)
            or not isinstance(meta.get("owner_id"), str)
            or not meta["quote_id"]
            or not meta["owner_id"]
            or meta.get("format") not in ("pdf", "docx")
            or type(meta.get("revision")) is not int
            or meta["revision"] < 0
            or not isinstance(meta.get("created_at"), str)
            or not isinstance(meta.get("snapshot_sha256"), str)
            or not _SHA256.fullmatch(meta["snapshot_sha256"])
            or not isinstance(meta.get("file_sha256"), str)
            or not _SHA256.fullmatch(meta["file_sha256"])
            or type(meta.get("retention_policy_version", 0)) is not int
            or meta.get("retention_policy_version", 0) < 0
        ):
            return None, "invalid_manifest"
        if export_directory(folder.parent.parent, meta["quote_id"]) != folder:
            return None, "invalid_manifest"
        return meta, None
    except (OSError, ValueError, UnicodeError, TypeError):
        return None, "invalid_manifest"


def _state(
    folder: Path,
    meta: dict,
    current: dict[str, Any] | None,
) -> str:
    if meta.get("retention_policy_version", 0) not in (0, RETENTION_POLICY_VERSION):
        return "unsupported_policy"
    name = meta["export_id"] + "." + meta["format"]
    path = _safe_child(folder, name)
    if path is None:
        return "unsafe_link"
    try:
        if not path.is_file():
            return "missing_file"
        if path.stat().st_size > _MAX_BYTES_VERIFY:
            return "requires_manual_verification"
        if _sha256_file(path) != meta["file_sha256"]:
            return "tampered"
    except OSError:
        return "unreadable_file"
    if current is None:
        return "orphan_quote"
    if current.get("reconciled") is not True:
        return "unreconciled_source"
    if current["revision"] != meta["revision"]:
        return "stale_revision"
    if snapshot_digest(current) != meta["snapshot_sha256"]:
        return "stale_snapshot"
    return "current"


def _one_folder(
    folder: Path,
    *,
    owner_id: str | None,
    resolver,
    limit: int,
) -> tuple[list[dict[str, Any]], bool]:
    """Nunca divulga metadados sem dono confiável a outra conta."""
    rows: list[dict[str, Any]] = []
    truncated = False
    if not folder.is_dir() or folder.is_symlink():
        return rows, False
    ids: set[str] = set()
    untracked: set[tuple[str, str]] = set()
    inspected = 0
    try:
        for file in folder.iterdir():
            inspected += 1
            if inspected > limit:
                truncated = True
                break
            if not file.is_file() and not file.is_symlink():
                continue
            if file.suffix == ".json" and _EXPORT_ID.fullmatch(file.stem):
                ids.add(file.stem)
            elif file.suffix in (".pdf", ".docx") and _EXPORT_ID.fullmatch(file.stem):
                untracked.add((file.stem, file.suffix[1:]))
    except OSError:
        return [], True
    for export_id in sorted(ids):
        meta, error = _metadata(folder, export_id)
        if meta is None:
            # Sem dono validado: só um inventário administrativo pode ver isto.
            if owner_id is None:
                rows.append({"export_id": export_id, "status": error, "review_only": True})
            continue
        if owner_id is not None and meta["owner_id"] != owner_id:
            continue
        current = resolver(meta["quote_id"])
        status = _state(folder, meta, current)
        rows.append(
            {
                "export_id": export_id,
                "quote_id": meta["quote_id"],
                "owner_id": meta["owner_id"],
                "format": meta["format"],
                "revision": meta["revision"],
                "created_at": meta["created_at"],
                "retention_policy_version": meta.get("retention_policy_version", 0),
                "snapshot_sha256": meta["snapshot_sha256"],
                "file_sha256": meta["file_sha256"],
                "status": status,
                "review_only": status != "current",
            }
        )
        untracked.discard((export_id, meta["format"]))
    if owner_id is None:
        for export_id, kind in sorted(untracked):
            if export_id not in ids:
                rows.append(
                    {
                        "export_id": export_id,
                        "format": kind,
                        "status": "untracked_document",
                        "review_only": True,
                    }
                )
    return rows, truncated


def _duplicates(rows: list[dict[str, Any]]) -> None:
    groups: dict[tuple[str, str, str, str, str], str] = {}
    for row in sorted(rows, key=lambda item: (item.get("created_at", ""), item["export_id"])):
        if row["status"] not in ("current", "stale_revision", "stale_snapshot", "orphan_quote"):
            continue
        key = (
            row["quote_id"],
            row["owner_id"],
            row["format"],
            row["snapshot_sha256"],
            row["file_sha256"],
        )
        if key in groups:
            row["duplicate_of"] = groups[key]
        else:
            groups[key] = row["export_id"]


def _result(rows: list[dict[str, Any]], truncated: bool, *, limit: int, offset: int) -> dict:
    _duplicates(rows)
    rows.sort(key=lambda item: (item.get("created_at", ""), item["export_id"]), reverse=True)
    counts = dict(sorted(Counter(item["status"] for item in rows).items()))
    return {
        "policy": dict(RETENTION_POLICY_V1),
        "items": rows[offset : offset + limit],
        "scanned": len(rows),
        "status_counts": counts,
        "truncated": truncated,
        "offset": offset,
        "limit": limit,
        "next_offset": offset + limit if offset + limit < len(rows) else None,
        "dry_run_only": True,
    }


def _bounds(limit: int, offset: int) -> tuple[int, int]:
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("Limite do inventário deve estar entre 1 e 100.")
    if type(offset) is not int or offset < 0 or offset > 10000:
        raise ValueError("Offset do inventário inválido.")
    return limit, offset


def quote_history(
    data_dir: Path,
    quote_id: str,
    *,
    owner_id: str,
    current: dict[str, Any],
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Histórico por proposta visível apenas ao mesmo dono dos manifestos."""
    limit, offset = _bounds(limit, offset)
    folder = export_directory(data_dir, quote_id)
    if folder.parent.is_symlink():
        return _result([], True, limit=limit, offset=offset)
    rows, truncated = _one_folder(
        folder,
        owner_id=owner_id,
        resolver=lambda matched_id: current if matched_id == quote_id else None,
        limit=_MAX_SCAN,
    )
    # Metadados de outra proposta não podem ser retornados por este endpoint.
    rows = [row for row in rows if row.get("quote_id") == quote_id]
    return _result(rows, truncated, limit=limit, offset=offset)


def audit_quote_exports(
    data_dir: Path,
    *,
    resolver,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """Inventário global apenas para administrador autorizado, sem modificar arquivos."""
    limit, offset = _bounds(limit, offset)
    root = Path(data_dir).resolve() / "quote_exports"
    if not root.is_dir() or root.is_symlink():
        return _result([], False, limit=limit, offset=offset)
    rows: list[dict] = []
    truncated = False
    inspected = 0
    try:
        for folder in root.iterdir():
            inspected += 1
            if inspected > _MAX_FOLDERS or len(rows) >= _MAX_SCAN:
                truncated = True
                break
            if folder.is_symlink() or not folder.is_dir():
                continue
            if not re.fullmatch(r"[0-9a-f]{32}", folder.name):
                continue
            entries, partial = _one_folder(
                folder,
                owner_id=None,
                resolver=resolver,
                limit=min(_MAX_SCAN, _MAX_SCAN - len(rows)),
            )
            rows.extend(entries)
            truncated = truncated or partial
    except OSError:
        truncated = True
    return _result(rows, truncated, limit=limit, offset=offset)
