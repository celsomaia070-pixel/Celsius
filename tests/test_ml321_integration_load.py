"""ML.3.21: the benchmark itself is gated and exercises integrated RAG."""

import pytest

from scripts.benchmark_ml321_integration_load import run, main


def test_multitenant_load_has_exact_rank_and_safety_gates(tmp_path):
    result = run(tmp_path / "isolated", rows_per_account=64, accounts=3, queries=2)
    assert result["status"] == "synthetic_gates_pass", result
    assert result["top5_identical_pairs"] == 6
    assert result["cache_lru_evictions"] >= 1
    assert result["cache_cancel_propagated_without_fallback"]
    assert result["revocation_during_query_denied"]
    assert result["access_revocation_during_query_denied"]
    assert result["revocation_after_ledger_restore_denied"]
    assert result["max_matrix_bytes"] <= result["budget_bytes"]
    assert not result["production_approved"]


def test_requires_explicit_run_and_refuses_unbounded_scale(tmp_path):
    assert main([]) == 0
    with pytest.raises(ValueError, match="rows"):
        run(tmp_path / "oversized", rows_per_account=100_001)
    with pytest.raises(ValueError, match="Cache account limit"):
        run(tmp_path / "wrong-limit", accounts=3, max_cached_accounts=3)
