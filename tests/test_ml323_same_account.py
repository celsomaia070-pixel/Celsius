"""ML.3.23: secure same-account writer/reader races and known legacy backfill gap."""

from scripts.benchmark_ml323_same_account import main, run
import pytest


def test_same_account_mutations_are_denied_or_revalidated(tmp_path):
    result = run(tmp_path / "same-account", rows=96)
    assert result["security_gates_pass"], result
    assert result["writer_mutations"] == 3
    assert result["worker_exit_codes"] == [0, 0]
    assert result["missing_external_tombstones"] == 0
    assert not result["installed_cache_flag_changed"]
    assert not result["production_approved"]
    checks = result["reader_checks"]
    assert checks["insert_ranking_equal"]
    assert checks["revoke_ranking_equal"]
    assert checks["revoked_source_never_delivered"]
    assert checks["cancel_propagated_without_result"]
    assert checks["deleted_vector_absent"]
    assert checks["managed_still_denied"]
    assert checks["safe_backfill_only"]
    # Preserves evidence of a real difference; no blanket parity claim.
    assert not result["legacy_exact_top5_parity_gate_pass"]
    assert result["status"] == "synthetic_safety_pass_parity_gap"
    assert result["final_rank_comparison"]["extra_cache_candidates"] == 1


def test_synthetic_bounds_and_no_implicit_execution(tmp_path):
    assert main([]) == 0
    with pytest.raises(ValueError, match="bounded range"):
        run(tmp_path / "too-big", rows=25001)
    with pytest.raises(ValueError, match="bounded range"):
        run(tmp_path / "too-short", rows=32)
    assert not (tmp_path / "too-big").exists()


def test_authorized_topk_closes_gap_without_changing_historical_control(tmp_path):
    result = run(tmp_path / "authorized-contract", rows=96, contract="authorized_top_k")
    assert result["security_gates_pass"], result
    assert result["legacy_exact_top5_parity_gate_pass"], result
    assert result["status"] == "synthetic_same_account_pass"
    assert result["final_rank_comparison"]["legacy_count"] == 5
    assert result["final_rank_comparison"]["cached_count"] == 5
    assert result["final_rank_comparison"]["extra_cache_candidates"] == 0
