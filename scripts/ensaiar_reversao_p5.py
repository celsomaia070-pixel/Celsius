"""Rehearse a verified QA-only backup/restore. Never touches production data.

Only qa-* profiles below the commercial pilot's .tmp directory are supported.
SQLite databases use the online backup API (WAL-aware); no raw WAL copies.
The restored copy is verified without overwriting any existing files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

MAX_FILES = 2000
MAX_BYTES = 80 * 1024 * 1024
SQLITE_MAGIC = b"SQLite format 3\x00"


def _safe_node(path: Path) -> bool:
    return not path.is_symlink() and not getattr(os.path, "isjunction", lambda _: False)(path)


def _check_directory_chain(worktree: Path, destination: Path) -> None:
    if not _safe_node(worktree) or not worktree.is_dir():
        raise ValueError("Worktree inseguro ou ausente.")
    relative = destination.relative_to(worktree)
    current = worktree
    for element in relative.parts:
        current = current / element
        if current.exists() and not _safe_node(current):
            raise ValueError("Redirecionamento encontrado no caminho de backup.")


def _digest(file: Path) -> str:
    with file.open("rb") as stream:
        hasher = hashlib.sha256()
        while piece := stream.read(1 << 20):
            hasher.update(piece)
    return hasher.hexdigest()


def _sqlite_backup(source: Path, destination: Path) -> None:
    if destination.exists():
        raise FileExistsError("Backup já existe; substituição proibida.")
    # mode=ro prevents the backup routine from modifying the QA source.
    with (
        closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=5)) as original,
        closing(sqlite3.connect(destination, timeout=5)) as snapshot,
    ):
        original.backup(snapshot, pages=256, sleep=0.005)


def _sqlite_valid(path: Path) -> bool:
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)) as db:
        return db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def _qa_files_without_following_links(source: Path) -> list[Path]:
    """Inspect each directory entry *before* descending, including junctions."""
    queue = [source]
    files = []
    while queue:
        folder = queue.pop()
        if not _safe_node(folder) or not folder.is_dir():
            raise ValueError("Perfil QA contém link/junção ou diretório inválido.")
        for item in folder.iterdir():
            if not _safe_node(item):
                raise ValueError("Perfil QA contém link/junção; cópia recusada.")
            if item.is_dir():
                queue.append(item)
            elif item.is_file():
                files.append(item)
            else:
                raise ValueError("Perfil QA contém item de tipo não permitido.")
    return sorted(files)


def rehearse(worktree: Path, profile: str) -> dict:
    """Create two brand-new local QA copies; never overwrite the QA source."""
    if not re.fullmatch(r"qa-[a-z0-9][a-z0-9-]{1,48}", profile):
        raise ValueError("Apenas perfis QA fictícios, sem barras ou travessia.")
    worktree = Path(worktree).absolute()
    base = worktree / ".tmp" / "implantacao-incremental"
    source = base / profile
    output_dir = base / "p5-rehearsals"
    for destination in (source, output_dir):
        _check_directory_chain(worktree, destination)
    if not source.is_dir():
        raise ValueError("Perfil QA não existe; nenhum backup criado.")
    files = _qa_files_without_following_links(source)
    if len(files) > MAX_FILES or sum(item.stat().st_size for item in files) > MAX_BYTES:
        raise ValueError("Perfil QA acima do limite; cópia parcial proibida.")
    if not files:
        raise ValueError("Perfil QA está vazio; ensaio recusado.")

    output_dir.mkdir(parents=True, exist_ok=True)
    _check_directory_chain(worktree, output_dir)
    stage = Path(tempfile.mkdtemp(prefix="p5-qa-snapshot-", dir=output_dir))
    backup = stage / "backup"
    restored = stage / "restored"
    backup.mkdir()
    restored.mkdir()
    snapshots = []
    skipped = 0
    sqlite_count = 0
    for path in files:
        if not _safe_node(path) or not path.is_file():
            raise ValueError("Origem QA mudou durante a leitura.")
        rel = path.relative_to(source)
        if path.name.endswith((".lock", "-wal", "-shm", "-journal")):
            skipped += 1
            continue
        dest = backup / rel
        target = restored / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        target.parent.mkdir(parents=True, exist_ok=True)
        before = path.stat()
        with path.open("rb") as stream:
            is_sqlite = stream.read(16) == SQLITE_MAGIC
        if is_sqlite:
            _sqlite_backup(path, dest)
            sqlite_count += 1
        else:
            shutil.copy2(path, dest, follow_symlinks=False)
            if _digest(path) != _digest(dest):
                raise ValueError("Arquivo QA alterado durante backup.")
        after = path.stat()
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError("Origem QA mudou durante backup; recomece em repouso.")
        shutil.copy2(dest, target, follow_symlinks=False)
        digest = _digest(dest)
        if digest != _digest(target):
            raise ValueError("Restauração divergiu do backup.")
        if is_sqlite and not _sqlite_valid(target):
            raise ValueError("Banco restaurado falhou PRAGMA integrity_check.")
        snapshots.append({"path": rel.as_posix(), "sha256": digest, "sqlite": is_sqlite})
    if not snapshots:
        raise ValueError("Nenhum arquivo persistente para restaurar.")
    result = {
        "schema": "celsius_p5_qa_rehearsal_1",
        "status": "pass",
        "profile": profile,
        "backup_directory": str(stage),
        "files_verified": len(snapshots),
        "sqlite_files_integrity_checked": sqlite_count,
        "volatile_files_excluded": skipped,
        "sha256_backup_equals_restore": True,
        "production_rollback_tested": False,
        "checked_at_utc": datetime.now(timezone.utc).isoformat(),
        "files": snapshots,
    }
    (stage / "verification.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return {key: value for key, value in result.items() if key != "files"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="Perfil fictício qa-*")
    args = parser.parse_args()
    worktree = Path(__file__).resolve().parents[1]
    if (
        worktree.name != "Celsius-comercial-20261106"
        or worktree.parent.as_posix().casefold() != "e:/pythonprojectcelsius"
    ):
        parser.error("O ensaio só pode ser executado no worktree comercial isolado.")
    result = rehearse(worktree, args.profile)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
