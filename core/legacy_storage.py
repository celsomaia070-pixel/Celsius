"""Detecta escritores antigos sem reler coleções privadas em cada consulta."""

from pathlib import Path


class LegacyStorageConflictError(RuntimeError):
    """As versões JSON e SQLite divergiram e precisam de revisão sem sobrescrita."""


def legacy_signature(path: Path) -> list[int] | None:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return [stat.st_size, stat.st_mtime_ns]


def require_unchanged_legacy(path: Path, expected: list[int] | None) -> None:
    # Adotar a assinatura nova esconderia dados que uma versão antiga acabou de gravar.
    if legacy_signature(path) != expected:
        raise LegacyStorageConflictError(
            "O arquivo legado mudou após a migração. O JSON e o banco foram preservados; "
            "feche as versões antigas e reconcilie as bases fora do chat antes de continuar."
        )
