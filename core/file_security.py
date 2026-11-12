"""File security: path validation, allowed roots, and write confirmation."""

from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

logger = logging.getLogger(__name__)


# Global allowed roots for file operations
_allowed_roots: list[Path] = []


def set_allowed_roots(roots: list[str | Path]) -> None:
    """Set the allowed root directories for file operations."""
    global _allowed_roots
    _allowed_roots = [Path(r).resolve() for r in roots if r]


def get_allowed_roots() -> list[Path]:
    """Get the currently configured allowed roots."""
    return list(_allowed_roots)


def validate_managed_path(path: str | Path, *, data_root: Path) -> Path:
    """Validate fixed application storage under its configured data root.

    This does not change the roots available to agent file tools. The root must
    come from application settings, never from a tool or user-supplied path.
    """
    target = Path(path).resolve()
    try:
        target.relative_to(Path(data_root).resolve())
    except ValueError as exc:
        raise PermissionError("Caminho fora da pasta de dados da aplicação.") from exc
    return target


def validate_path(path: str | Path, *, allow_create: bool = False) -> Path:
    """Validate that a path is within allowed roots and not a traversal attempt.

    Args:
        path: The path to validate.
        allow_create: If True, allow the path even if it doesn't exist yet (for creation).

    Returns:
        The resolved absolute path.

    Raises:
        PermissionError: If path is outside allowed roots or contains traversal.
        FileNotFoundError: If path doesn't exist and allow_create is False.
    """
    target = Path(path).resolve()

    # Check for path traversal attempts
    try:
        target.relative_to(target.anchor)
    except ValueError as exc:
        raise PermissionError(f"Caminho inválido (travessia detectada): {path}") from exc

    # Check against allowed roots
    if not _allowed_roots:
        # If no roots configured, allow only within current working directory
        cwd = Path.cwd().resolve()
        try:
            target.relative_to(cwd)
        except ValueError as exc:
            raise PermissionError(f"Caminho fora do diretório permitido: {path}") from exc
    else:
        allowed = False
        for root in _allowed_roots:
            try:
                target.relative_to(root)
                allowed = True
                break
            except ValueError:
                continue
        if not allowed:
            roots_str = ", ".join(str(r) for r in _allowed_roots)
            raise PermissionError(f"Caminho fora das raízes permitidas ({roots_str}): {path}")

    # Check existence
    if not allow_create and not target.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    return target


def require_write_confirmation(path: str | Path, operation: str = "escrever") -> bool:
    """Check if a write operation requires explicit user confirmation.

    This is a policy function - the actual confirmation UI is handled by the caller.
    """
    # All write operations require confirmation by default
    return True


def validate_agent_path(path: str | Path, *, settings=None, write: bool = False) -> Path:
    """Apply request capabilities in addition to the agent's configured file roots."""
    from core.module_access_context import current_access, is_turn_output
    from core.module_tool_access import require_sources
    from core.settings import get_settings

    settings = settings or get_settings()
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = settings.base_dir / target
    target = target.resolve()
    decision = current_access()
    if decision is None:
        return target
    require_sources()
    parts = {part.casefold() for part in target.parts}
    forbidden = {"keys", "logs", "conversations", "backups", ".git", ".venv"}
    sensitive_names = {"celsius_settings.json", "customer_profile.json", "licenses.json"}
    private_stores = {
        Path(settings.inventory_file).resolve(),
        Path(settings.memorias_file).resolve(),
        Path(settings.data_dir / "business_records.json").resolve(),
        Path(settings.data_dir / "suppliers.json").resolve(),
        Path(settings.customer_profile_file).resolve(),
        Path(settings.local_preferences_file).resolve(),
    }
    if (
        parts & forbidden
        or target in private_stores
        or target.name.casefold() in sensitive_names
        or any(
            target.parent == store.parent
            and target.name.casefold().startswith(store.name.casefold() + ".")
            for store in private_stores
        )
        or target.name.casefold().startswith(".env")
        or target.suffix.casefold() in {".db", ".sqlite", ".sqlite3", ".pem", ".key", ".gguf"}
        or target.name.casefold().endswith(("-wal", "-shm", ".db.lock", ".embeddings_cache.npy"))
    ):
        raise PermissionError("Arquivo privado de infraestrutura: use a ferramenta do módulo.")
    exact_attachment = str(target) in decision.grant.attached_paths
    roots = [Path(settings.base_dir).resolve()]
    roots.extend(Path(root).expanduser().resolve() for root in settings.security.allowed_file_roots)
    data_root = Path(settings.data_dir).resolve()
    roots.append(data_root)
    if not exact_attachment and not any(target.is_relative_to(root) for root in roots):
        raise PermissionError("Caminho fora das pastas autorizadas.")
    if exact_attachment or is_turn_output(target):
        return target
    if target == data_root or (
        target.is_relative_to(data_root)
        and not any(
            target.is_relative_to(data_root / folder)
            for folder in ("documents/files", "reports", "agent_workspaces", "chat_outputs")
        )
    ):
        raise PermissionError("Pasta privada de infraestrutura: use a ferramenta do módulo.")
    if write and not target.exists():
        return target
    if any(
        target.is_relative_to(data_root / folder) for folder in ("agent_workspaces", "chat_outputs")
    ):
        raise PermissionError(
            "Resultado de outra tarefa: anexe o arquivo neste pedido para autorizar sua leitura."
        )
    require_sources("reports" if target.is_relative_to(data_root / "reports") else "knowledge")
    return target


