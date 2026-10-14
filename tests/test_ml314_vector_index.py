"""ML.3.14 shadow index: precision/scope/safety vs exact search (synthetic)."""

from __future__ import annotations

import json
import sqlite3

import numpy as np
import pytest

from scripts import benchmark_ml314_vector_index as lab
from scripts.benchmark_ml311_provenance import acting_as


@pytest.fixture
def indexed(tmp_path):
    db = tmp_path / "account.sqlite3"
    fixture = lab.load_synthetic(db, count=840, dimension=64)
    planes = lab.planes_for(64)
    with acting_as("tenant_A"):
        setup = lab.make_index(db, planes=planes)
    assert setup["indexed"] == 840
    return db, fixture, planes


def test_same_query_same_owner_top1_in_exact_and_shadow(indexed):
    db, fixture, planes = indexed
    source_id, query = fixture["probes"][0]
    with acting_as("tenant_A"):
        ground_truth = fixture["store"].query(query_embeddings=[query.tolist()], n_results=5)
        assert ground_truth["ids"][0][0] == source_id
        for radius in (0, 1, 2):
            result = lab.shadow_query(db, query, planes, radius=radius)
            assert result["ids"][0] == source_id
            assert result["eligible"] >= 1


def test_shadow_bucket_superset_yields_nondecreasing_true_recall(indexed):
    db, fixture, planes = indexed
    query = fixture["probes"][2][1]
    with acting_as("tenant_A"):
        ground_truth = set(
            fixture["store"].query(query_embeddings=[query.tolist()], n_results=5)["ids"][0]
        )
        recalls = [
            len(set(lab.shadow_query(db, query, planes, radius=r)["ids"]) & ground_truth)
            for r in (0, 1, 2)
        ]
    assert recalls[0] <= recalls[1] <= recalls[2]


def test_tenant_b_can_never_see_tenant_a_index(indexed):
    db, fixture, planes = indexed
    query = fixture["probes"][0][1]
    with acting_as("tenant_B"):
        assert lab.shadow_query(db, query, planes, radius=2) == {
            "ids": [],
            "eligible": 0,
            "buckets": 37,
        }


def test_stale_tampered_and_managed_records_fail_closed(indexed):
    db, fixture, planes = indexed
    target, query = fixture["probes"][0]
    # A direct SQLite attacker changing text without changing checksum:
    # production integrity check must disqualify the row.
    with sqlite3.connect(db) as conn:
        conn.execute(
            "UPDATE vectors SET document=? WHERE id=?",
            ("tampered source bytes", target),
        )
    with acting_as("tenant_A"):
        assert target not in lab.shadow_query(db, query, planes, radius=2)["ids"]
    # Managed provenance cannot be implicitly certified by ANN metadata.
    other, other_query = fixture["probes"][1]
    with sqlite3.connect(db) as conn:
        meta = json.loads(
            conn.execute("SELECT metadata FROM vectors WHERE id=?", (other,)).fetchone()[0]
        )
        meta["provenance_mode"] = "managed"
        conn.execute("UPDATE vectors SET metadata=? WHERE id=?", (json.dumps(meta), other))
    with acting_as("tenant_A"):
        assert other not in lab.shadow_query(db, other_query, planes, radius=2)["ids"]


def test_zero_invalid_and_bad_bucket_radius(indexed):
    db, fixture, planes = indexed
    query = fixture["probes"][0][1]
    with acting_as("tenant_A"):
        with pytest.raises(ValueError):
            lab.shadow_query(db, np.ones(65, dtype=np.float32), planes)
        with pytest.raises(ValueError):
            lab.shadow_query(db, np.full((64,), np.nan, dtype=np.float32), planes)
        with pytest.raises(ValueError):
            lab.shadow_query(db, query, planes, radius=3)


def test_index_build_does_not_modify_raw_source_vectors(indexed):
    db, fixture, planes = indexed
    before = fixture["store"].count()
    with acting_as("tenant_A"):
        result = lab.make_index(db, planes=planes)
    assert result["indexed"] == 840
    assert fixture["store"].count() == before


def test_small_real_sqlite_exact_comparison_reports_recall_and_latency(tmp_path):
    with acting_as("tenant_A"):
        values = lab.benchmark(tmp_path / "benchmark", sizes=(200,), dimension=64)
    result = values[0]
    assert result["chunks"] == 200
    assert result["shadow_index"]["indexed"] == 200
    assert result["exact_baseline"]["query_count"] == 7
    for mode in result["lsh_radius"].values():
        assert mode["query_count"] == 7
        assert 0 <= mode["recall_at_5"] <= 1
        assert 0 <= mode["top1_hit_rate"] <= 1
        assert mode["query_p95_nearest_rank_ms"] >= mode["query_p50_ms"]
    # With nested buckets, exact-recall cannot decline as radius expands.
    # Scores are reranked by exact cosine in the eligible subset.
    recalls = [result["lsh_radius"][str(r)]["recall_per_query"] for r in range(3)]
    for i in range(7):
        assert recalls[0][i] <= recalls[1][i] <= recalls[2][i]


def test_main_is_inert_unless_explicitly_run(tmp_path, monkeypatch):
    monkeypatch.setattr(lab, "ROOT", tmp_path)
    assert lab.main([]) == 0
    with pytest.raises(PermissionError):
        lab.main(["--run", "--output", "C:/disallowed.json"])
    area = tmp_path / ".tmp/ml314"
    area.mkdir(parents=True)
    output = area / "existing.json"
    output.write_text("unchanged", encoding="utf-8")
    with pytest.raises(SystemExit):
        lab.main(["--run", "--output", ".tmp/ml314/existing.json"])
    assert output.read_text("utf-8") == "unchanged"


def test_shadow_index_builder_requires_trusted_principal(indexed):
    db, _fixture, planes = indexed
    with acting_as("tenant_B"), pytest.raises(PermissionError, match="escopo"):
        lab.make_index(db, planes=planes, owner="tenant_A")
    with acting_as("tenant_B"):
        # A B-authenticated caller cannot write another owner's sidecar:
        # its only eligible metadata would be B, so it indexes zero rows.
        result = lab.make_index(db, planes=planes)
        assert result["indexed"] == 0


def test_unmanaged_legacy_local_shadow_is_denied(indexed):
    from core.resource_access import LOCAL, bind_principal

    db, fixture, planes = indexed
    query = fixture["probes"][0][1]
    with bind_principal(LOCAL):
        with pytest.raises(PermissionError, match="legado"):
            lab.shadow_query(db, query, planes)
        with pytest.raises(PermissionError):
            lab.make_index(db, planes=planes)
