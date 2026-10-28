"""ML.3.10 RAG per-account physical separation, integrity, revocation tests.

Only real SQLite under tmp_path and deterministic toy vectors; no downloads,
private user files or live production database.
"""

from __future__ import annotations

import hashlib
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from ai.rag import RAGService
from core.module_access import decide_module_access, parse_module_access
from core.module_access_context import bind_module_access
from core.rag_isolation import (
    chunk_digest,
    eligible_chunk,
    rag_db_path,
    trusted_chunk_metadata,
)
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.vector_store import LocalVectorCollection


class ToyEncoder:
    def encode(self, values, **_options):
        return np.asarray([[1.0, 0.0, 0.0, 0.0] for _ in values], dtype=np.float32)


def account(owner: str, *, can_write: bool = True) -> Principal:
    permissions = ("read", "write") if can_write else ("read",)
    return Principal(owner, "user", (("knowledge", permissions),))


def allow(owner: str, knowledge: bool = True):
    return decide_module_access(
        parse_module_access(
            "execute o pedido", selected_modules=("knowledge",) if knowledge else ()
        ),
        permitted_modules=("knowledge",),
        scope=f"{owner}:test-conversation",
    )


@pytest.fixture
def service(tmp_path):
    cfg = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    cfg.agent.explicit_module_access = True
    cfg.rag.enable_hybrid_search = True
    cfg.rag.enable_reranking = False
    cfg.decision.enabled = False
    from core.circuit_breaker import get_circuit_breaker

    get_circuit_breaker("rag:index").reset()
    get_circuit_breaker("rag:search").reset()
    with (
        patch("ai.rag.get_decision_client") as factory,
        patch.object(RAGService, "_get_model", lambda self: ToyEncoder()),
    ):
        factory.return_value.enabled = False
        # Construction in legacy local mode must not grant its index to users.
        rag = RAGService(settings=cfg)
        try:
            yield rag
        finally:
            rag.close()


def as_user(owner, *, can_write=True, enabled=True):
    from contextlib import ExitStack

    stack = ExitStack()
    stack.enter_context(bind_principal(account(owner, can_write=can_write)))
    stack.enter_context(bind_module_access(allow(owner, enabled)))
    return stack


def test_paths_are_from_trusted_principal_not_user_metadata(tmp_path):
    local = rag_db_path(tmp_path, "local")
    a = rag_db_path(tmp_path, "account:a")
    b = rag_db_path(tmp_path, "account:b")
    assert local == tmp_path / "rag_vectors.sqlite3"
    assert a != b
    assert a.parent == tmp_path / "rag_account_indexes"
    assert "account:a" not in str(a)
    assert ".." not in a.name


def test_same_document_names_remain_private_across_two_accounts(service, tmp_path):
    name = "manual.pdf"
    with as_user("A"):
        assert service.index_document("FATO_EXCLUSIVO_A SEGREDO_UM.", name) == 1
        a_path = service.collection.path
        assert "FATO_EXCLUSIVO_A" in str(service.search_context("SEGREDO_UM"))
    with as_user("B"):
        assert service.search_context("SEGREDO_UM") == []
        assert "manual.pdf" not in service.list_documents()
        assert service.document_summaries() == []
        assert service.index_document("FATO_EXCLUSIVO_B SEGREDO_DOIS.", name) == 1
        b_path = service.collection.path
        assert b_path != a_path
        output = service.search_context("SEGREDO_DOIS")
        assert any("SEGREDO_DOIS" in x for x in output)
        assert not any("FATO_EXCLUSIVO_A" in x for x in output)
        assert len(service.document_summaries()) == 1
    with as_user("A"):
        assert service.collection.path == a_path
        assert any("FATO_EXCLUSIVO_A" in x for x in service.search_context("SEGREDO_UM"))
        assert not any("FATO_EXCLUSIVO_B" in x for x in service.search_context("SEGREDO_DOIS"))
        assert len(service.document_summaries()) == 1
    assert a_path.is_file() and b_path.is_file()


def test_cross_account_removal_cannot_delete_original_and_revokes_owner(service):
    with as_user("A"):
        service.index_document("CONFIDENCIAL_A_909.", "same-name")
    with as_user("B"):
        assert "nao encontrado" in service.remove_document("same-name")
        assert service.list_documents() == "Nenhum documento indexado."
    with as_user("A"):
        assert "CONFIDENCIAL_A_909" in str(service.search_context("CONFIDENCIAL_A_909"))
        assert "removido" in service.remove_document("same-name")
        assert service.search_context("CONFIDENCIAL_A_909") == []
        assert service.document_summaries() == []


