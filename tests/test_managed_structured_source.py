import numpy as np
import pytest

from ai.rag import RAGService
from core.rag_catalog import managed_structured_source
from core.rag_isolation import rag_db_path, trusted_chunk_metadata
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
from core.rag_source_provenance import SourceLedger
from core.rag_verification import SelectiveVerifier
from core.structured_evidence import EvidenceChangedError, FactKey, StructuredClaim
from core.vector_store import LocalVectorCollection
from scripts.benchmark_ml311_provenance import acting_as
from scripts.benchmark_ml312_concurrency import settings_for


@pytest.fixture
def managed(tmp_path, monkeypatch):
    settings = settings_for(tmp_path)
    settings.rag.enable_hybrid_search = False
    authority = tmp_path / "external-authority"
    authority.mkdir()
    RevocationAuthority.provision(authority, data_dir=settings.data_dir)
    monkeypatch.setenv(ENV_ROOT, str(authority))

    class Encoder:
        def encode(self, values, **kwargs):
            return np.asarray([[1, 0] for _ in values], dtype=np.float32)

    monkeypatch.setattr(RAGService, "_get_model", lambda _: Encoder())
    with acting_as("owner"):
        ledger = SourceLedger(settings.data_dir)
        ledger.root.mkdir(parents=True, exist_ok=True)
        text = "O mínimo de estoque é 10 unidades."
        (ledger.root / "synthetic.txt").write_text(text, encoding="utf-8")
        receipt = ledger.enroll("record", "synthetic.txt", "synthetic.txt")
        service = RAGService(settings=settings)
        service.index_document(text, "synthetic.txt", _source_receipt=receipt)
        ids = service.collection.get()["ids"]
        assert len(ids) == 1
        monkeypatch.setattr(
            RAGService, "_get_model", lambda _: pytest.fail("Encoder during resolution")
        )
        try:
            yield settings, ledger, service, ids[0]
        finally:
            service.close()


def test_current_managed_chunk_resolves_without_encoder(managed):
    settings, _, _, chunk = managed
    snapshot = managed_structured_source(settings, chunk)
    assert snapshot.owner_id == "owner"
    assert snapshot.source_id == chunk
    assert snapshot.document_id == "record"
    assert snapshot.text == "O mínimo de estoque é 10 unidades."
    assert len(snapshot.digest) == 64 and len(snapshot.revision) == 64


def test_shadow_records_only_authorized_ids_when_opted_in(managed, monkeypatch):
    from core.turn_metrics import TurnMetrics, bind_metrics

    settings, _, service, chunk = managed

    class Encoder:
        def encode(self, values, **kwargs):
            return np.asarray([[1, 0] for _ in values], dtype=np.float32)

    monkeypatch.setattr(RAGService, "_get_model", lambda _: Encoder())
    service._enable_reranking = False
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        assert service.search_context("mínimo de estoque")
    assert metrics.shadow_candidates == []
    settings.rag.experimental_answer_shadow = True
    with bind_metrics(metrics):
        assert service.search_context("mínimo de estoque")
    assert metrics.shadow_candidates == [("record", chunk)]
    assert "record" not in str(metrics.public_dict())


def test_managed_passage_rejects_name_not_bound_to_ledger(managed):
    _, ledger, service, chunk = managed
    data = service.collection.get()
    text, metadata = data["documents"][0], data["metadatas"][0]
    assert ledger.valid_passage(chunk, text, metadata)
    altered = dict(metadata, nome_doc="outro-documento.txt")
    assert not ledger.valid_passage(chunk, text, altered)
    assert not service._trusted_rag_chunk("owner", chunk, text, altered)


def test_renamed_managed_document_becomes_searchable_after_reindex(managed, monkeypatch):
    _, ledger, service, old_chunk = managed
    text = "O mínimo de estoque é 10 unidades."
    receipt = ledger.enroll("record", "novo-nome.txt", "synthetic.txt")
    assert managed_structured_source(service.settings, old_chunk) is None

    class Encoder:
        def encode(self, values, **kwargs):
            return np.asarray([[1, 0] for _ in values], dtype=np.float32)

    monkeypatch.setattr(service, "_get_model", lambda: Encoder())
    service.index_document(text, "novo-nome.txt", _source_receipt=receipt)
    ids, _, _, metadata = service._dense_search("mínimo de estoque", 3)
    assert ids
    assert all(item["nome_doc"] == "novo-nome.txt" for item in metadata)


def test_document_flow_uses_authorized_record_instead_of_candidate_label(managed):
    from evals.rag_answer_verification import verify_extractive_answer
    from scripts.evaluate_document_flow_answer import _resolve_candidates

    settings, ledger, service, chunk = managed
    data = service.collection.get()
    text = data["documents"][0]
    metadata = dict(data["metadatas"][0], nome_doc="outro-documento")
    candidates, rejected = _resolve_candidates(
        settings, [chunk], [text], [0.1], [metadata], ledger, "Qual o mínimo de estoque?"
    )
    assert rejected == []
    assert candidates[0]["doc"] == "record"
    citation = {"chunk_id": chunk, "document_id": "outro-documento", "quote": text}
    result = verify_extractive_answer(
        "Qual o mínimo de estoque?",
        [citation],
        lambda source_id: managed_structured_source(settings, source_id),
        answer_text=f'Com base nas fontes: "{text}" [outro-documento]',
        expected_owner="owner",
    )
    assert result["verified"] is False
    assert "citation_source_mismatch" in result["failures"]


