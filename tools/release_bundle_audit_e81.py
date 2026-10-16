"""E8.1 static release-bundle privacy audit; NO build or installation.

This preflight scans names and symlink targets only; never opens customer data,
executes the shipped application, copies models, or modifies production stores.
The existing dist may be stale and passing is not a release certification.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402

_PRIVATE_NAMES = frozenset(
    {
        ".env",
        ".env.local",
        ".env.production",
        "memorias.json",
        "memory.json",
        "chats.json",
        "inventory.json",
        "inventario.json",
        "chats.sqlite3",
        "rag_vectors.sqlite3",
        "users.sqlite3",
        "tokens.json",
        "credentials.json",
        "id_rsa",
        "id_ed25519",
        "license_private_key.pem",
        "private_key.pem",
    }
)
_PRIVATE_EXTENSIONS = (
    ".sqlite3",
    ".sqlite",
    ".db",
    ".db-wal",
    ".db-shm",
    ".key",
    ".p12",
    ".pfx",
    ".gguf",
)
_PRIVATE_ROOT_DIRS = frozenset(
    {
        "data",
        "logs",
        "backups",
        ".tmp",
        ".git",
        ".venv",
        "chroma_db",
        "conversations",
        "private",
    }
)


def safety_violations(relative_path: Path, *, thin: bool) -> list[str]:
    """Fail closed on personal stores; packaged dependency assets are permitted."""
    parts = [part.casefold() for part in relative_path.parts]
    if not parts:
        return ["invalid_empty_path"]
    name = parts[-1]
    reasons = []
    if name in _PRIVATE_NAMES or (name.startswith(".env.") and name != ".env.example"):
        reasons.append("named_private_asset")
    if name.endswith(_PRIVATE_EXTENSIONS) and (thin or not name.endswith(".gguf")):
        reasons.append("restricted_private_or_model_extension")
    if name.endswith(".pem") and ("private" in name or "secret" in name):
        reasons.append("potential_private_key")
    # Root-level data and logs indicate accidental inclusion of runtime state;
    # Python packages such as pytz/data or matplotlib/mpl-data are not customer stores.
    top = parts[1] if parts[0] == "_internal" and len(parts) > 1 else parts[0]
    if top in _PRIVATE_ROOT_DIRS:
        reasons.append("runtime_private_directory")
    if any(part in (".git", ".venv", ".tmp") for part in parts) or parts[0] == "__pycache__":
        reasons.append("development_cache_directory")
    return reasons


def audit_directory(bundle: Path, *, flavor: str = "thin") -> dict:
    """Audit existing files without changing them; reject symlinks and secrets."""
    if flavor not in {"thin", "offline"}:
        raise ValueError("Invalid package flavor.")
    if not bundle.is_dir():
        return {
            "status": "not_built",
            "ok": False,
            "reason": "distribution_directory_missing",
            "file_count": 0,
            "total_file_bytes": 0,
            "violations": [],
        }
    problems: list[dict] = []
    file_count, total_file_bytes, count_models = 0, 0, 0
    executable = bundle / "Celsius.exe"
    for root, directories, files in os.walk(bundle, followlinks=False):
        parent = Path(root)
        for name in directories + files:
            full = parent / name
            relative = full.relative_to(bundle)
            if full.is_symlink():
                problems.append(
                    {
                        "path": relative.as_posix(),
                        "reason": ["symbolic_link_not_audited"],
                    }
                )
                continue
            reasons = safety_violations(relative, thin=flavor == "thin")
            if reasons:
                problems.append({"path": relative.as_posix(), "reason": reasons})
        for name in files:
            full = parent / name
            if full.is_symlink():
                continue
            file_count += 1
            if full.suffix.lower() == ".gguf":
                count_models += 1
            total_file_bytes += full.stat().st_size
    if not executable.is_file():
        problems.append({"path": "Celsius.exe", "reason": ["required_executable_missing"]})
    return {
        "status": "checked" if executable.is_file() else "incomplete_build",
        "ok": not problems,
        "flavor": flavor,
        "file_count": file_count,
        "total_file_bytes": total_file_bytes,
        "models_found": count_models,
        "violations": problems,
        "limitations": [
            "Filename and filesystem-boundary checks only; no binary/string/secret scan.",
            "Existing dist may predate the current Git commit; no build was performed.",
            "No installer was generated, signed, installed or executed.",
            "A clean manifest alone does not prove a client-safe distributable.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-existing", action="store_true")
    parser.add_argument("--flavor", choices=("thin", "offline"), default="thin")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/E81-existing-dist-audit.json",
    )
    args = parser.parse_args()
    if not args.scan_existing:
        print("No files scanned. Pass --scan-existing to inspect only the current dist.")
        return 0
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix.lower() != ".json":
        parser.error("Output must be .json within project .tmp")
    report = audit_directory(ROOT / "dist" / "Celsius", flavor=args.flavor)
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, report)
    print(
        json.dumps(
            {
                "ok": report["ok"],
                "status": report["status"],
                "files": report["file_count"],
                "violations": len(report["violations"]),
                "output": str(output),
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
