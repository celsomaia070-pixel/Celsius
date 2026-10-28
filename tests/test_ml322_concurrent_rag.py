"""ML.3.22: subprocess isolation, mid-query revocation and offline encoder gates."""

import numpy as np
import pytest

from scripts.benchmark_ml322_concurrent_rag import main as concurrent_main
from scripts.benchmark_ml322_concurrent_rag import run as concurrent_run
from scripts.benchmark_ml322_real_encoder import main as real_main
from scripts.benchmark_ml322_real_encoder import run as real_run


def test_parallel_processes_and_external_tombstone(tmp_path):
    report = concurrent_run(tmp_path / "concurrent", accounts=2, rows=80, queries=2)
    assert report["status"] == "synthetic_concurrency_pass", report
    assert report["query_pairs"] == report["identical_top5_pairs"] == 4
    assert report["overlapping_process_queries"]
    assert report["revocation_committed_at_delivery_boundary"]
    assert report["revoked_managed_document_not_delivered"]
    assert report["old_local_ledger_restore_remains_denied"]
    assert report["preflight_external_tombstones_missing"] == 0
    assert report["worker_exit_codes"] == [0, 0]
    assert report["cache_enabled_in_normal_installation"] is False
    assert report["preflight_backup_acl_operator_approved"] is False


def test_run_is_explicit_and_limits_are_bounded(tmp_path):
    assert concurrent_main([]) == 0
    assert real_main([]) == 0
    with pytest.raises(ValueError, match="Bounded"):
        concurrent_run(tmp_path / "out-of-bounds", rows=25001)
    with pytest.raises(ValueError, match="Bounded"):
        concurrent_run(tmp_path / "out-of-bounds-accounts", accounts=5)


def test_offline_encoder_wrapper_with_fake_embedding(tmp_path):
    class FakeEncoder:
        def encode(self, lines, **_kwargs):
            vec = np.zeros((len(lines), 1024), dtype=np.float32)
            vec[:, 0] = 1.0
            return vec

    report = real_run(
        tmp_path / "mock-real-encoder",
        encoder_factory=lambda: FakeEncoder(),
        available_ram=8 * 1024**3,
    )
    assert report["status"] == "real_encoder_parity_pass", report
    assert report["matching_top5_pairs"] == 4
    assert report["production_approved"] is False


def test_real_encoder_is_skipped_when_ram_insufficient(tmp_path):
    report = real_run(tmp_path / "low-ram", available_ram=1)
    assert report["status"] == "skipped_low_or_unknown_free_ram"
    assert not (tmp_path / "low-ram").exists()