@pytest.mark.parametrize("mutation", ["file_change", "revoke", "delete"])
def test_changed_revoked_or_deleted_source_is_not_evidence(managed, mutation):
    settings, ledger, service, chunk = managed
    assert managed_structured_source(settings, chunk) is not None
    if mutation == "file_change":
        (ledger.root / "synthetic.txt").write_text("Texto alterado.", encoding="utf-8")
    elif mutation == "revoke":
        ledger.revoke("record")
    else:
        service.collection.delete(ids=[chunk])
    assert managed_structured_source(settings, chunk) is None


@pytest.mark.parametrize("mutation", ["revoke", "delete", "file_change"])
def test_compound_search_revalidates_first_source_before_return(managed, monkeypatch, mutation):
    _, ledger, service, chunk = managed

    class Encoder:
        def encode(self, values, **kwargs):
            return np.asarray([[1, 0] for _ in values], dtype=np.float32)

    monkeypatch.setattr(service, "_get_model", lambda: Encoder())
    original = service._dense_search_single
    calls = []

    def search_then_change(query, n_results):
        result = original(query, n_results)
        calls.append(query)
        if len(calls) == 2:
            if mutation == "revoke":
                ledger.revoke("record")
            elif mutation == "delete":
                service.collection.delete(ids=[chunk])
            else:
                (ledger.root / "synthetic.txt").write_text("Texto alterado.", encoding="utf-8")
        return result

    monkeypatch.setattr(service, "_dense_search_single", search_then_change)
    result = service._dense_search("Qual o estoque e quando aplicar o mínimo?", 3)
    assert len(calls) == 2
    assert result == ([], [], [], [])


def test_other_account_lookup_does_not_create_an_index(managed):
    settings, _, _, chunk = managed
    with acting_as("other-owner"):
        path = rag_db_path(settings.data_dir, "other-owner")
        assert not path.exists()
        assert managed_structured_source(settings, chunk) is None
        assert not path.exists()


def test_unverified_legacy_passages_are_not_promoted(managed):
    settings, _, service, _ = managed
    text = "Legacy minimum 10 units."
    meta = trusted_chunk_metadata(
        owner="owner",
        doc_name="legacy",
        text=text,
        chunk=text,
        chunk_index=0,
        untrusted_metadata=None,
    )
    service.collection.add(ids=["legacy"], documents=[text], embeddings=[[1, 0]], metadatas=[meta])
    assert managed_structured_source(settings, "legacy") is None


def test_module_denial_happens_before_sql_lookup(managed, monkeypatch):
    from core.resource_access import Principal, bind_principal

    settings, _, _, chunk = managed
    monkeypatch.setattr(
        LocalVectorCollection, "read_passage", lambda *args: pytest.fail("Read without permission")
    )
    with bind_principal(Principal("owner", "user", ())), pytest.raises(PermissionError):
        managed_structured_source(settings, chunk)


def test_delete_after_provenance_check_is_detected_before_snapshot_delivery(managed, monkeypatch):
    import core.rag_catalog as catalog

    settings, _, service, chunk = managed
    original = catalog.trusted_rag_chunk

    def validate_then_delete(*args, **kwargs):
        valid = original(*args, **kwargs)
        service.collection.delete(ids=[chunk])
        return valid

    monkeypatch.setattr(catalog, "trusted_rag_chunk", validate_then_delete)
    assert managed_structured_source(settings, chunk) is None


def test_real_ledger_revocation_during_fake_verifier_prevents_delivery(managed):
    settings, ledger, _, chunk = managed
    resolver = lambda name: managed_structured_source(settings, name)
    snapshot = resolver(chunk)
    key = FactKey("synthetic-product", "minimum", "unit", "2026-10")
    start = snapshot.text.index("10")
    claim = StructuredClaim(
        key, chunk, snapshot.revision, snapshot.digest, 0, len(snapshot.text), start, start + 2
    )

    def infer(deadline):
        ledger.revoke("record")
        return True

    with pytest.raises(EvidenceChangedError):
        SelectiveVerifier(
            enabled=True, profile_validated=True, estimated_seconds=0.01, max_seconds=2
        ).verify_structured(
            owner_id="owner",
            requirements=[key],
            claims=[claim],
            resolve=resolver,
            remaining_seconds=2,
            authorize=lambda: True,
            is_resident=lambda: True,
            infer=infer,
        )


def test_single_sql_lookup_is_parameterized_and_missing_db_stays_missing(tmp_path):
    missing = tmp_path / "never-created" / "index.db"
    assert LocalVectorCollection.read_passage(missing, "id") is None
    assert not missing.parent.exists()
    collection = LocalVectorCollection(tmp_path / "index.db")
    collection.add(ids=["id"], documents=["Text"], embeddings=[[1, 0]], metadatas=[{}])
    assert LocalVectorCollection.read_passage(collection.path, "' OR 1=1 --") is None
    assert LocalVectorCollection.read_passage(collection.path, "id") == ("Text", {})
    with collection._connect() as connection:
        connection.execute("UPDATE vectors SET metadata=? WHERE id=?", ("not-json", "id"))
    assert LocalVectorCollection.read_passage(collection.path, "id") is None
