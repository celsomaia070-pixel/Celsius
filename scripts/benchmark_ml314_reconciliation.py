"""ML.3.14: operator-facing read-only reconciliation plan, never an apply tool.

All CLI databases are invented inside .tmp/ml314. No auto-delete,
repair, reassignment, archival, or migration. Manifest fingerprints
require a fresh audit and an explicit future operator-approved workflow.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import block_network  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml313_recovery_scale import audit_read_only, fixture_source  # noqa: E402


def sha_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fp:
        while data := fp.read(1024 * 1024):
            digest.update(data)
    return digest.hexdigest()


def manifest_state(vectors: Path, ledger: Path, files_root: Path) -> str:
    """Hash both SQLite DBs and actual local source bytes: detect stale plans."""
    digest = hashlib.sha256()
    for path in (vectors, ledger):
        if path.is_symlink() or not path.is_file():
            raise ValueError("Missing/symlink SQLite")
        digest.update(bytes.fromhex(sha_file(path)))
    if files_root.exists():
        for path in sorted(files_root.iterdir(), key=lambda x: x.name):
            if path.is_symlink() or not path.is_file():
                raise ValueError("Untrusted filesystem entry")
            digest.update(path.name.encode("utf-8"))
            digest.update(bytes.fromhex(sha_file(path)))
    return digest.hexdigest()


def create_dry_run(vectors: Path, ledger: Path, root: Path, *, owner: str) -> dict:
    before = manifest_state(vectors, ledger, root)
    inventory = audit_read_only(vectors, ledger, owner, root)
    after = manifest_state(vectors, ledger, root)
    if before != after:
        raise RuntimeError("Concurrent change invalidated read-only inventory")
    if inventory["automatic_repair"] or not inventory["read_only"]:
        raise AssertionError("Auditor must remain read-only")
    unsafe = sum(
        int(v)
        for k, v in inventory.items()
        if k
        in {
            "unverified_legacy",
            "foreign_owner",
            "invalid_metadata",
            "missing_source",
            "revoked",
            "wrong_revision",
            "file_changed",
            "missing_passage_receipt",
            "different_chunk_bytes",
            "orphan_passage_receipts",
        }
    )
    return {
        "status": "manual_review_required" if unsafe else "inventory_clean",
        "snapshot_sha256": before,
        "inventory": inventory,
        "potentially_inconsistent_items": unsafe,
        "suggested_action": "review_source_and_reindex_by_verified_owner",
        "can_delete_vectors": False,
        "can_change_owners": False,
        "can_repair_ledger": False,
        "can_auto_migrate": False,
        "operator_approval_collected": False,
        "apply_supported": False,
        "pii_or_source_text_exported": False,
    }


def validate_still_current(
    plan: dict, vectors: Path, ledger: Path, root: Path, *, owner: str
) -> bool:
    """TOCTOU guard for a FUTURE operator workflow; never authorizes writes."""
    state = manifest_state(vectors, ledger, root)
    if state != plan["snapshot_sha256"]:
        return False
    return create_dry_run(vectors, ledger, root, owner=owner)["inventory"] == plan["inventory"]


def fixture(scratch: Path) -> tuple[Path, Path, Path, str]:
    from core.rag_source_provenance import sha256
    from core.vector_store import LocalVectorCollection

    cfg = settings_for(scratch)
    ledger, receipt, rows, db_path = fixture_source(cfg, record_id="valid")
    store = LocalVectorCollection(db_path)
    base = rows["metadatas"][0]
    with acting_as(receipt.owner_id):
        store.add(
            ids=["missing-receipt", "foreign", "unverified", "no-source"],
            embeddings=[[1, 0, 0, 0]] * 4,
            documents=[
                "invented missing receipt",
                "invented other owner",
                "invented legacy",
                "invented non-existing source",
            ],
            metadatas=[
                {**base, "chunk_sha256": sha256(b"invented missing receipt")},
                {**base, "owner_id": "synthetic_B"},
                {"owner_id": receipt.owner_id, "nome_doc": "invented-legacy"},
                {**base, "source_record_id": "nonexistent"},
            ],
        )
        ledger.revoke("future-tombstone")
    return db_path, ledger.path, ledger.root, receipt.owner_id


def run(scratch: Path) -> dict:
    scratch.mkdir(parents=True, exist_ok=True)
    from core.vector_store import LocalVectorCollection

    with block_network():
        v, ledger_path, root, owner = fixture(scratch)
        db_before = sha_file(v)
        ledger_before = sha_file(ledger_path)
        plan = create_dry_run(v, ledger_path, root, owner=owner)
        stable = validate_still_current(plan, v, ledger_path, root, owner=owner)
        no_mutations = db_before == sha_file(v) and ledger_before == sha_file(ledger_path)
        # Validate every kind of drift explicitly, without ever applying.
        (root / "extra-fictitious.txt").write_text("new unexpected source", encoding="utf-8")
        stale_when_file_added = not validate_still_current(plan, v, ledger_path, root, owner=owner)
        (root / "extra-fictitious.txt").unlink()
        LocalVectorCollection(v).add(
            ids=["new-row"],
            documents=["invented one more"],
            embeddings=[[1, 0, 0, 0]],
            metadatas=[{"owner_id": owner}],
        )
        stale_when_vector_updated = not validate_still_current(
            plan, v, ledger_path, root, owner=owner
        )
        return {
            "status": "read_only_plan_verified"
            if all(
                (
                    stable,
                    no_mutations,
                    stale_when_file_added,
                    stale_when_vector_updated,
                    plan["potentially_inconsistent_items"] >= 4,
                )
            )
            else "read_only_plan_failed",
            "plan": plan,
            "no_mutations_during_audit": no_mutations,
            "initial_snapshot_consistent": stable,
            "reject_changed_file_set": stale_when_file_added,
            "reject_changed_vector_db": stale_when_vector_updated,
            "automatic_repair_executed": False,
            "production_data_used": False,
        }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", action="store_true")
    p.add_argument("--output", default=".tmp/ml314/reconcile-dry-run.json")
    args = p.parse_args(argv)
    if not args.run:
        p.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml314", data_root=ROOT / ".tmp")
    report = validate_managed_path(ROOT / args.output, data_root=area)
    if report.suffix != ".json" or report.exists():
        p.error("A new report under .tmp/ml314 is required")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="reconcile-", dir=area, ignore_cleanup_errors=True
    ) as d:
        result = run(Path(d))
        atomic_write_json(report, result)
    print(
        {
            "status": result["status"],
            "inconsistent": result["plan"]["potentially_inconsistent_items"],
            "read_only": result["no_mutations_during_audit"],
            "report": str(report.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if result["status"] == "read_only_plan_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
