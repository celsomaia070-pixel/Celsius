"""Restaura só permissões criadas pela entrada confiável, nunca do texto do modelo."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from core.module_access import MODULE_ACCESS_NAMES, ModuleAccessDecision, ModuleAccessGrant
from core.module_access_context import (
    bind_module_access,
    current_access,
    permitted_modules,
    turn_outputs,
)
from core.operation_control import check_control


def access_scope(fallback: str) -> str:
    decision = current_access()
    return decision.grant.scope if decision is not None else fallback.strip()


def digest_proposal(tool: str, arguments: dict, authorization: dict | None) -> str:
    payload = json.dumps([tool, arguments, authorization], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def file_record(path: str, *, settings=None) -> dict:
    check_control()
    from core.file_security import validate_agent_path

    source = validate_agent_path(path, settings=settings)
    digest = hashlib.sha256()
    with source.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            check_control()
            digest.update(chunk)
    check_control()
    return {"path": str(source), "sha256": digest.hexdigest()}


def capture_access(*, mode: str = "", paths=None) -> dict | None:
    decision = current_access()
    if decision is None:
        return None
    if decision.denial:
        raise PermissionError(decision.denial)
    from core.file_security import validate_agent_path

    files = []
    candidates = decision.grant.attached_paths | turn_outputs() if paths is None else paths
    for path in sorted(candidates):
        if path == "inline-content":
            continue
        validate_agent_path(path)
        files.append(file_record(path))
    return {
        "version": 1,
        "scope": decision.grant.scope,
        "modules": sorted(decision.grant.modules),
        "files": files,
        "mode": mode,
    }


def restore_access(record: dict | None, *, settings, closed: bool = False) -> ModuleAccessDecision:
    check_control()
    parent = current_access()
    if closed:
        raise PermissionError("Autorização encerrada. Crie uma nova tarefa com acesso explícito.")
    if not isinstance(record, dict) or record.get("version") != 1:
        raise PermissionError(
            "Tarefa antiga sem autorização registrada. Crie uma nova tarefa com acesse "
            "seguido dos módulos necessários e do pedido."
        )
    if parent is None or parent.denial or record.get("scope") != parent.grant.scope:
        raise PermissionError("Sem permissão: autorização de outra identidade ou conversa.")
    modules = record.get("modules")
    if not isinstance(modules, list) or any(
        not isinstance(m, str) or m not in MODULE_ACCESS_NAMES for m in modules
    ):
        raise PermissionError("Registro de autorização inválido. Crie uma nova tarefa.")
    available = permitted_modules(settings)
    if parent.available_modules is not None:
        available &= parent.available_modules
    if not set(modules) <= available:
        raise PermissionError("Sem permissão: um módulo da tarefa não está mais disponível.")
    files = record.get("files", [])
    if not isinstance(files, list) or any(
        not isinstance(f, dict)
        or set(f) != {"path", "sha256"}
        or not isinstance(f.get("path"), str)
        or not Path(f["path"]).is_absolute()
        or not isinstance(f.get("sha256"), str)
        or len(f["sha256"]) != 64
        for f in files
    ):
        raise PermissionError("Registro de arquivos inválido. Crie uma nova tarefa.")
    paths = frozenset(str(f.get("path", "")) for f in files)
    grant = ModuleAccessGrant(parent.grant.scope, frozenset(modules), paths)
    decision = ModuleAccessDecision(
        parent.request, grant, frozenset(), frozenset(), available_modules=frozenset(available)
    )
    from core.file_security import validate_agent_path

    with bind_module_access(decision):
        for expected in files:
            path = expected.get("path", "")
            try:
                validate_agent_path(path, settings=settings)
                actual = file_record(path, settings=settings)
            except (OSError, ValueError) as exc:
                raise PermissionError(
                    "Arquivo autorizado indisponível; revise em uma nova tarefa."
                ) from exc
            if actual != expected:
                raise PermissionError("Arquivo autorizado foi alterado; revise em uma nova tarefa.")
    check_control()
    return decision
