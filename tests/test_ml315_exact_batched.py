"""ML.3.15: exact order equivalence, tenant scope, TOCTOU and bounded memory."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest

from core.rag_isolation import rag_db_path, trusted_chunk_metadata
from core.resource_access import LOCAL, bind_principal
from core.vector_store import LocalVectorCollection
from scripts import benchmark_ml315_exact_batched as lab
from scripts.benchmark_ml311_provenance import acting_as


def prepare(path: Path, *, owner="tenant_A", n=90, dim=24):
    rng = np.random.default_rng(315)
    store = LocalVectorCollection(path)
    values = rng.standard_normal((n, dim), dtype=np.float32)
    values /= np.linalg.norm(values, axis=1, keepdims=True)
    docs = [f"Fictitious indexed paragraph #{i}" for i in range(n)]
    metadata = [
        trusted_chunk_metadata(
            owner=owner,
            doc_name=f"synthetic-{i}",
            text=docs[i],
            chunk=docs[i],
            chunk_index=i,
            untrusted_metadata=None,
        )
        for i in range(n)
    ]
    store.add(
        ids=[f"row_{i:04d}" for i in range(n)],
        documents=docs,
        metadatas=metadata,
        embeddings=values.tolist(),
    )
    return store, values


def test_legacy_exact_order_identical_on_real_sqlite(tmp_path):
    store, vectors = prepare(tmp_path / "a.sqlite3", n=120)
    probes = [vectors[0], vectors[39], vectors[119]]
    rng = np.random.default_rng(50)
    probes += [rng.standard_normal(24, dtype=np.float32)]
    with acting_as("tenant_A"):
        for probe in probes:
            old = store.query(query_embeddings=[probe.tolist()], n_results=5)
            current = lab.exact_batched_query(store.path, probe, batch_size=13)
            assert old["ids"][0] == current["ids"]
            assert np.allclose(old["distances"][0], current["distances"], atol=1e-12)
            assert old["documents"][0] == current["documents"]
            assert old["metadatas"][0] == current["metadatas"]
            assert current["scanned"] == 120
            assert current["eligible"] == 120
            assert current["rejected"] == 0


def test_equal_vectors_stable_row_order_and_zero_vectors(tmp_path):
    store, _ = prepare(tmp_path / "ties.sqlite3", n=12)
    vector = [1.0, 0.0, 0.0, 0.0]
    same = [0.0, 0.0, 0.0, 0.0]
    store = LocalVectorCollection(tmp_path / "ties-special.sqlite3")
    docs = ["tie-one", "tie-two", "zero", "opposite"]
    embeddings = [vector, vector, same, [-1, 0, 0, 0]]
    store.add(
        ids=["Z-first", "A-second", "C-zero", "Y-opposite"],
        documents=docs,
        embeddings=embeddings,
        metadatas=[
            trusted_chunk_metadata(
                owner="tenant_A",
                doc_name=doc,
                text=doc,
                chunk=doc,
                chunk_index=i,
                untrusted_metadata=None,
            )
            for i, doc in enumerate(docs)
        ],
    )
    with acting_as("tenant_A"):
        for query in (np.array(vector, np.float32), np.array(same, np.float32)):
            old = store.query(query_embeddings=[query.tolist()], n_results=4)
            new = lab.exact_batched_query(store.path, query, n_results=4, batch_size=2)
            assert old["ids"][0] == new["ids"]
            assert np.allclose(old["distances"][0], new["distances"], atol=1e-12)
        assert lab.exact_batched_query(store.path, np.array(vector, np.float32), n_results=4)[
            "ids"
        ][:2] == ["Z-first", "A-second"]


def test_interleaved_foreign_owner_and_corruption_excluded_before_rank(tmp_path):
    store, vectors = prepare(tmp_path / "scope.sqlite3", n=16, dim=24)
    malicious = "OTHER_TENANT_MUST_NOT_APPEAR"
    malformed = "TAMPERED_SOURCE"
    store.add(
        ids=["foreign", "bad_hash", "managed"],
        documents=[malicious, malformed, "managed PDF evidence"],
        embeddings=[vectors[0].tolist()] * 3,
        metadatas=[
            trusted_chunk_metadata(
                owner="tenant_B",
                doc_name="foreign",
                text=malicious,
                chunk=malicious,
                chunk_index=0,
                untrusted_metadata=None,
            ),
            trusted_chunk_metadata(
                owner="tenant_A",
                doc_name="tampered",
                text="ORIGINAL",
                chunk="ORIGINAL",
                chunk_index=0,
                untrusted_metadata=None,
            ),
            {
                **trusted_chunk_metadata(
                    owner="tenant_A",
                    doc_name="doc",
                    text="managed PDF evidence",
                    chunk="managed PDF evidence",
                    chunk_index=0,
                    untrusted_metadata=None,
                ),
                "provenance_mode": "managed",
                "page_verified": True,
            },
        ],
    )
    with acting_as("tenant_A"):
        result = lab.exact_batched_query(store.path, vectors[0], batch_size=4)
        assert result["eligible"] == 16
        assert result["rejected"] == 3
        assert "foreign" not in result["ids"]
        assert "bad_hash" not in result["ids"]
        assert "managed" not in result["ids"]
        assert malicious not in " ".join(result["documents"])
    with acting_as("tenant_B"):
        result = lab.exact_batched_query(store.path, vectors[0])
        assert result["ids"] == ["foreign"]
        assert result["eligible"] == 1


def test_real_tenant_db_paths_are_distinct_without_implicit_legacy_migration(tmp_path):
    path_a = rag_db_path(tmp_path, "tenant_A")
    path_b = rag_db_path(tmp_path, "tenant_B")
    path_old = rag_db_path(tmp_path, "local")
    assert path_a != path_b != path_old
    store_a, vectors = prepare(path_a, n=10)
    store_b, _ = prepare(path_b, owner="tenant_B", n=10)
    with acting_as("tenant_A"):
        assert lab.exact_batched_query(store_a.path, vectors[0])["eligible"] == 10
    with acting_as("tenant_B"):
        assert lab.exact_batched_query(store_a.path, vectors[0])["ids"] == []
        assert lab.exact_batched_query(store_b.path, vectors[0])["eligible"] == 10
    assert not path_old.exists()


def test_removed_or_tampered_candidate_denied_on_fresh_id_lookup(tmp_path):
    store, vectors = prepare(tmp_path / "fresh.sqlite3", n=22)

    def revoke_before_delivery():
        store.delete(ids=["row_0000"])

    with acting_as("tenant_A"):
        result = lab.exact_batched_query(
            store.path, vectors[0], before_finalize=revoke_before_delivery
        )
        assert "row_0000" not in result["ids"]
        assert len(result["ids"]) <= 5
        assert "row_0000" not in store.get_by_ids(["row_0000"])


def test_tamper_after_scoring_rejected(tmp_path):
    store, vectors = prepare(tmp_path / "mutate.sqlite3", n=18)

    def edit_before_delivery():
        with sqlite3.connect(store.path) as db:
            db.execute(
                "UPDATE vectors SET document=? WHERE id=?",
                ("INTRUSIVE_CHANGED_TEXT", "row_0000"),
            )

    with acting_as("tenant_A"):
        result = lab.exact_batched_query(
            store.path, vectors[0], before_finalize=edit_before_delivery
        )
        assert "row_0000" not in result["ids"]
        assert "INTRUSIVE_CHANGED_TEXT" not in " ".join(result["documents"])


def test_unsafe_query_untrusted_db_and_legacy_principal_rejected(tmp_path):
    store, vectors = prepare(tmp_path / "valid.sqlite3", n=12)
    with acting_as("tenant_A"):
        with pytest.raises(ValueError):
            lab.exact_batched_query(store.path, np.array([float("nan")] * 24, np.float32))
        with pytest.raises(ValueError):
            lab.exact_batched_query(store.path, vectors[0], batch_size=0)
        with pytest.raises(ValueError):
            lab.exact_batched_query(store.path, vectors[0], n_results=101)
        with pytest.raises(FileNotFoundError):
            lab.exact_batched_query(tmp_path / "nonexistent.sqlite3", vectors[0])
    with bind_principal(LOCAL), pytest.raises(PermissionError):
        lab.exact_batched_query(store.path, vectors[0])


def test_mixed_embedding_dimensions_and_invalid_nonfinite_rows_rejected(tmp_path):
    store, vectors = prepare(tmp_path / "mixed.sqlite3", n=10)
    store.add(
        ids=["dim-3"],
        documents=["invented small"],
        embeddings=[[0.0, 1.0, 0.0]],
        metadatas=[
            trusted_chunk_metadata(
                owner="tenant_A",
                doc_name="small",
                text="invented small",
                chunk="invented small",
                chunk_index=0,
                untrusted_metadata=None,
            )
        ],
    )
    with sqlite3.connect(store.path) as db:
        db.execute(
            "UPDATE vectors SET embedding=? WHERE id=?",
            (np.full((24,), np.nan, dtype=np.float32).tobytes(), "row_0000"),
        )
    with acting_as("tenant_A"):
        result = lab.exact_batched_query(store.path, vectors[1], batch_size=4)
        assert result["eligible"] == 9
        assert result["rejected"] == 2


def test_small_benchmark_matches_full_rank_on_all_synthetic_queries(tmp_path):
    result = lab.benchmark(tmp_path / "bench", sizes=(300,), dimension=64, runs=9)[0]
    assert result["all_orderings_equal"], result
    assert result["observed_recall_at_5"] == 1.0
    assert result["identical_topk_order_queries"] == 9
    assert result["sqlite_bytes"] > 0


def test_cli_does_not_run_without_opt_in_or_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "ROOT", tmp_path)
    assert lab.main([]) == 0
    with pytest.raises(PermissionError):
        lab.main(["--run", "--output", "C:/out.json"])
    labroot = tmp_path / ".tmp/ml315"
    labroot.mkdir(parents=True)
    old = labroot / "before.json"
    old.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit):
        lab.main(["--run", "--output", ".tmp/ml315/before.json"])
    assert old.read_text(encoding="utf-8") == "keep"


def test_warm_snapshot_preserves_exact_ranking_ties_and_zero_norm(tmp_path):
    src = tmp_path / "warm-equal.sqlite3"
    store = LocalVectorCollection(src)
    embeddings = [
        [1.0, 0.0, 0.0, 0.0],
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 0.0],
        [-1.0, 0.0, 0.0, 0.0],
    ]
    docs = ["first-tie", "second-tie", "zero-vector", "opposite"]
    meta = [
        trusted_chunk_metadata(
            owner="tenant_A",
            doc_name=doc,
            text=doc,
            chunk=doc,
            chunk_index=i,
            untrusted_metadata=None,
        )
        for i, doc in enumerate(docs)
    ]
    store.add(
        ids=["z", "a", "zero", "opposite"],
        embeddings=embeddings,
        documents=docs,
        metadatas=meta,
    )
    with acting_as("tenant_A"), lab.WarmExactSnapshot(src, dimension=4) as warm:
        assert warm.vector_bytes == 4 * 4 * 4 + 4 * 4
        for query in ([1.0, 0.0, 0.0, 0.0], [0.0, 0.0, 0.0, 0.0], [-1.0, 0.0, 0.0, 0.0]):
            query = np.array(query, np.float32)
            old = store.query(query_embeddings=[query.tolist()], n_results=4)
            new = warm.query(query, n_results=4)
            assert new["ids"] == old["ids"][0]
            assert np.allclose(new["distances"], old["distances"][0], atol=1e-12)


def test_warm_snapshot_refuses_foreign_owner_and_changed_sqlite(tmp_path):
    store, vectors = prepare(tmp_path / "version.sqlite3", n=30)
    with acting_as("tenant_A"), lab.WarmExactSnapshot(store.path, dimension=24) as warm:
        assert warm.query(vectors[2])["ids"]
        with acting_as("tenant_B"), pytest.raises(PermissionError):
            warm.query(vectors[2])
        store.delete(ids=["row_0002"])
        with pytest.raises(RuntimeError, match="changed"):
            warm.query(vectors[2])
    with acting_as("tenant_A"), lab.WarmExactSnapshot(store.path, dimension=24) as fresh:
        assert "row_0002" not in fresh.query(vectors[2])["ids"]


def test_warm_snapshot_fails_closed_on_managed_and_foreign_sources(tmp_path):
    store, vectors = prepare(tmp_path / "warm-secure.sqlite3", n=18)
    other = "foreign-private-document"
    managed = "managed-document-without-attestation"
    store.add(
        ids=["other", "unverified-managed"],
        documents=[other, managed],
        embeddings=[vectors[0].tolist(), vectors[0].tolist()],
        metadatas=[
            trusted_chunk_metadata(
                owner="tenant_B",
                doc_name="other",
                text=other,
                chunk=other,
                chunk_index=0,
                untrusted_metadata=None,
            ),
            {
                **trusted_chunk_metadata(
                    owner="tenant_A",
                    doc_name="managed",
                    text=managed,
                    chunk=managed,
                    chunk_index=0,
                    untrusted_metadata=None,
                ),
                "provenance_mode": "managed",
            },
        ],
    )
    with acting_as("tenant_A"), lab.WarmExactSnapshot(store.path, dimension=24) as warm:
        assert len(warm.ids) == 18
        result = warm.query(vectors[0])
        assert "other" not in result["ids"]
        assert "unverified-managed" not in result["ids"]
        assert result["provenance_managed_verified"] is False
    with acting_as("tenant_B"), lab.WarmExactSnapshot(store.path, dimension=24) as warm_b:
        assert warm_b.ids == ["other"]


def test_warm_snapshot_validates_memory_budgets_and_closed_state(tmp_path):
    store, vectors = prepare(tmp_path / "limit.sqlite3", n=17)
    with acting_as("tenant_A"):
        with pytest.raises(ValueError, match="exceeds"):
            lab.WarmExactSnapshot(store.path, dimension=24, max_vectors=12)
        warm = lab.WarmExactSnapshot(store.path, dimension=24)
        warm.close()
        with pytest.raises(RuntimeError, match="closed"):
            warm.query(vectors[0])
        with pytest.raises(ValueError):
            lab.WarmExactSnapshot(store.path, dimension=4096)


def test_warm_benchmark_9_of_9_equal_to_legacy(tmp_path):
    result = lab.benchmark(tmp_path / "warmbench", sizes=(240,), dimension=64, runs=9)[0]
    assert result["warm_cache_all_rank_equal"], result
    assert result["warm_cache_order_matches"] == 9
    assert result["warm_cache_indexed_chunks"] == 240
    assert result["warm_cache_vector_bytes"] == 240 * (64 * 4 + 4)
    assert result["warm_cache_p95_nearest_rank_ms"] >= result["warm_cache_p50_ms"]
