"""Projeção operacional; o diário durável reside na transação do banco/conta."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import tempfile
from contextlib import suppress
from pathlib import Path
from threading import Lock

from core.audit_log import AuditLogger
from core.file_security import restrict_private_file, validate_managed_path
from core.json_persistence import locked_path
from core.resource_access import bound_principal, current_principal

logger = logging.getLogger(__name__)
_loggers: dict[Path, AuditLogger] = {}
_lock = Lock()


def record_write(
    settings, source: str, operation: str, outcome: str = "returned", *, value=None
) -> bool:
    """Log após a chamada; 'returned' não promete validação do objetivo do usuário."""
    root = getattr(settings, "data_dir", None)
    if root is None:
        return False
    try:
        path = validate_managed_path(Path(root) / "audit.log", data_root=Path(root))
        with _lock:
            audit = _loggers.get(path)
            if audit is None:
                audit = _loggers[path] = AuditLogger(path)
        values = value.to_dict() if hasattr(value, "to_dict") else value
        resource = str(values.get("id") or "") if isinstance(values, dict) else ""
        version = (
            hashlib.sha256(
                json.dumps(values, ensure_ascii=True, sort_keys=True, default=str).encode("utf-8")
            ).hexdigest()
            if isinstance(values, dict)
            else ""
        )
        audit.record_store_write(
            actor=bound_principal().id,
            source=source,
            operation=operation,
            outcome=outcome,
            resource=resource,
            version=version,
        )
    except Exception:  # noqa: BLE001 - a gravação pode já ter sido confirmada no banco
        logger.error(
            "Auditoria indisponível: módulo=%s operação=%s; não repetir efeitos.", source, operation
        )
        return False
    return True


def rotate_projection(path: Path, archive: Path, *, data_root: Path) -> dict:
    """Rotação administrativa: arquiva primeiro; interrupção pode duplicar, nunca perder log."""
    if current_principal().role != "admin":
        raise PermissionError("A rotação da auditoria exige administrador.")
    path = validate_managed_path(path, data_root=data_root)
    archive = validate_managed_path(archive, data_root=data_root)
    if path.name not in {"audit.log", "agent_audit.jsonl"} or archive == path:
        raise ValueError("Só a projeção de auditoria pode ser rotacionada.")
    temporary: list[Path] = []
    with locked_path(path), locked_path(archive):
        if archive.exists():
            raise FileExistsError("O arquivo de histórico precisa ser novo.")
        digest = hashlib.sha256()
        size = 0
        try:
            # Ambas as substituições já têm arquivo privado e sincronizado preparado.
            for destination, copy_content in ((archive, True), (path, False)):
                fd, name = tempfile.mkstemp(prefix=".audit-", suffix=".tmp", dir=destination.parent)
                temp = Path(name)
                temporary.append(temp)
                with os.fdopen(fd, "wb") as output:
                    if not restrict_private_file(temp):
                        raise PermissionError("Não foi possível proteger o histórico de auditoria.")
                    if copy_content:
                        with path.open("rb") as source:
                            for chunk in iter(lambda: source.read(1024 * 1024), b""):
                                output.write(chunk)
                                digest.update(chunk)
                                size += len(chunk)
                    output.flush()
                    os.fsync(output.fileno())
            os.replace(temporary[0], archive)
            os.replace(temporary[1], path)
        finally:
            for temp in temporary:
                with suppress(FileNotFoundError):
                    temp.unlink()
    return {"state": "rotated", "bytes": size, "sha256": digest.hexdigest()}
