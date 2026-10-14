"""ML.3.18 — protected external revocation rollback audit.

The normal ledger remains vulnerable if protection is NOT configured. The
external authority is explicitly provisioned outside the RAG backup set.
Results never claim tamper-resistance against rollback of that authority too.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from core.rag_source_provenance import SourceLedger  # noqa: E402
from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml316_tenant_cache import MultiTenantCache  # noqa: E402
from scripts.benchmark_ml317_resilience import (  # noqa: E402
    backup_database,
    restore_database,
)


def protected_rollback(scratch: Path) -> dict:
    data = scratch / "restorable_data"
    anchor_root = scratch / "outside_rag_backups"
    anchor_root.mkdir(parents=True, exist_ok=True)
    authority = RevocationAuthority.provision(anchor_root, data_dir=data)
    with patch.dict(os.environ, {ENV_ROOT: str(anchor_root)}):
        fixture = tenant_fixture(data, "owner")
        ledger_before = scratch / "backups" / "ledger-before.sqlite3"
        vector_before = scratch / "backups" / "vector-before.sqlite3"
        backup_database(fixture["ledger"].path, ledger_before)
        backup_database(fixture["store"].path, vector_before)
        manager = MultiTenantCache(data, budget_bytes=30_000, max_accounts=1)
        results = {}
        try:
            with acting_as("owner"):
                results["initial_passage_valid"] = (
                    fixture["managed_id"] in manager.query(fixture["query"])["ids"]
                )
                fixture["ledger"].revoke(fixture["receipt"].record_id)
                results["external_tombstone_written"] = authority.is_revoked(
                    "owner", fixture["receipt"].record_id
                )
                results["locally_revoked"] = (
                    fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
                )
                # Backups restore BOTH original SQLite sources, leaving the
                # dedicated external authority unmodified.
                restore_database(vector_before, fixture["store"].path)
                restore_database(ledger_before, fixture["ledger"].path)
                response = manager.query(fixture["query"])
                results["rollback_blocks_passage"] = fixture["managed_id"] not in response["ids"]
                results["restored_ledger_only_looks_valid"] = not SourceLedger(
                    data
                ).source_is_revoked("record-owner")
                results["external_ledger_still_revoked"] = authority.is_revoked(
                    "owner", "record-owner"
                )
                results["source_receipt_invalid"] = not SourceLedger(data).validate_source(
                    fixture["receipt"]
                )
                results["ownership_denied_after_rollback"] = not SourceLedger(data).owns_record(
                    fixture["receipt"].record_id, fixture["receipt"].stored_filename
                )
                try:
                    SourceLedger(data).enroll(
                        fixture["receipt"].record_id,
                        fixture["receipt"].stored_filename,
                        fixture["receipt"].stored_filename,
                    )
                except PermissionError:
                    results["reenrollment_denied"] = True
                else:
                    results["reenrollment_denied"] = False
                results["cache_rebuilt"] = manager.builds >= 3
                results["tombstone_outside_restorable_data"] = not authority.path.is_relative_to(
                    data
                )
        finally:
            manager.close()

        # External file missing is never treated as an empty list of revocations.
        target = authority.path
        saved = anchor_root / "temporarily-disconnected.sqlite3"
        target.rename(saved)
        try:
            with acting_as("owner"):
                try:
                    SourceLedger(data).valid_passage(
                        fixture["managed_id"], fixture["managed_text"], {}
                    )
                except PermissionError:
                    results["unavailable_authority_fails_closed"] = True
                else:
                    results["unavailable_authority_fails_closed"] = False
                try:
                    SourceLedger(data).revoke("future-record")
                except PermissionError:
                    results["cannot_ack_revoke_without_authority"] = True
                else:
                    results["cannot_ack_revoke_without_authority"] = False
        finally:
            saved.rename(target)

        # A different user with the same record ID must not be assigned
        # the revocation as if identity came from supplied metadata.
        with acting_as("other"):
            results["owner_separation"] = not authority.is_revoked("other", "record-owner")

        # Restart of the authority object reads the same persisted marker.
        again = RevocationAuthority(anchor_root, data_dir=data)
        results["durable_after_reopen"] = again.is_revoked("owner", "record-owner")
    results["pass"] = all(
        v for key, v in results.items() if key != "restored_ledger_only_looks_valid"
    )
    # source_is_revoked already consults external authority; deliberately FALSE.
    return results


def cross_process_external(scratch: Path) -> dict:
    data = scratch / "data"
    anchor_root = scratch / "authoritative_root"
    anchor_root.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(anchor_root, data_dir=data)
    with patch.dict(os.environ, {ENV_ROOT: str(anchor_root)}):
        fixture = tenant_fixture(data, "owner")
        backup = scratch / "backups" / "before-revocation.sqlite3"
        backup_database(fixture["ledger"].path, backup)
        child_result = subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--worker",
                "revoke",
                "--scratch",
                str(scratch),
            ],
            cwd=ROOT,
            env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
            capture_output=True,
            text=True,
            timeout=35,
            check=False,
        )
        status = {"ok": child_result.returncode == 0}
        with acting_as("owner"):
            restore_database(backup, fixture["ledger"].path)
            authoritatively_denied = not SourceLedger(data).validate_source(fixture["receipt"])
            manager = MultiTenantCache(data, budget_bytes=30_000, max_accounts=1)
            try:
                cached_denied = fixture["managed_id"] not in manager.query(fixture["query"])["ids"]
            finally:
                manager.close()
        return {
            "child_revoked": status["ok"],
            "external_marker_survived_ledger_rollback": authoritatively_denied,
            "cache_denied_after_child_revocation": cached_denied,
            "pass": status["ok"] and authoritatively_denied and cached_denied,
        }


def run(scratch: Path) -> dict:
    scratch.mkdir(parents=True, exist_ok=True)
    with block_network(), sample_memory() as memory:
        started = time.perf_counter()
        protected = protected_rollback(scratch / "rollback")
        independent = cross_process_external(scratch / "independent")
        return {
            "stage": "ML.3.18",
            "status": "external_authority_synthetic_pass"
            if protected["pass"] and independent["pass"]
            else "gates_fail",
            "rollback": protected,
            "cross_process": independent,
            "wall_ms": round((time.perf_counter() - started) * 1000, 2),
            "memory": memory,
            "external_authority_required_for_rollout": True,
            "default_protection_opt_in": True,
            "production_cache_still_off": True,
            "root_backup_rollback_not_tested": True,
            "all_artifacts_temporary": True,
            "enterprise_approved": False,
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--worker", choices=("revoke",))
    parser.add_argument("--scratch")
    parser.add_argument("--output", default=".tmp/ml318/external-revocation.json")
    args = parser.parse_args(argv)
    from core.file_security import validate_managed_path

    if args.worker:
        area = validate_managed_path(ROOT / ".tmp/ml318", data_root=ROOT / ".tmp")
        if not args.scratch:
            parser.error("Worker requires sandbox")
        safe = validate_managed_path(Path(args.scratch), data_root=area)
        with acting_as("owner"):
            SourceLedger(safe / "data").revoke("record-owner")
        return 0
    if not args.run:
        parser.print_help()
        return 0
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml318", data_root=ROOT / ".tmp")
    target = validate_managed_path(ROOT / args.output, data_root=area)
    if target.suffix != ".json" or target.exists():
        parser.error("New JSON report under .tmp/ml318 only.")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="guarded-", dir=area, ignore_cleanup_errors=True
    ) as tmp:
        results = run(Path(tmp))
        atomic_write_json(target, results)
    print(
        {
            "status": results["status"],
            "rollback": results["rollback"]["pass"],
            "cross_process": results["cross_process"]["pass"],
            "output": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if results["status"] == "external_authority_synthetic_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
