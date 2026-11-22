"""A verified completed index can close stale claims without replaying its model work."""

import hashlib
import json
from types import SimpleNamespace

import numpy as np
import pytest

from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.document_job_ownership import DocumentOwnership
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.json_persistence import atomic_write_json
from core.rag_source_provenance import SourceLedger
from core.resource_access import Principal, bind_principal, principal_for_user
from core.settings import Settings
from core.users import UserService


@pytest.fixture
def completed(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.rag.enable_reranking = cfg.rag.experimental_exact_cache = cfg.decision.enabled = False
    users = UserService(cfg.data_dir)
    owner = users.register("owner@example.test", "synthetic-password")
    calls = []

    class Encoder:
        device = "cpu"

        def encode(self, texts, **_kwargs):
            calls.append(len(texts))
            return np.array([[0.1, 0.7, 0.3] for _ in texts], dtype=np.float32)

    with bind_principal(principal_for_user(owner), users.get_user):
        rag = RAGService(settings=cfg)
        rag._get_model = lambda: Encoder()
        records = BusinessRecordService(settings=cfg)
        initial = DocumentLibraryService(
            settings=cfg, record_service=records, rag_service=rag, durable_reindex_ownership=True
        )
        _, item = initial.submit_upload(
            "completed.txt", b"SYNTHETIC MANUAL: verify source integrity before shipping inventory."
        )
        initial._executor.submit(lambda: None).result(timeout=15)
        initial.shutdown()
        identifier = item["id"]
        record = records.get(identifier)
        assert record.fields["status"] == "Indexado"
        key = hashlib.sha256(f"{owner.id}\0completed.txt".encode()).hexdigest()
        claims = (
            DocumentOwnership(cfg.data_dir, identifier),
            DocumentOwnership(cfg.data_dir, "filename_" + key),
        )
        # Unit setup represents the durable pre-finalization state. A separate
        # subprocess probe establishes that the real crash window is reachable.
        for claim in claims:
            data = claim._snapshot()
            data["state"] = "active"
            data.pop("finished_at", None)
            atomic_write_json(claim.metadata_path, data)
        service = DocumentLibraryService(
            settings=cfg, record_service=records, rag_service=rag, durable_reindex_ownership=True
        )
        source, _ = service.resolve_file(identifier)
        state = SimpleNamespace(
            service=service,
            cfg=cfg,
            users=users,
            owner=owner,
            id=identifier,
            rag=rag,
            records=records,
            claims=claims,
            source=source,
            original=source.read_bytes(),
            rows=rag.collection.get(),
            calls=calls,
        )
        try:
            yield state
        finally:
            service._executor.shutdown(wait=True)
            service.shutdown()


def reviewed(state):
    checkpoint = state.service.inspect_completed_document(state.id)
    return {
        "expected_sha256": checkpoint["sha256"],
        "expected_source_claim_id": checkpoint["source_claim_id"],
        "expected_filename_claim_id": checkpoint["filename_claim_id"],
        "expected_ledger_revision": checkpoint["ledger_revision"],
        "expected_index_digest": checkpoint["index_digest"],
    }


def snapshots(state):
    return [claim.metadata_path.read_bytes() for claim in state.claims]


def test_setup_has_valid_index_with_source_preserved(completed):
    assert completed.source.read_bytes() == completed.original
    assert len(completed.rows["ids"]) == 1
    assert len(completed.calls) == 1


def test_explicit_completion_preserves_index_catalog_and_encoding_work(completed):
    state = completed
    before = state.records.get(state.id)
    checkpoint = reviewed(state)
    assert all(claim._snapshot()["state"] == "active" for claim in state.claims)
    result = state.service.reconcile_completed_document(state.id, **checkpoint, confirmed=True)
    assert result == {"document_id": state.id, "status": "completed", "reindexed": False}
    assert all(claim._snapshot()["state"] == "completed" for claim in state.claims)
    assert state.rag.collection.get() == state.rows
    assert state.records.get(state.id) == before
    assert state.source.read_bytes() == state.original
    assert len(state.calls) == 1
    closed = snapshots(state)
    assert (
        state.service.reconcile_completed_document(state.id, **checkpoint, confirmed=True) == result
    )
    assert snapshots(state) == closed
    assert len(state.calls) == 1


@pytest.mark.parametrize("confirmed", [False, "true", 1])
def test_completion_requires_human_confirmation(completed, confirmed):
    state = completed
    before = snapshots(state)
    with pytest.raises(DocumentLibraryError, match="Confirmação"):
        state.service.reconcile_completed_document(state.id, **reviewed(state), confirmed=confirmed)
    assert snapshots(state) == before


def test_disabled_mode_cannot_inspect_or_reconcile(completed):
    state = completed
    args = reviewed(state)
    before = snapshots(state)
    state.service._durable_reindex_ownership = False
    with pytest.raises(DocumentLibraryError, match="desativada"):
        state.service.inspect_completed_document(state.id)
    with pytest.raises(DocumentLibraryError, match="desativada"):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before


def test_reviewed_version_and_claims_cannot_be_substituted(completed):
    state = completed
    args = reviewed(state)
    before = snapshots(state)
    for change in (
        {"expected_source_claim_id": "0" * 32},
        {"expected_index_digest": "0" * 64},
        {"expected_ledger_revision": args["expected_ledger_revision"] + 1},
        {"expected_ledger_revision": True},
    ):
        with pytest.raises(DocumentLibraryError):
            state.service.reconcile_completed_document(
                state.id, **{**args, **change}, confirmed=True
            )
    assert snapshots(state) == before


def test_foreign_account_and_revoked_write_cannot_finish_claims(completed):
    state = completed
    args = reviewed(state)
    before = snapshots(state)
    with (
        bind_principal(Principal("other", "admin", (("knowledge", ("read", "write")),))),
        pytest.raises(DocumentLibraryError),
    ):
        state.service.inspect_completed_document(state.id)
    state.users.update_user(state.owner.id, module_permissions={"knowledge": ["read"]})
    with pytest.raises(PermissionError):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before


@pytest.mark.parametrize("tamper", ["source", "vector", "catalog", "ledger"])
def test_inconsistent_evidence_cannot_close_claims(completed, tamper):
    state = completed
    args = reviewed(state)
    before = snapshots(state)
    if tamper == "source":
        state.source.write_bytes(b"SYNTHETIC TAMPERED SOURCE")
    elif tamper == "vector":
        state.rag.collection.delete(ids=state.rows["ids"])
    elif tamper == "ledger":
        ledger = SourceLedger(state.cfg.data_dir)
        with ledger._connect() as db:
            db.execute("DELETE FROM managed_passages WHERE owner_id=?", (state.owner.id,))
    else:
        record = state.records.get(state.id)
        state.records.save_record(
            "knowledge",
            record.title,
            {**record.fields, "quantidade_trechos": "9"},
            record_id=record.id,
        )
    with pytest.raises((DocumentLibraryError, PermissionError)):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before
    assert len(state.calls) == 1


def test_live_owner_cannot_be_reconciled_and_pair_reservations_are_released(completed):
    state = completed
    args = reviewed(state)
    held = DocumentOwnership(state.cfg.data_dir, state.id)
    held.reserve_abandoned(
        owner_id=state.owner.id,
        source_sha256=args["expected_sha256"],
        expected_claim_id=args["expected_source_claim_id"],
    )
    before = snapshots(state)
    try:
        with pytest.raises(DocumentLibraryError, match="processo ativo|posse alterada"):
            state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    finally:
        held.abandon_reservation()
    assert snapshots(state) == before
    state.service.reconcile_completed_document(state.id, **args, confirmed=True)


def test_audit_failure_prevents_any_claim_mutation(completed, monkeypatch):
    import core.store_audit

    state = completed
    args = reviewed(state)
    before = snapshots(state)
    monkeypatch.setattr(core.store_audit, "record_write", lambda *_a, **_k: False)
    with pytest.raises(DocumentLibraryError, match="Auditoria"):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before


def test_revocation_during_audit_is_observed_before_completion(completed, monkeypatch):
    import core.store_audit

    state = completed
    args = reviewed(state)
    before = snapshots(state)
    original = core.store_audit.record_write

    def revoke(settings, module, operation, outcome, **kwargs):
        if operation == "reconcile_completed_document" and outcome == "authorized":
            SourceLedger(state.cfg.data_dir).revoke(state.id)
        return original(settings, module, operation, outcome, **kwargs)

    monkeypatch.setattr(core.store_audit, "record_write", revoke)
    with pytest.raises((DocumentLibraryError, PermissionError)):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before
    assert SourceLedger(state.cfg.data_dir).source_is_revoked(state.id)


def test_partial_metadata_failure_is_explicitly_retryable_without_reindex(completed, monkeypatch):
    state = completed
    args = reviewed(state)
    original = DocumentOwnership.complete_reserved

    def fail_filename(self):
        if self.document_id.startswith("filename_"):
            raise OSError("Synthetic metadata persistence failure")
        return original(self)

    with monkeypatch.context() as patch:
        patch.setattr(DocumentOwnership, "complete_reserved", fail_filename)
        with pytest.raises(OSError, match="Synthetic"):
            state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert [claim._snapshot()["state"] for claim in state.claims] == ["completed", "active"]
    source_closed = state.claims[0].metadata_path.read_bytes()
    state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert state.claims[0].metadata_path.read_bytes() == source_closed
    assert all(claim._snapshot()["state"] == "completed" for claim in state.claims)
    assert state.rag.collection.get() == state.rows and len(state.calls) == 1


def test_changed_vector_metadata_invalidates_the_review_fingerprint(completed):
    state = completed
    args = reviewed(state)
    before = snapshots(state)
    metadata = {**state.rows["metadatas"][0], "synthetic_note": "changed after review"}
    with state.rag.collection._connect() as db:
        db.execute(
            "UPDATE vectors SET metadata=? WHERE id=?", (json.dumps(metadata), state.rows["ids"][0])
        )
    with pytest.raises(DocumentLibraryError, match="Checkpoints mudaram"):
        state.service.reconcile_completed_document(state.id, **args, confirmed=True)
    assert snapshots(state) == before
