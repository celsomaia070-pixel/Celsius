"""Exact authorized top-k, with real SQLite and strictly synthetic vectors."""

import numpy as np
import pytest

from ai.rag import RAGService
from core.device_access import bind_device_guard
from core.operation_control import OperationCancelled, bind_control
from core.rag_isolation import trusted_chunk_metadata
from core.resource_access import bind_principal, principal_for_user
from core.settings import Settings
from core.users import UserService
from core.vector_store import LocalVectorCollection


class Encoder:
    def encode(self, values, **kwargs):
        return np.asarray([[1.0, 0.0] for _ in values], dtype=np.float32)


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.rag.enable_hybrid_search = False
    settings.rag.enable_reranking = False
    users = UserService(settings.data_dir)
    user = users.register("owner@synthetic.test", "synthetic-password")
    tokens = users.authenticate(user.email, "synthetic-password")
    monkeypatch.setattr(RAGService, "_get_model", lambda _: Encoder())
    with bind_principal(principal_for_user(user), users.get_user):
        service = RAGService(settings=settings)
        for index in range(48):
            text = f"Synthetic authorized passage {index}"
            service.collection.add(
                ids=[f"valid-{index}"],
                documents=[text],
                embeddings=[[1, 0]],
                metadatas=[
                    trusted_chunk_metadata(
                        owner=user.id,
                        doc_name="Synthetic",
                        text=text,
                        chunk=text,
                        chunk_index=index,
                        untrusted_metadata=None,
                    )
                ],
            )
    yield service, users, user, tokens
    service.close()


def test_collection_filter_fills_slots_without_reordering_ties(tmp_path):
    collection = LocalVectorCollection(tmp_path / "vectors.db")
    for index in range(8):
        collection.add(
            ids=[str(index)],
            documents=[f"Synthetic {index}"],
            embeddings=[[1, 0]],
            metadatas=[{"allowed": index >= 3}],
        )
    raw = collection.query(query_embeddings=[[1, 0]], n_results=5)
    authorized = collection.query(
        query_embeddings=[[1, 0]], n_results=5, candidate_filter=lambda _, __, meta: meta["allowed"]
    )
    assert raw["ids"][0] == ["0", "1", "2", "3", "4"]
    assert authorized["ids"][0] == ["3", "4", "5", "6", "7"]


def test_empty_search_does_not_load_encoder(workspace, monkeypatch):
    service, users, user, _ = workspace
    monkeypatch.setattr(
        RAGService, "_get_model", lambda _: pytest.fail("No encoder for zero results")
    )
    with bind_principal(principal_for_user(user), users.get_user):
        assert service._dense_search("Synthetic", 0) == ([], [], [], [])
        with bind_control(lambda: True), pytest.raises(OperationCancelled):
            service._dense_search("Synthetic", 0)


def test_cache_does_not_silently_truncate_requests_above_supported_limit(workspace):
    service, users, user, tokens = workspace
    service._experimental_cache_flag = True
    with (
        bind_device_guard(users.device_guard(tokens.access_token)),
        bind_principal(principal_for_user(user), users.get_user),
    ):
        result = service._dense_search("Synthetic", 40)
        assert result[0] == [f"valid-{index}" for index in range(40)]
        assert service._experimental_cache is None


def test_live_device_revocation_during_candidate_selection_blocks_delivery(workspace, monkeypatch):
    service, users, user, tokens = workspace
    original = service._trusted_rag_chunk
    called = [False]

    def revoked(*args, **kwargs):
        if not called[0]:
            called[0] = True
            users.device_store.revoke(tokens.device_id, user.id)
        return original(*args, **kwargs)

    monkeypatch.setattr(service, "_trusted_rag_chunk", revoked)
    with (
        bind_device_guard(users.device_guard(tokens.access_token)),
        bind_principal(principal_for_user(user), users.get_user),
        pytest.raises(PermissionError),
    ):
        service._dense_search("Synthetic", 5)


def test_deleted_candidate_is_filtered_on_final_read(workspace, monkeypatch):
    service, users, user, _ = workspace
    with bind_principal(principal_for_user(user), users.get_user):
        collection = service.collection
        query = collection.query

        def delete_after_snapshot(**kwargs):
            result = query(**kwargs)
            collection.delete(ids=[result["ids"][0][0]])
            return result

        monkeypatch.setattr(collection, "query", delete_after_snapshot)
        result = service._dense_search("Synthetic", 5)
        assert "valid-0" not in result[0]
        assert result[0] == ["valid-1", "valid-2", "valid-3", "valid-4"]


@pytest.mark.parametrize("vector", [[float("nan"), 0], [float("inf"), 0]])
def test_invalid_query_vectors_are_rejected(tmp_path, vector):
    collection = LocalVectorCollection(tmp_path / "vectors.db")
    with pytest.raises(ValueError):
        collection.query(query_embeddings=[vector], n_results=5)
