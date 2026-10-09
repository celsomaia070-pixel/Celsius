"""Revisão administrativa de raízes e snapshot, sem ativar serviços ou dados."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from core.enterprise_migration import (
    _catalog,
    _checked,
    _object,
    _relative,
    _source_files,
    verify_bundle,
)

_FIELDS = {
    "data": "data_dir",
    "inventory": "inventory_file",
    "memory": "memorias_file",
    "legacy_chats": "chats_file",
    "preferences": "local_preferences_file",
    "profile": "customer_profile_file",
    "environment": None,
}


def review_runtime(
    sources: dict[str, Path],
    bundle: Path,
    *,
    check_sources: bool = False,
    writers_stopped: bool = False,
) -> dict:
    """Confere o conjunto e identifica todas as raízes antes de uma troca manual."""
    if check_sources and not writers_stopped:
        raise ValueError("A comparação das origens exige todos os escritores encerrados.")
    if "data" not in sources or set(sources) - _FIELDS.keys():
        raise ValueError("Mapa de origens não reconhecido.")
    bundle = _checked(bundle)
    verify_bundle(bundle)
    manifest = _object(bundle / "manifest.json")
    declared = manifest.get("sources")
    if not isinstance(declared, dict) or any(not isinstance(p, str) for p in declared.values()):
        raise ValueError("Raízes do manifesto inválidas.")
    root_match = set(sources) == set(declared) and all(
        _checked(path) == _checked(Path(declared[alias])) for alias, path in sources.items()
    )
    original_data = _checked(sources["data"])
    files = {}
    for alias, value in sources.items():
        source = _checked(value)
        inside = source.is_relative_to(original_data)
        relative = (
            "data"
            if alias == "data"
            else "data/" + source.relative_to(original_data).as_posix()
            if inside
            else alias + "/" + source.name
        )
        candidate = _relative(bundle / "candidate", relative)
        files[alias] = {
            "configuration_field": _FIELDS[alias],
            "candidate_relative_path": relative,
            "outside_original_data": not inside,
            "present": candidate.exists(),
            "sqlite_present": alias in {"inventory", "memory"}
            and candidate.with_suffix(".db").is_file(),
            "automatic_reuse": False,
        }

    freshness = {"state": "not_checked", "added": 0, "removed": 0, "changed": 0}
    if check_sources:
        expected = manifest.get("source_before")
        if not isinstance(expected, dict):
            raise ValueError("Catálogo das origens inválido.")
        actual = _catalog(_source_files(sources))
        freshness.update(
            added=len(set(actual) - set(expected)),
            removed=len(set(expected) - set(actual)),
            changed=sum(actual[name] != expected[name] for name in set(actual) & set(expected)),
        )
        freshness["state"] = "matches" if root_match and actual == expected else "diverged"
    return {
        "schema_version": 1,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "scope": "offline_runtime_review_not_functional_production_acceptance",
        "state": "reviewed" if root_match and freshness["state"] != "diverged" else "needs_review",
        "policy": "legacy_stays_local",
        "bundle_integrity": "verified",
        "configured_roots_match": root_match,
        "runtime_files": files,
        "source_freshness": freshness,
        "candidate_review": manifest["review"],
        "production_ready": False,
        "activation_performed": False,
        "remaining": ["login_permissions", "acesse_downloads", "desktop_mobile_channels"],
    }