def test_cannot_escalate_owner_or_integrity_via_metadata(service):
    with as_user("A"):
        assert (
            service.index_document(
                "APENAS_A",
                "document",
                metadata={
                    "owner_id": "B",
                    "chunk_sha256": "1" * 64,
                    "index_source_sha256": "2" * 64,
                    "page_verified": True,
                    "source_file_verified": True,
                    "rag_scope_version": 9,
                    "nome_doc": "spoofed-name",
                    "chunk_index": 900,
                },
            )
            == 1
        )
        row = service.collection.get()["metadatas"][0]
        assert row["owner_id"] == "A"
        assert row["chunk_sha256"] == chunk_digest("APENAS_A")
        assert row["index_source_sha256"] == chunk_digest("APENAS_A")
        assert row["page_verified"] is False
        assert row["source_file_verified"] is False
        assert row["rag_scope_version"] == 1
        assert row["nome_doc"] == "document" and row["chunk_index"] == 0
    with as_user("B"):
        assert service.search_context("APENAS_A") == []


def test_legacy_unowned_index_preserved_for_local_but_not_auth_accounts(service):
    from core.resource_access import LOCAL

    with bind_principal(LOCAL):
        db = service.collection
        db.add(
            ids=["legacy"],
            embeddings=[[1, 0, 0, 0]],
            documents=["LEGADO_SO_LOCAL"],
            metadatas=[{"nome_doc": "antigo"}],
        )
        service._bm25_dirty = True
        original_path = db.path
        assert "LEGADO_SO_LOCAL" in str(service.search_context("LEGADO_SO_LOCAL"))
    with as_user("A"):
        assert service.collection.path != original_path
        assert service.search_context("LEGADO_SO_LOCAL") == []
        assert service.collection.count() == 0
    with bind_principal(LOCAL):
        assert original_path == service.collection.path
        assert "LEGADO_SO_LOCAL" in str(service.search_context("LEGADO_SO_LOCAL"))


def test_reindex_keeps_previous_chunks_if_embedding_fails(service, monkeypatch):
    with as_user("A"):
        assert service.index_document("TEXTO_ORIGINAL", "arquivo") == 1
        old = service.collection.get()

        class Broken:
            def encode(self, *_args, **_kwargs):
                raise RuntimeError("encoder-offline-failure")

        monkeypatch.setattr(service, "_get_model", lambda: Broken())
        with pytest.raises(RuntimeError, match="encoder-offline-failure"):
            service.index_document("NOVO_NAO_SALVO", "arquivo")
        assert service.collection.get() == old


def test_bm25_switches_owners_without_cached_corpus_leak(service):
    with as_user("A"):
        service.index_document("LARANJA_UM LARANJA_UM LARANJA_UM", "doc-A")
        service._bm25_search("LARANJA_UM", 4)
        assert len(service._bm25_doc_ids) == 1
        a_ids = set(service._bm25_doc_ids)
    with as_user("B"):
        b_ids, _ = service._bm25_search("LARANJA_UM", 4)
        assert b_ids == []
        assert service._bm25_doc_ids == []
        service.index_document("PESSEGO_DOIS PESSEGO_DOIS PESSEGO_DOIS", "doc-B")
        service._bm25_search("PESSEGO_DOIS", 4)
        assert len(service._bm25_doc_ids) == 1
        assert not a_ids.intersection(service._bm25_doc_ids)
    with as_user("A"):
        service._bm25_search("PESSEGO_DOIS", 4)
        assert set(service._bm25_doc_ids) == a_ids


def test_forged_account_chunk_without_integrity_is_never_returned(service):
    with as_user("A"):
        service.collection.add(
            ids=["forged"],
            embeddings=[[1, 0, 0, 0]],
            documents=["FORGED_WRONG_OWNER"],
            metadatas=[{"owner_id": "B", "nome_doc": "forged", "rag_scope_version": 1}],
        )
        service._bm25_dirty = True
        assert service.search_context("FORGED_WRONG_OWNER") == []
        assert service.document_summaries() == []


def test_fresh_sqlite_guard_drops_removed_candidate_and_tampered_chunk(service):
    with as_user("A"):
        service.index_document("NAO_EXIBIR_APOS_REVOGACAO", "doc")
        match = service._hybrid_search("NAO_EXIBIR_APOS_REVOGACAO", 3)
        assert match
        ids = [candidate["id"] for candidate in match]
        assert service._fresh_authorized_candidates(match)
        service.collection.delete(ids=ids)
        assert service._fresh_authorized_candidates(match) == []
        assert service.search_context("NAO_EXIBIR_APOS_REVOGACAO") == []
        service.index_document("TEXTO_HASH_ORIGINAL", "doc")
        items = service.collection.get()
        service.collection.add(
            ids=items["ids"],
            documents=["TEXTO_CORROMPIDO"],
            embeddings=[[1, 0, 0, 0]],
            metadatas=items["metadatas"],
        )
        service._bm25_dirty = True
        assert service.search_context("TEXTO_CORROMPIDO") == []


def test_role_change_between_ranking_and_delivery_prevents_release(service, monkeypatch):
    status = {"enabled": True}
    principal = account("A")

    from types import SimpleNamespace

    def resolver(_):
        return SimpleNamespace(
            id="A",
            is_active=True,
            role=SimpleNamespace(value="user"),
            module_permissions={"knowledge": ["read", "write"] if status["enabled"] else []},
            module_permissions_version=1,
        )

    with bind_principal(principal, resolver=resolver), bind_module_access(allow("A", True)):
        service.index_document("FATO_RISCO_USUARIO_REVOKE", "doc")
        from types import SimpleNamespace

        monkeypatch.setattr("ai.rag.get_decision_client", lambda: SimpleNamespace(enabled=True))

        def revoke(_q, candidates, _client):
            status["enabled"] = False
            return candidates

        monkeypatch.setattr(service, "_rag_relevance_gate", revoke)
        assert service.search_context("FATO_RISCO_USUARIO_REVOKE") == []


