"""Small, dependency-free primitives for durable local JSON persistence."""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from typing import Any

from core.file_security import restrict_private_file

_LOCKS_GUARD = threading.Lock()
_PATH_LOCKS: dict[Path, threading.RLock] = {}


def _process_lock(path: Path) -> threading.RLock:
    resolved = path.resolve()
    with _LOCKS_GUARD:
        return _PATH_LOCKS.setdefault(resolved, threading.RLock())


@contextmanager
def locked_path(path: Path, timeout: float = 10.0) -> Iterator[None]:
    """Lock a data path across threads and cooperating Celsius processes."""
    path = Path(path)
    lock_path = path.with_name(f"{path.name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)

    thread_lock = _process_lock(path)
    thread_deadline = time.monotonic() + timeout
    while not thread_lock.acquire(timeout=0.05):
        if time.monotonic() >= thread_deadline:
            raise TimeoutError(f"Tempo esgotado ao bloquear em processo {path.name}") from None
    try:
        with lock_path.open("a+b") as handle:
            deadline = time.monotonic() + timeout
            while True:
                try:
                    handle.seek(0)
                    if os.name == "nt":
                        import importlib

                        msvcrt = importlib.import_module("msvcrt")
                        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl

                        fcntl.flock(  # type: ignore[attr-defined]
                            handle.fileno(),
                            fcntl.LOCK_EX | fcntl.LOCK_NB,  # type: ignore[attr-defined]
                        )
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError(f"Tempo esgotado ao bloquear {path.name}") from None
                    time.sleep(0.05)

            try:
                # Windows permite bloquear além do EOF. Inicializar só sob o lock:
                # outro processo pode já ter bloqueado esse byte no arquivo vazio.
                handle.seek(0, os.SEEK_END)
                if handle.tell() == 0:
                    handle.write(b"\0")
                    handle.flush()
                yield
            finally:
                handle.seek(0)
                if os.name == "nt":
                    import importlib

                    msvcrt = importlib.import_module("msvcrt")
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)  # type: ignore[attr-defined]
    finally:
        thread_lock.release()


def read_json(path: Path, default: Any) -> Any:
    path = Path(path)
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def atomic_write_json(path: Path, data: Any) -> None:
    """Write JSON durably; callers should hold ``locked_path`` for transactions."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent, text=True
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            # O arquivo já recebe proteção enquanto é temporário, antes de expor seu conteúdo.
            restrict_private_file(tmp_name)
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        with suppress(FileNotFoundError):
            os.unlink(tmp_name)
        raise
