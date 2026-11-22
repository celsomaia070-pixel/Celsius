"""Request-local aliases for validated attachments; aliases never grant file access."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

_ALIASES: ContextVar[dict[str, tuple[str, ...]] | None] = ContextVar(
    "attachment_aliases", default=None
)


@contextmanager
def bind_attachment_names(prompt: dict):
    from core.file_security import validate_agent_path

    aliases: dict[str, list[str]] = {}
    for item in prompt.get("documentos_anexados") or []:
        name, path = str(item.get("nome", "")), str(item.get("caminho", ""))
        if not name or not path or Path(name).name != name:
            continue
        checked = str(validate_agent_path(path))
        aliases.setdefault(name.casefold(), []).append(checked)
    token = _ALIASES.set({name: tuple(set(paths)) for name, paths in aliases.items()})
    try:
        yield
    finally:
        _ALIASES.reset(token)


def resolve_attachment_name(path: str) -> str:
    from core.file_security import validate_agent_path

    if not isinstance(path, str) or Path(path).name != path or path in {"", ".", ".."}:
        return path
    matches = (_ALIASES.get() or {}).get(path.casefold(), ())
    if len(matches) > 1:
        raise ValueError("Nome de anexo ambíguo; use o caminho exato do arquivo enviado.")
    return str(validate_agent_path(matches[0])) if matches else path


def single_attachment(suffix: str) -> str:
    paths = {path for values in (_ALIASES.get() or {}).values() for path in values}
    matches = [path for path in paths if Path(path).suffix.casefold() == suffix]
    if len(matches) != 1:
        raise ValueError(f"Selecione exatamente um anexo {suffix} para esta consulta.")
    from core.file_security import validate_agent_path

    return str(validate_agent_path(matches[0]))


def resolve_attachment_arguments(name: str, arguments: dict) -> dict:
    resolved = dict(arguments)
    for key in ("caminho", "caminho_modelo"):
        if key in resolved and not (key == "caminho" and name == "criar_editar_arquivo"):
            resolved[key] = resolve_attachment_name(resolved[key])
    if "caminhos_fontes" in resolved:
        resolved["caminhos_fontes"] = [
            resolve_attachment_name(path) for path in resolved["caminhos_fontes"]
        ]
    return resolved