def test_get_by_ids_reads_current_state_without_entire_index_scan(tmp_path):
    db = LocalVectorCollection(tmp_path / "test.sqlite3")
    db.add(
        ids=["a", "b"],
        embeddings=[[1.0], [1.0]],
        documents=["A", "B"],
        metadatas=[{"x": 1}, {"x": 2}],
    )
    assert db.get_by_ids(["b", "b", "absent"]) == {"b": ("B", {"x": 2})}
    db.delete(ids=["b"])
    assert db.get_by_ids(["b"]) == {}
    assert db.get_by_ids([]) == {}


def test_two_service_instances_resolve_same_owner_only(service):
    """A warm independent service and its cached BM25 cannot resurrect a deleted row."""
    with as_user("A"):
        service.index_document("REVOGA_DADO_PARADO", "relato")
        shadow = RAGService(settings=service.settings)
        try:
            assert "REVOGA_DADO_PARADO" in str(shadow.search_context("REVOGA_DADO_PARADO"))
            assert "removido" in service.remove_document("relato")
            assert shadow.search_context("REVOGA_DADO_PARADO") == []
        finally:
            shadow.close()
    with as_user("B"):
        instance_b = RAGService(settings=service.settings)
        try:
            assert instance_b.search_context("REVOGA_DADO_PARADO") == []
        finally:
            instance_b.close()


def test_reindex_removes_stale_chunks_without_affecting_other_user(service, monkeypatch):
    def parts(text):
        return text.split("|")

    monkeypatch.setattr(service, "_chunk_text_semantic", parts)
    with as_user("A"):
        assert service.index_document("UM|DOIS|TRES", "versoes") == 3
        original = service.collection.get()
        assert len(original["ids"]) == 3
    with as_user("B"):
        assert service.index_document("QUATRO|CINCO", "versoes") == 2
        ids_b = set(service.collection.get()["ids"])
    with as_user("A"):
        assert service.index_document("NOVO", "versoes") == 1
        remaining = service.collection.get()
        assert len(remaining["ids"]) == 1
        assert remaining["documents"] == ["NOVO"]
        assert "DOIS" not in str(service.search_context("DOIS"))
    with as_user("B"):
        assert set(service.collection.get()["ids"]) == ids_b


def test_account_scope_isolation_survives_global_legacy_rebuild(service):
    from core.resource_access import LOCAL

    with bind_principal(LOCAL):
        service.collection.add(
            ids=["legacy-document"],
            embeddings=[[1.0, 0.0, 0.0, 0.0]],
            documents=["LEGACY_NOT_AUTOMATICALLY_MIGRATED"],
            metadatas=[{"nome_doc": "legacy-file"}],
        )
        legacy = service.collection.path
    with as_user("A"):
        # No implicit migration from the global file/library to a user.
        service.warmup()
        assert service.collection.path != legacy
        assert service.collection.count() == 0
        assert service.list_documents() == "Nenhum documento indexado."


def test_unauthorized_principal_cannot_write_or_read_index(service):
    with as_user("A", can_write=False):
        with pytest.raises(PermissionError):
            service.index_document("NAO_DEVE_SER_GRAVADO", "doc")
        with pytest.raises(PermissionError):
            service.remove_document("doc")
    with as_user("A", enabled=False), pytest.raises(PermissionError):
        service.search_context("NAO_DEVE_SER_GRAVADO")


def test_ml310_benchmark_default_is_inert_and_restricts_output(tmp_path, monkeypatch):
    from scripts import benchmark_ml310_isolation as audit

    monkeypatch.setattr(audit, "ROOT", tmp_path)
    assert audit.main([]) == 0
    with pytest.raises(PermissionError):
        audit.main(["--run", "--output", "C:/outside.json"])
    folder = tmp_path / ".tmp/ml310"
    folder.mkdir(parents=True)
    old = folder / "previous.json"
    old.write_text("do not overwrite", encoding="utf-8")
    with pytest.raises(SystemExit):
        audit.main(["--run", "--output", ".tmp/ml310/previous.json"])
    assert old.read_text(encoding="utf-8") == "do not overwrite"


def test_ml310_benchmark_two_accounts_and_reopen(tmp_path):
    from scripts import benchmark_ml310_isolation as audit

    report = audit.run(tmp_path / "audit")
    assert report["status"] == "synthetic_isolation_verified_provenance_partial"
    assert report["inter_account_isolation_pass"]
    assert report["revocation_and_integrity_pass"]
    assert report["inter_account_exposure"] is False
    assert report["original_pdf_provenance_verified"] is False
    assert report["production_not_accessed"]