def validate_consented_attachment(path: str | Path, *, approved_paths: tuple[str, ...]) -> Path:
    """Allow only the exact files selected by trusted UI code, without extending roots."""
    target = Path(path).resolve()
    approved = {Path(item).resolve() for item in approved_paths}
    if target not in approved:
        raise PermissionError("Arquivo não selecionado para este pedido.")
    if not target.is_file():
        raise FileNotFoundError("Anexo não encontrado.")
    return target


def restrict_private_file(path: str | Path) -> bool:
    """Restrict a private file when the operating system permits it.

    Local persistence must remain available even on managed Windows machines
    where account-name to SID resolution is unavailable.  Failing closed here
    would prevent the whole application from opening, so callers receive a
    boolean and the failure is recorded for diagnosis instead.
    """

    target = Path(path)
    try:
        if os.name != "nt":
            # chmod updates st_ctime on POSIX even if permissions are unchanged.
            # Repeating it on a read-only ledger lookup invalidates the
            # authenticated RAG snapshot's file-identity freshness check.
            # Keep private files at 0600 without gratuitously changing ctime.
            if (target.stat().st_mode & 0o777) != 0o600:
                target.chmod(0o600)
            return True
        target.chmod(0o600)
    except OSError as exc:
        logger.warning("Could not set basic private permissions on %s: %s", target.name, exc)
        return False

    try:
        identity = subprocess.run(
            ["whoami"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=5,
        ).stdout.strip()
        if not identity:
            raise OSError("Windows did not return the current account identity")
        result = subprocess.run(
            ["icacls", str(target), "/inheritance:r", "/grant:r", f"{identity}:(R,W)"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        logger.warning("Could not restrict %s with Windows ACLs: %s", target.name, exc)
        return False

    if result.returncode != 0:
        logger.warning(
            "Could not restrict %s with Windows ACLs: %s",
            target.name,
            result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}",
        )
        return False
    return True


def restrict_private_directory(path: str | Path) -> bool:
    """Create a directory and restrict new and existing children to this account."""
    target = Path(path)
    target.mkdir(parents=True, exist_ok=True)
    try:
        target.chmod(0o700)
    except OSError as exc:
        logger.warning("Could not set private directory permissions on %s: %s", target.name, exc)
        return False
    if os.name != "nt":
        return True
    try:
        identity = subprocess.run(
            ["whoami"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
            timeout=5,
        ).stdout.strip()
        if not identity:
            raise OSError("Windows did not return the current account identity")
        # "/T" must not be used here. Recursing applies "/inheritance:r" to child
        # files, but "(OI)(CI)F" only applies to directories, so icacls strips every
        # inherited ACE from those files and grants them nothing back, leaving files
        # that no account can read. The inheritable ACE below already covers children.
        result = subprocess.run(
            [
                "icacls",
                str(target),
                "/inheritance:r",
                "/grant:r",
                f"{identity}:(OI)(CI)F",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        logger.warning("Could not restrict directory %s with Windows ACLs: %s", target.name, exc)
        return False
    if result.returncode != 0:
        logger.warning(
            "Could not restrict directory %s with Windows ACLs: %s",
            target.name,
            result.stderr.strip() or result.stdout.strip() or f"exit code {result.returncode}",
        )
        return False
    return True
