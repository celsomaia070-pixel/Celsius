"""Preparação offline de E1: cópia revisável, legado local e recuperação conjunta.

Não é ferramenta do LLM. Não substitui a instalação ativa nem transfere dados
para contas. O operador deve parar os escritores antes de preparar o conjunto.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
from typing import Any

from core.file_security import (
    restrict_private_directory,
    validate_managed_path,
)
from core.json_persistence import atomic_write_json, read_json
from core.sqlite_store import (
    connect,
    copy_database,
    init_schema,
    migrate_inventory_json,
    readonly_uri,
)

_DATABASE_SUFFIXES = {".db", ".sqlite", ".sqlite3"}
_TERMINAL = {"completed", "failed", "cancelled"}
_MANIFEST = "manifest.json"
_EXCLUDED_DATA_DIRS = {"cache", "enterprise_baselines"}
_ACTIVE_DATABASES = (
    "agent_tasks.db",
    "agent_runs.db",
    "tool_approvals.db",
    "whatsapp/inbox.sqlite3",
    "whatsapp/outbox.db",
)
_REASON = "Interrompida na migração E1.4; crie um novo pedido após revisar os efeitos anteriores."


def _checked(path: Path) -> Path:
    # Não seguir junctions/symlinks: a cópia não deve incorporar arquivos de fora do conjunto.
    path = Path(path).absolute()
    for component in (path, *path.parents):
        if component.is_symlink() or getattr(component, "is_junction", lambda: False)():
            raise PermissionError("Links de arquivos/diretórios não são aceitos na migração.")
    return validate_managed_path(path, data_root=path.parent)


def _relative(root: Path, name: str) -> Path:
    parts = PurePosixPath(name).parts
    if (
        not parts
        or name != "/".join(parts)
        or any(part in {".", ".."} or ":" in part or "\\" in part for part in parts)
        or PurePosixPath(name).is_absolute()
    ):
        raise ValueError("Caminho inválido no manifesto.")
    return _checked(validate_managed_path(root.joinpath(*parts), data_root=root))


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _transient(path: Path) -> bool:
    return path.name.endswith(".lock") or any(
        path.name.endswith(suffix + "-shm") for suffix in _DATABASE_SUFFIXES
    )


def _wal(path: Path) -> bool:
    return any(path.name.endswith(suffix + "-wal") for suffix in _DATABASE_SUFFIXES)


def _entry(path: Path, *, verify: bool = True) -> dict:
    stat = path.stat()
    result: dict[str, Any] = {"size": stat.st_size, "mtime_ns": stat.st_mtime_ns}
    if verify:
        result["sha256"] = _sha256(path)
    if path.suffix.lower() in _DATABASE_SUFFIXES:
        with closing(sqlite3.connect(readonly_uri(path), uri=True)) as db:
            if verify and db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Banco corrompido; migração interrompida.")
            tables = [
                row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
            ]
            result["tables"] = {
                table: db.execute(
                    'SELECT COUNT(*) FROM "' + table.replace('"', '""') + '"'  # nosec B608
                ).fetchone()[0]
                for table in sorted(tables)
            }
            if not verify:
                return result
            logical = hashlib.sha256()
            for table in sorted(tables):
                quoted = '"' + table.replace('"', '""') + '"'
                columns = [row[1] for row in db.execute(f"PRAGMA table_info({quoted})")]
                order = ",".join('"' + name.replace('"', '""') + '"' for name in columns)
                logical.update(table.encode("utf-8"))
                for row in db.execute(f"SELECT * FROM {quoted} ORDER BY {order}"):  # nosec B608
                    logical.update(repr(tuple(row)).encode("utf-8"))
                    logical.update(b"\n")
            result["logical_sha256"] = logical.hexdigest()
    return result


def sources_from_settings(settings) -> dict[str, Path]:
    """Inclui arquivos configurados que podem estar fora de data/, sem ler modelos."""
    return {
        "data": Path(settings.data_dir),
        "inventory": Path(settings.inventory_file),
        "memory": Path(settings.memorias_file),
        "preferences": Path(settings.local_preferences_file),
        "profile": Path(settings.customer_profile_file),
        "legacy_chats": Path(settings.chats_file),
        "environment": Path(settings.base_dir) / ".env",
    }


def _walk_data(source: Path):
    for directory, directories, files in os.walk(source, followlinks=False):
        if Path(directory) == source:
            directories[:] = [name for name in directories if name not in _EXCLUDED_DATA_DIRS]
        for name in (*directories, *files):
            yield Path(directory) / name


def _source_files(sources: dict[str, Path]) -> dict[str, Path]:
    if "data" not in sources:
        raise ValueError("A raiz de dados é obrigatória.")
    data_root = _checked(sources["data"])
    files = {}
    for alias, source in sources.items():
        if not re.fullmatch(r"[a-z][a-z0-9_]*", alias):
            raise ValueError("Nome de origem inválido.")
        source = _checked(source)
        if alias == "data":
            if not source.is_dir():
                raise ValueError("A pasta de dados não existe.")
            candidates = _walk_data(source)
        else:
            if source.is_relative_to(data_root):
                continue
            if source.is_dir():
                raise ValueError("Origens adicionais devem ser arquivos configurados.")
            db = source.with_suffix(".db")
            candidates = (source, db, Path(str(db) + "-wal"))
        for item in candidates:
            if alias == "data" and item.relative_to(source).parts[0] in _EXCLUDED_DATA_DIRS:
                continue
            item = _checked(item)
            if item.is_file() and not _transient(item):
                relative = item.relative_to(source if alias == "data" else source.parent)
                files[f"{alias}/{relative.as_posix()}"] = item
    return files


def _catalog(files: dict[str, Path]) -> dict[str, dict]:
    return {key: _entry(path) for key, path in sorted(files.items())}


def plan_migration(sources: dict[str, Path]) -> dict:
    """Simulação somente de leitura; a saída não contém mensagens ou credenciais."""
    entries = {key: _entry(path, verify=False) for key, path in _source_files(sources).items()}
    return {
        "policy": "legacy_stays_local",
        "files": len(entries),
        "bytes": sum(entry["size"] for entry in entries.values()),
        "databases": [
            {"source": key.split("/", 1)[0], "tables": entry["tables"]}
            for key, entry in entries.items()
            if "tables" in entry
        ],
        "required": "Parar desktop, web, companion e ponte WhatsApp antes de preparar.",
        "activation": "Não automática; nenhuma aprovação ou tarefa pendente será reexecutada.",
        "excluded_data_directories": sorted(_EXCLUDED_DATA_DIRS),
    }


def _copy_files(files: dict[str, Path], root: Path) -> None:
    if not restrict_private_directory(root):
        raise PermissionError("Não foi possível proteger a raiz da cópia.")
    for key, source in sorted(files.items()):
        if _wal(source):
            # O backup SQLite incorpora o WAL. Copiá-lo depois reaplicaria transações antigas.
            continue
        target = _relative(root, key)
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix.lower() in _DATABASE_SUFFIXES:
            copy_database(source, target, data_root=root)
        else:
            shutil.copy2(source, target)
            # copy2 não copia ACL: arquivos novos herdam a raiz privada (OI/CI).
            # Evita dois processos whoami/icacls por arquivo em sessões WhatsApp grandes.
            target.chmod(0o600)
            with target.open("r+b") as stream:
                os.fsync(stream.fileno())


def _tree(root: Path) -> dict[str, Path]:
    files = {}
    for path in root.rglob("*"):
        if _transient(path):
            continue
        checked = _checked(path)
        if checked.is_file():
            files[path.relative_to(root).as_posix()] = checked
    return files


def _object(path: Path) -> dict:
    value = read_json(_checked(path), None)
    if not isinstance(value, dict):
        raise ValueError("Registro estruturado inválido; original preservado.")
    return value


def _local_owner(path: Path) -> None:
    value = _object(path)
    if not value.get("owner_id"):
        value["owner_id"] = "local"
        atomic_write_json(path, value)


def _suspend_checkpoint(value: dict) -> None:
    value["authorization_closed"] = True
    if value.get("status", "created") not in _TERMINAL:
        value.update(status="cancelled", error=_REASON)
    for step in value.get("steps", []):
        if isinstance(step, dict) and step.get("approval_code"):
            step.update(approval_expires=0, expires=0, status="cancelled")


def _suspend_database(path: Path) -> None:
    with connect(path, exact_path=True) as db:
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table in ("agent_tasks", "agent_runs"):
            if table not in tables:
                continue
            for row in db.execute(f"SELECT id, checkpoint FROM {table}").fetchall():  # nosec B608
                value = json.loads(row["checkpoint"])
                if not isinstance(value, dict):
                    raise ValueError("Checkpoint inválido; candidato não preparado.")
                _suspend_checkpoint(value)
                db.execute(
                    f"UPDATE {table} SET checkpoint=? WHERE id=?",  # nosec B608
                    (json.dumps(value, ensure_ascii=False), row["id"]),
                )
                if table == "agent_runs":
                    db.execute(
                        "UPDATE agent_runs SET status=? WHERE id=?", (value["status"], row["id"])
                    )
        if "tool_approvals" in tables:
            db.execute("UPDATE tool_approvals SET expires=0")
        if "inbox" in tables:
            db.execute(
                "UPDATE inbox SET state='interrupted' WHERE state IN ('queued','running','dispatching')"
            )
        if "confirmations" in tables:
            db.execute(
                "UPDATE confirmations SET state='cancelled',expires=0 WHERE state IN ('pending','sending')"
            )
        if "deliveries" in tables:
            db.execute(
                "UPDATE deliveries SET state='cancelled' WHERE state IN ('queued','sending','uncertain','failed')"
            )


def _prepare_candidate(root: Path, sources: dict[str, Path]) -> None:
    data = root / "data"
    for path in data.glob("conversations/*.json"):
        _local_owner(path)
    for path in data.glob("conversations/*/versions/v*.json"):
        _local_owner(path)
    for path in data.glob("chat_outputs/*.json"):
        _local_owner(path)
    for path in data.glob("chat_outputs/*"):
        if (
            re.fullmatch(r"[a-f0-9]{32}", path.stem)
            and path.suffix != ".json"
            and not path.with_suffix(".json").exists()
        ):
            atomic_write_json(path.with_suffix(".json"), {"owner_id": "local", "name": path.name})
    schedules = data / "agent_schedules.json"
    if schedules.exists():
        values = read_json(schedules, None)
        if not isinstance(values, list) or any(not isinstance(item, dict) for item in values):
            raise ValueError("Agendamentos inválidos; candidato não preparado.")
        for item in values:
            item["owner_id"] = item.get("owner_id") or "local"
            item["enabled"] = False
        atomic_write_json(schedules, values)
    config = data / "whatsapp/connection.json"
    if config.exists():
        value = _object(config)
        value["enabled"] = False
        conversation = value.get("conversation_id")
        if conversation:
            path = _relative(data, f"conversations/{conversation}.json")
            if not path.exists() or _object(path).get("owner_id", "local") != value.get("owner_id"):
                # Não transferir o histórico local; o canal criará sua própria conversa.
                value["conversation_id"] = ""
                value["migration_conversation_reset"] = True
        atomic_write_json(config, value)
    tokens = data / "auth_tokens.json"
    if tokens.exists():
        _object(tokens)
        atomic_write_json(tokens, {})
    devices = data / "device_access.db"
    if devices.exists():
        with connect(devices) as database:
            if database.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("Cadastro de dispositivos incompatível; candidato não preparado.")
            database.execute("DELETE FROM device_pairings")
            database.execute("UPDATE devices SET revoked_at=? WHERE revoked_at=0", (time.time(),))
    for name in _ACTIVE_DATABASES:
        path = _relative(data, name)
        if path.exists():
            _suspend_database(path)

    # Migra as fontes empresariais na cópia, antes de a consulta seletiva do chat ocorrer.
    from core.business_records import BusinessRecordService
    from core.suppliers import SupplierService

    settings = SimpleNamespace(data_dir=data)
    BusinessRecordService(settings=settings)
    SupplierService(settings=settings)
    for alias, migrate in (("inventory", migrate_inventory_json), ("memory", None)):
        source = sources.get(alias)
        if source is None:
            continue
        source = Path(source).resolve()
        relative = (
            source.relative_to(Path(sources["data"]).resolve())
            if source.is_relative_to(Path(sources["data"]).resolve())
            else Path(source.name)
        )
        target = (
            root
            / ("data" if source.is_relative_to(Path(sources["data"]).resolve()) else alias)
            / relative
        )
        existing_db = target.with_suffix(".db").exists()
        if not target.exists() and not existing_db:
            continue
        with connect(target) as db:
            init_schema(db)
            if migrate is not None:
                migrate(target, db)
            elif not existing_db:
                from core.sqlite_store import migrate_memories_json

                if not isinstance(read_json(target, None), list):
                    raise ValueError("Memórias legadas inválidas; candidato não preparado.")
                migrate_memories_json(target, db)
                # O importador antigo guardava só texto/data. Preservar a origem dos fatos.
                for index, memory in enumerate(read_json(target, []), start=1):
                    if isinstance(memory, dict):
                        db.execute(
                            "UPDATE memories SET origem=?,conversation_id=? WHERE id=?",
                            (
                                str(memory.get("origem") or "usuario"),
                                str(memory.get("conversation_id") or ""),
                                index,
                            ),
                        )


def _review_candidate(root: Path) -> dict:
    """Conferência de vínculos; só contagens, sem títulos/conteúdo no relatório."""
    data = root / "data"
    owners = {
        path.stem: _object(path).get("owner_id", "local")
        for path in data.glob("conversations/*.json")
    }
    accounts = {
        path.stem for path in data.glob("users/*.json") if not _object(path).get("_deleted")
    }
    orphan_owners = sum(owner != "local" and owner not in accounts for owner in owners.values())
    mismatched_versions = 0
    for path in data.glob("conversations/*/versions/v*.json"):
        conversation = path.parent.parent.name
        if (
            conversation not in owners
            or _object(path).get("owner_id", "local") != owners[conversation]
        ):
            mismatched_versions += 1
    dangling_tasks = 0
    for name in ("agent_tasks.db", "agent_runs.db"):
        path = data / name
        if not path.exists():
            continue
        table = Path(name).stem
        with closing(sqlite3.connect(readonly_uri(path), uri=True)) as db:
            for (scope,) in db.execute(f"SELECT scope FROM {table}"):  # nosec B608
                owner, _, conversation = scope.partition(":")
                if not conversation:
                    owner, conversation = "local", scope
                if owners.get(conversation) != owner:
                    dangling_tasks += 1
    dangling_schedules = sum(
        owners.get(item.get("scope")) != item.get("owner_id", "local")
        for item in read_json(data / "agent_schedules.json", [])
    )
    channel = read_json(data / "whatsapp/connection.json", {})
    return {
        "conversations": len(owners),
        "orphan_account_owners": orphan_owners,
        "mismatched_versions": mismatched_versions,
        "dangling_task_scopes": dangling_tasks,
        "dangling_schedule_scopes": dangling_schedules,
        "whatsapp_conversation_reset": bool(channel.get("migration_conversation_reset")),
        "requires_review": bool(
            orphan_owners or mismatched_versions or dangling_tasks or dangling_schedules
        ),
        "runtime_paths": "Revisar caminhos absolutos e raízes antes da ativação; cópia não é instalação ativa.",
    }


def prepare_migration(
    sources: dict[str, Path], bundle: Path, *, writers_stopped: bool = False
) -> dict:
    """Cria backup e candidato novos; falha deixa o original e a cópia parcial intactos."""
    if not writers_stopped:
        raise ValueError("É necessário confirmar a parada de todos os escritores.")
    bundle = _checked(bundle)
    for alias, source in sources.items():
        source = _checked(source)
        overlaps = source.is_relative_to(bundle) or bundle == source
        if alias == "data":
            overlaps = overlaps or bundle.is_relative_to(source)
        if overlaps:
            raise ValueError("O destino deve ficar separado das origens.")
    files = _source_files(sources)
    before = _catalog(files)
    bundle.mkdir(parents=True, exist_ok=False)
    if not restrict_private_directory(bundle):
        raise PermissionError("Não foi possível proteger o conjunto; nenhuma cópia iniciada.")
    manifest = {
        "version": 1,
        "state": "preparing",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "policy": "legacy_stays_local",
        "sources": {alias: str(_checked(path)) for alias, path in sources.items()},
        "source_before": before,
        "excluded_data_directories": sorted(_EXCLUDED_DATA_DIRS),
    }
    atomic_write_json(bundle / _MANIFEST, manifest)
    try:
        _copy_files(files, bundle / "backup")
        backup = _catalog(_tree(bundle / "backup"))
        for name, entry in backup.items():
            field = "logical_sha256" if "tables" in entry else "sha256"
            if entry[field] != before[name][field]:
                raise RuntimeError("A cópia não corresponde à origem revisada.")
        _copy_files(_tree(bundle / "backup"), bundle / "candidate")
        _prepare_candidate(bundle / "candidate", sources)
        if _catalog(_source_files(sources)) != before:
            raise RuntimeError(
                "A origem mudou durante a cópia; parar escritores e preparar novamente."
            )
        manifest.update(
            state="prepared",
            backup=backup,
            candidate=_catalog(_tree(bundle / "candidate")),
            activation="manual_review_required",
            review=_review_candidate(bundle / "candidate"),
        )
        atomic_write_json(bundle / _MANIFEST, manifest)
        verify_bundle(bundle)
    except BaseException:
        manifest["state"] = "failed"
        atomic_write_json(bundle / _MANIFEST, manifest)
        raise
    candidate = manifest.get("candidate")
    if not isinstance(candidate, dict):
        raise ValueError("Manifesto de arquivos candidatos inválido.")
    return {"state": "prepared", "policy": manifest["policy"], "files": len(candidate)}


def _verify_parts(bundle: Path, parts: tuple[str, ...]) -> None:
    bundle = _checked(bundle)
    manifest = _object(bundle / _MANIFEST)
    if (
        manifest.get("version") != 1
        or manifest.get("state") != "prepared"
        or manifest.get("policy") != "legacy_stays_local"
    ):
        raise ValueError("Manifesto não preparado ou incompatível.")
    for part in parts:
        expected = manifest.get(part)
        if not isinstance(expected, dict) or any(
            not isinstance(entry, dict) for entry in expected.values()
        ):
            raise ValueError("Inventário do conjunto inválido.")
        files = {name: _relative(bundle / part, name) for name in expected}
        if set(_tree(bundle / part)) != set(files):
            raise ValueError("Arquivos do conjunto divergem do manifesto.")
        actual = _catalog(files)
        if any(
            any(
                actual[name].get(field) != entry.get(field)
                for field in ("sha256", "size", "tables", "logical_sha256")
            )
            for name, entry in expected.items()
        ):
            raise ValueError("Integridade do conjunto divergente; não ativar/restaurar.")


def verify_bundle(bundle: Path) -> dict:
    """Detecta corrupção, arquivos acrescentados e caminhos inseguros no conjunto."""
    _verify_parts(bundle, ("backup", "candidate"))
    return {
        "state": "verified",
        "policy": "legacy_stays_local",
        "activation": "manual_review_required",
    }


def restore_backup(bundle: Path, destination: Path, *, backup_only: bool = False) -> dict:
    """Demonstra a recuperação inteira em pasta NOVA; nunca sobrescreve bases em uso."""
    bundle = _checked(bundle)
    # Um candidato danificado não deve impedir a recuperação do original íntegro.
    # A exceção é administrativa e explícita; não certifica nem ativa o candidato.
    if backup_only:
        _verify_parts(bundle, ("backup",))
    else:
        verify_bundle(bundle)
    destination = _checked(destination)
    manifest = _object(bundle / _MANIFEST)
    boundaries = [bundle, Path(manifest["sources"]["data"])]
    if any(
        destination.is_relative_to(path) or path.is_relative_to(destination) for path in boundaries
    ) or any(Path(value).is_relative_to(destination) for value in manifest["sources"].values()):
        raise ValueError("A recuperação deve ficar separada do conjunto e das origens.")
    destination.mkdir(parents=True, exist_ok=False)
    if not restrict_private_directory(destination):
        raise PermissionError("Não foi possível proteger a recuperação; nenhuma cópia iniciada.")
    files = _tree(bundle / "backup")
    _copy_files(files, destination)
    actual = _catalog(_tree(destination))
    for name, entry in manifest["backup"].items():
        if actual[name].get("logical_sha256") != entry.get("logical_sha256"):
            raise ValueError("Recuperação SQLite divergente.")
        if "tables" not in entry and actual[name]["sha256"] != entry["sha256"]:
            raise ValueError("Recuperação de arquivos divergente.")
    evidence = {
        "state": "verified",
        "activation": "forbidden",
        "policy": "original_backup_not_candidate",
    }
    result = {"state": "recovered", "files": len(actual), "activation": "forbidden"}
    if backup_only:
        evidence["verification_scope"] = "backup_only"
        result["verification_scope"] = "backup_only"
    atomic_write_json(destination / "recovery.json", evidence)
    return result
