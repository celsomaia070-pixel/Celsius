"""ML.3.19 — read-only external authority preflight for a synthetic RAG root.

Dry-run only. Never imports old tombstones automatically, provisions
the authority, edits data, or approves a customer rollout.
"""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.rag_revocation_authority import RevocationAuthority  # noqa: E402


def _readonly(path: Path):
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError("Read-only ledger missing or symlink.")
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=10)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def preflight(data_dir: Path, authority_root: Path | None) -> dict:
    """Inspect only an explicitly supplied existing fixture; no side effects."""
    data_dir = Path(data_dir).absolute()
    local = data_dir / "documents" / "rag_source_ledger.sqlite3"
    report = {
        "stage": "ML.3.19",
        "mode": "read_only_dry_run",
        "authority_configured": authority_root is not None,
        "authority_available": False,
        "authority_outside_data_root": False,
        "revoked_local": 0,
        "local_revocations_missing_external": 0,
        "active_managed_records": 0,
        "ledger_sha256": None,
        "authority_sha256": None,
        "local_db_present": False,
        "automatic_sync_performed": False,
        "automatic_migration_performed": False,
        "auto_provisioned": False,
        "operator_backup_policy_confirmed": False,
        "operator_acl_confirmed": False,
        "production_approved": False,
        "issues": [],
    }
    if data_dir.is_symlink():
        report["issues"].append("Data root is symbolic")
        return report

    if not local.is_file() or local.is_symlink():
        report["issues"].append("Existing managed source ledger not accessible")
        return report
    report["local_db_present"] = True
    before = _sha256(local)
    with closing(_readonly(local)) as db:
        rows = db.execute("SELECT owner_id,record_id,revoked FROM managed_sources").fetchall()
    report["ledger_sha256"] = before
    report["revoked_local"] = sum(bool(row[2]) for row in rows)
    report["active_managed_records"] = sum(not row[2] for row in rows)

    authority = None
    if authority_root is None:
        report["issues"].append("External authority not configured")
    else:
        root = Path(authority_root).absolute()
        report["authority_outside_data_root"] = root != data_dir and not root.is_relative_to(
            data_dir
        )
        try:
            authority = RevocationAuthority(root, data_dir=data_dir)
            report["authority_available"] = True
            report["authority_sha256"] = _sha256(authority.path)
        except (OSError, ValueError, PermissionError, sqlite3.Error):
            report["issues"].append("Authority unavailable or invalid")
    if authority is not None:
        for owner, record, revoked in rows:
            if not revoked:
                continue
            try:
                if not authority.is_revoked(owner, record):
                    report["local_revocations_missing_external"] += 1
            except (OSError, ValueError, PermissionError, sqlite3.Error):
                report["issues"].append("Authority query failed")
                break
        if report["local_revocations_missing_external"]:
            report["issues"].append("Historical revocations require manual reconciliation")
        if _sha256(authority.path) != report["authority_sha256"]:
            report["issues"].append("Authority changed during dry-run")
    if _sha256(local) != before:
        report["issues"].append("Source ledger changed during dry-run")
    if not report["issues"]:
        report["issues"].append("Backup independence and host ACL need human verification")
    report["status"] = "blocked_for_operator_review"
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml319/preflight.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    import os
    import tempfile
    from unittest.mock import patch

    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json
    from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
    from scripts.benchmark_ml311_provenance import acting_as
    from scripts.benchmark_ml316_lab import tenant_fixture

    area = validate_managed_path(ROOT / ".tmp/ml319", data_root=ROOT / ".tmp")
    target = validate_managed_path(ROOT / args.output, data_root=area)
    if target.exists() or target.suffix != ".json":
        parser.error("Require new JSON report under .tmp/ml319")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="preflight-", dir=area) as directory:
        base = Path(directory)
        data_dir = base / "restorable"
        root = base / "external"
        root.mkdir()
        RevocationAuthority.provision(root, data_dir=data_dir)
        with patch.dict(os.environ, {ENV_ROOT: str(root)}):
            fixture = tenant_fixture(data_dir, "owner")
            with acting_as("owner"):
                fixture["ledger"].revoke(fixture["receipt"].record_id)
        report = preflight(data_dir, root)
        atomic_write_json(target, report)
    print(
        {
            "status": report["status"],
            "local_tombstones": report["revoked_local"],
            "missing_external": report["local_revocations_missing_external"],
            "issues": report["issues"],
            "output": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    return (
        0
        if report["local_revocations_missing_external"] == 0 and report["authority_available"]
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
