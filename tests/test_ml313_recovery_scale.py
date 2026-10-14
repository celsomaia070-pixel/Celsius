"""ML.3.13: read-only audit, stale revisions, SQLite backup mismatch and 1,024-d scale.

Only fictional files in pytest tmp_path; no production data or downloads.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from core.rag_source_provenance import SourceLedger
from core.vector_store import LocalVectorCollection
from scripts import benchmark_ml313_recovery_scale as ml313
from scripts.benchmark_ml311_provenance import acting_as


def fixture(tmp_path):
    config = ml313.settings_for(tmp_path)
    ledger, receipt, rows, vectors = ml313.fixture_source(config)
    return config, ledger, receipt, rows, vectors


def test_audit_read_only_on_verified_source(tmp_path):
    config, ledger, receipt, rows, vectors = fixture(tmp_path)
    old_ledger_bytes = ledger.path.read_bytes()
    old_vector_bytes = vectors.read_bytes()
    report = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert report["total_vectors"] == 1
    assert report["valid_managed"] == 1
    assert report["missing_source"] == 0
    assert report["revoked"] == 0
    assert report["unverified_legacy"] == 0
    assert report["read_only"]
    assert not report["automatic_repair"]
    assert ledger.path.read_bytes() == old_ledger_bytes
    assert vectors.read_bytes() == old_vector_bytes


def test_read_only_audit_classifies_unattributed_foreign_and_missing_receipts(tmp_path):
    config, ledger, receipt, rows, vectors = fixture(tmp_path)
    collection = LocalVectorCollection(vectors)
    base = rows["metadatas"][0]
    collection.add(
        ids=["old-text", "wrong-account", "no-source", "no-receipt", "old-revision"],
        embeddings=[[1.0, 0.0, 0.0, 0.0] for _ in range(5)],
        documents=["synthetic line"] * 5,
        metadatas=[
            {"owner_id": receipt.owner_id},
            {**base, "owner_id": "other"},
            {**base, "source_record_id": "does-not-exist"},
            dict(base),
            {**base, "source_revision": 999},
        ],
    )
    report = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert report["total_vectors"] == 6
    assert report["valid_managed"] == 1
    assert report["unverified_legacy"] == 1
    assert report["foreign_owner"] == 1
    assert report["missing_source"] == 1
    assert report["missing_passage_receipt"] == 1
    assert report["wrong_revision"] == 1


def test_read_only_audit_detects_tampered_bytes_and_revocation(tmp_path):
    config, ledger, receipt, rows, vectors = fixture(tmp_path)
    collection = LocalVectorCollection(vectors)
    collection.add(
        ids=rows["ids"],
        embeddings=[[1.0, 0.0, 0.0, 0.0]],
        documents=["TAMPERED_VECTORS"],
        metadatas=rows["metadatas"],
    )
    tampered = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert tampered["different_chunk_bytes"] == 1
    (ledger.root / receipt.stored_filename).write_text("SOURCE_CHANGED", encoding="utf-8")
    file_changed = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert file_changed["file_changed"] == 1
    with acting_as(receipt.owner_id):
        ledger.revoke(receipt.record_id)
    revoked = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert revoked["revoked"] == 1
    assert revoked["valid_managed"] == 0


def test_receipt_missing_and_orphan_passage_detected(tmp_path):
    config, ledger, receipt, rows, vectors = fixture(tmp_path)
    with acting_as(receipt.owner_id):
        ledger.register_passages(
            receipt,
            [
                (rows["ids"][0], rows["documents"][0], None, None),
                ("phantom-pass", "TEXT_ONLY_IN_LEDGER", None, None),
            ],
        )
    r = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert r["orphan_passage_receipts"] == 1
    assert r["valid_managed"] == 1
    with ledger._connect() as conn:
        conn.execute("DELETE FROM managed_passages")
    missing = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    assert missing["missing_passage_receipt"] == 1


def test_read_only_rejects_missing_file_and_symlink(tmp_path):
    with pytest.raises(FileNotFoundError):
        ml313.read_only(tmp_path / "missing.sqlite3")
    real = tmp_path / "real.sqlite3"
    conn = sqlite3.connect(real)
    conn.close()
    link = tmp_path / "link.sqlite3"
    try:
        link.symlink_to(real)
    except (NotImplementedError, OSError):
        pytest.skip("Symlink requires elevated privileges on Windows")
    with pytest.raises(FileNotFoundError):
        ml313.read_only(link)


def test_revision_race_stale_registration_fails_closed(tmp_path):
    result = ml313.revision_probe(tmp_path / "revisions")
    assert result["pass"]
    assert result["latest_revision"] == 2
    assert result["stale_revision_blocked_after_validation_race"]
    assert result["old_receipt_denied"]
    assert result["new_receipt_valid"]


def test_backup_restore_and_mismatched_restore_are_isolated(tmp_path):
    result = ml313.restore_probe(tmp_path / "backup")
    assert result["pass"], result
    assert result["consistent_backup_recovers_authentic_passage"]
    assert result["old_vectors_after_tombstone_hidden"]
    assert result["revoked_vectors_detected_read_only"]
    assert result["out_of_sync_file_and_ledger_hidden"]
    assert result["changed_file_detected_read_only"]
    assert result["missing_receipt_vector_detected_read_only"]
    assert result["orphan_vector_denied_by_real_rag"]
    assert result["read_only_inventory"]["before_backup"]["missing_passage_receipt"] == 1


@pytest.mark.parametrize(
    ("arr", "percentile", "expect"),
    [
        ([1, 2, 3, 4, 5, 6, 7], 50, 4),
        ([1, 2, 3, 4, 5, 6, 7], 95, 7),
        ([4, 3, 2, 1], 50, 2),
    ],
)
def test_nearest_rank_percentile(arr, percentile, expect):
    assert ml313.percentile_nearest(arr, percentile) == expect


def test_synthetic_batch_scale_has_precise_dimensions(tmp_path):
    results = ml313.scale_probe(
        tmp_path / "scale", volumes=(150, 400), dimension=1024, query_runs=3
    )
    assert [r["chunks"] for r in results] == [150, 400]
    for r in results:
        assert r["dimension"] == 1024
        assert r["float32_bytes_per_vector"] == 4096
        assert r["query_runs"] == 3
        assert r["retrieval_p95_nearest_rank_ms"] >= r["retrieval_p50_ms"]
        assert r["sqlite_file_bytes"] > r["chunks"] * 4096
        assert not r["model_embedding_inference_included"]
        assert not r["bm25_and_generation_included"]


def test_cli_opt_in_and_report_restricted_to_research_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(ml313, "ROOT", tmp_path)
    assert ml313.main([]) == 0
    with pytest.raises(PermissionError):
        ml313.main(["--run", "--output", "C:/outside/report.json"])
    folder = tmp_path / ".tmp/ml313"
    folder.mkdir(parents=True)
    existing = folder / "already.json"
    existing.write_text("keep existing", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml313.main(["--run", "--output", ".tmp/ml313/already.json"])
    assert existing.read_text("utf-8") == "keep existing"


def test_audit_does_not_record_source_or_vector_contents(tmp_path):
    config, ledger, receipt, rows, vectors = fixture(tmp_path)
    result = ml313.audit_read_only(vectors, ledger.path, receipt.owner_id, ledger.root)
    serialized = json.dumps(result)
    assert "INVENTED_AUDIT_REVISION_ONE_TEXT" not in serialized
    assert receipt.stored_filename not in serialized
    assert receipt.record_id not in serialized
