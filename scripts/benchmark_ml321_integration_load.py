"""ML.3.21 — isolated integrated exact-cache vs legacy RAG load experiment.

Synthetic account SQLite, invented content, offline stub embeddings only.
Never enables the cache in the installed configuration; --run is required.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.rag import RAGService  # noqa: E402
from core.operation_control import OperationCancelled, bind_control  # noqa: E402
from core.rag_experimental_cache import AccountMatrix, MultiTenantCache  # noqa: E402
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from scripts.benchmark_ml0_decision import block_network  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml315_exact_batched import nearest_rank  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml317_resilience import backup_database, restore_database  # noqa: E402

DIMENSION = 64


class StubEncoder:
    """Fixed, local, deterministic query embedding; never downloads models."""

    def encode(self, lines, **_kwargs):
        result = np.zeros((len(lines), DIMENSION), dtype=np.float32)
        for i, line in enumerate(lines):
            result[i, int(line.rsplit("-", 1)[-1]) % 8] = 1.0
        return result


def _rss_bytes():
    try:
        import psutil

        return psutil.Process().memory_info().rss
    except ImportError:
        pass
    if sys.platform != "win32":
        return None
    # psutil is optional. Windows working-set RSS via the OS is sufficient
    # for an observed sample; do not pretend it is a continuous peak.
    try:
        import ctypes
        from ctypes import wintypes

        class ProcessMemoryCounters(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("page_faults", wintypes.DWORD),
                ("peak_working_set", ctypes.c_size_t),
                ("working_set", ctypes.c_size_t),
                ("quota_peak_paged", ctypes.c_size_t),
                ("quota_paged", ctypes.c_size_t),
                ("quota_peak_nonpaged", ctypes.c_size_t),
                ("quota_nonpaged", ctypes.c_size_t),
                ("pagefile", ctypes.c_size_t),
                ("peak_pagefile", ctypes.c_size_t),
            ]

        kernel = ctypes.WinDLL("kernel32")
        psapi = ctypes.WinDLL("psapi")
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [
            ctypes.c_void_p,
            ctypes.POINTER(ProcessMemoryCounters),
            wintypes.DWORD,
        ]
        counters = ProcessMemoryCounters()
        counters.cb = ctypes.sizeof(counters)
        if psapi.GetProcessMemoryInfo(
            kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb
        ):
            return int(counters.working_set)
    except (OSError, AttributeError, ValueError):
        pass
    return None


def _p(values):
    return {
        "n": len(values),
        "p50_ms": round(float(nearest_rank(values, 0.5)), 2) if values else None,
        "p95_ms": round(float(nearest_rank(values, 0.95)), 2) if values else None,
    }


def run(
    scratch: Path,
    *,
    rows_per_account: int = 2500,
    accounts: int = 4,
    queries: int = 3,
    budget_mb: int = 8,
    max_cached_accounts: int = 2,
) -> dict:
    if not (33 <= rows_per_account <= 100_000 and 3 <= accounts <= 8):
        raise ValueError("Use 33..100000 rows and 3..8 synthetic accounts.")
    if not (2 <= queries <= 30 and 8 <= budget_mb <= 512):
        raise ValueError("Use 2..30 queries and 8..512 MiB budget.")
    if not 1 <= max_cached_accounts < accounts:
        raise ValueError("Cache account limit must be positive and less than accounts.")

    cfg = settings_for(scratch)
    cfg.rag.enable_hybrid_search = False
    cfg.rag.enable_reranking = False
    default_off = not cfg.rag.experimental_exact_cache
    cfg.rag.experimental_cache_budget_mb = budget_mb
    cfg.rag.experimental_cache_max_accounts = max_cached_accounts
    authority = scratch / "external_authority"
    authority.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(authority, data_dir=cfg.data_dir)
    owners = [f"synthetic_{i}" for i in range(accounts)]
    rss_start = _rss_bytes()
    rss_peak = rss_start

    def sample_rss():
        nonlocal rss_peak
        current = _rss_bytes()
        if current is not None:
            rss_peak = max(rss_peak or 0, current)

    with (
        block_network(),
        patch.dict(os.environ, {ENV_ROOT: str(authority)}),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
    ):
        began = time.perf_counter()
        fixtures = {}
        for owner in owners:
            fixtures[owner] = tenant_fixture(
                cfg.data_dir, owner, dims=DIMENSION, raw_count=rows_per_account - 1
            )
            sample_rss()
        fixture_seconds = round(time.perf_counter() - began, 2)

        with acting_as(owners[0]):
            old_cfg = cfg.model_copy(deep=True)
            old_cfg.rag.experimental_exact_cache = False
            legacy = RAGService(settings=old_cfg)
            cfg.rag.experimental_exact_cache = True  # disposable in-memory fixture ONLY
            experimental = RAGService(settings=cfg)
        latency_old, latency_cold, latency_warm = [], [], []
        matching = 0
        samples = 0
        isolated = True
        cancelled = False
        denied_without_fallback = False
        revocation_during_query_safe = False
        access_revocation_during_query_blocked = False
        rollback_safe = False
        max_matrix_bytes = 0
        max_entries = 0
        evictions = 0
        fallbacks_before_faults = 0

        try:
            assert experimental._experimental_cache is None  # lazy opt-in
            for owner in owners:
                with acting_as(owner):
                    for ix in range(queries):
                        prompt = f"probe-{ix % 8}"
                        tick = time.perf_counter()
                        expected = legacy._dense_search(prompt, 5)[0]
                        latency_old.append((time.perf_counter() - tick) * 1000)
                        tick = time.perf_counter()
                        actual = experimental._dense_search(prompt, 5)[0]
                        latency = (time.perf_counter() - tick) * 1000
                        (latency_cold if ix == 0 else latency_warm).append(latency)
                        matching += int(expected == actual)
                        samples += 1
                        isolated &= all(
                            item == f"managed-{owner}" or item.startswith(f"raw-{owner}-")
                            for item in actual
                        )
                        manager = experimental._experimental_cache
                        if manager is not None:
                            max_entries = max(max_entries, len(manager._entries))
                            max_matrix_bytes = max(max_matrix_bytes, manager.memory_bytes)
                        sample_rss()

            manager = experimental._experimental_cache
            assert manager is not None
            evictions = manager.evictions
            fallbacks_before_faults = experimental._experimental_cache_fallbacks
            target = owners[-1]
            with acting_as(target):
                # Cancellation during a warm scan must propagate, not quietly
                # retry the legacy query as if the user had not cancelled.
                from core import rag_experimental_cache as cache_mod

                original_score = cache_mod._score_scalar
                state = {"cancel": False}

                def cancel_after_score(*args):
                    value = original_score(*args)
                    state["cancel"] = True
                    return value

                with (
                    patch.object(cache_mod, "_score_scalar", cancel_after_score),
                    bind_control(lambda: state["cancel"]),
                ):
                    try:
                        experimental._dense_search("probe-0", 5)
                    except OperationCancelled:
                        cancelled = True
                cancelled &= experimental._experimental_cache_fallbacks == fallbacks_before_faults

                # Revocation occurs *inside* the cached scan at the final
                # delivery boundary, not before query begins.
                receipt = fixtures[target]["receipt"]
                ledger = fixtures[target]["ledger"]
                backup = scratch / "ledger-before-revoke.sqlite3"
                backup_database(ledger.path, backup)
                original_query = AccountMatrix.query
                triggered = {"done": False}

                def revoke_before_delivery(entry, value, **kwargs):
                    if entry.owner == target and not triggered["done"]:

                        def revoke():
                            triggered["done"] = True
                            ledger.revoke(receipt.record_id)

                        kwargs["before_return"] = revoke
                    return original_query(entry, value, **kwargs)

                with patch.object(AccountMatrix, "query", revoke_before_delivery):
                    after = experimental._dense_search("probe-0", 5)[0]
                revocation_during_query_safe = (
                    triggered["done"] and fixtures[target]["managed_id"] not in after
                )
                # Restoring only the restorable ledger may never resurrect an
                # externally tombstoned managed source.
                restore_database(backup, ledger.path)
                rollback = experimental._dense_search("probe-0", 5)[0]
                rollback_safe = fixtures[target]["managed_id"] not in rollback

                # Revoke account's knowledge-read authorization while the
                # already-running cached scan is approaching delivery.
                from core.resource_access import Principal, bind_principal

                account = SimpleNamespace(
                    id=target,
                    is_active=True,
                    role=SimpleNamespace(value="user"),
                    module_permissions={"knowledge": ["read", "write"]},
                    module_permissions_version=1,
                )
                live_principal = Principal(target, "user", (("knowledge", ("read", "write")),))
                revoked_midscan = {"done": False}

                def revoke_access_at_delivery(entry, value, **kwargs):
                    if entry.owner == target and not revoked_midscan["done"]:

                        def revoke_access():
                            revoked_midscan["done"] = True
                            account.module_permissions["knowledge"] = []

                        kwargs["before_return"] = revoke_access
                    return original_query(entry, value, **kwargs)

                before_access = experimental._experimental_cache_fallbacks
                with (
                    bind_principal(live_principal, resolver=lambda _id: account),
                    patch.object(AccountMatrix, "query", revoke_access_at_delivery),
                ):
                    try:
                        experimental._dense_search("probe-0", 5)
                    except PermissionError:
                        access_revocation_during_query_blocked = True
                access_revocation_during_query_blocked &= (
                    revoked_midscan["done"]
                    and experimental._experimental_cache_fallbacks == before_access
                )

                before_policy = experimental._experimental_cache_fallbacks
                with patch.object(
                    MultiTenantCache, "query", side_effect=PermissionError("synthetic denial")
                ):
                    try:
                        experimental._dense_search("probe-0", 5)
                    except PermissionError:
                        denied_without_fallback = True
                denied_without_fallback &= (
                    before_policy == experimental._experimental_cache_fallbacks
                )
            sample_rss()
        finally:
            legacy.close()
            experimental.close()
        closed = experimental._experimental_cache is None and not manager._entries

    resource_cap = budget_mb * 1024**2
    passed = all(
        (
            default_off,
            samples == accounts * queries,
            matching == samples,
            isolated,
            evictions >= accounts - max_cached_accounts,
            max_entries <= max_cached_accounts,
            max_matrix_bytes <= resource_cap,
            cancelled,
            revocation_during_query_safe,
            rollback_safe,
            access_revocation_during_query_blocked,
            denied_without_fallback,
            closed,
            fallbacks_before_faults == 0,
        )
    )
    return {
        "stage": "ML.3.21",
        "status": "synthetic_gates_pass" if passed else "synthetic_gate_failed",
        "configured_cache_enabled_in_installation": False,
        "default_flag_off": default_off,
        "data": {
            "synthetic": True,
            "accounts": accounts,
            "rows_per_account": rows_per_account,
            "total_rows": accounts * rows_per_account,
            "dim": DIMENSION,
            "query_pairs": samples,
        },
        "top5_identical_pairs": matching,
        "no_cross_account_ids": isolated,
        "legacy_ms": _p(latency_old),
        "cache_first_per_account_ms": _p(latency_cold),
        "cache_warm_ms": _p(latency_warm),
        "setup_seconds": fixture_seconds,
        "cache_lru_evictions": evictions,
        "max_accounts_resident": max_entries,
        "max_matrix_bytes": max_matrix_bytes,
        "budget_bytes": resource_cap,
        "rss_initial_bytes": rss_start,
        "rss_peak_observed_bytes": rss_peak,
        "cache_cancel_propagated_without_fallback": cancelled,
        "revocation_during_query_denied": revocation_during_query_safe,
        "access_revocation_during_query_denied": access_revocation_during_query_blocked,
        "revocation_after_ledger_restore_denied": rollback_safe,
        "permission_error_no_fallback": denied_without_fallback,
        "resources_closed": closed,
        "fallbacks_before_fault_injections": fallbacks_before_faults,
        "real_encoder_tested": False,
        "real_customer_data_used": False,
        "production_approved": False,
        "limit": "Serial query latency; RSS sampled between operations, not continuous peak.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--accounts", type=int, default=4)
    parser.add_argument("--rows-per-account", type=int, default=2500)
    parser.add_argument("--queries", type=int, default=3)
    parser.add_argument("--budget-mb", type=int, default=8)
    parser.add_argument("--max-cached-accounts", type=int, default=2)
    parser.add_argument("--output", default=".tmp/ml321/integration-load.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = ROOT / ".tmp" / "ml321"
    root.mkdir(parents=True, exist_ok=True)
    destination = validate_managed_path(ROOT / args.output, data_root=root)
    if destination.exists() or destination.suffix != ".json":
        parser.error("Use a new .json filename under .tmp/ml321")
    with tempfile.TemporaryDirectory(prefix="synthetic-load-", dir=root) as directory:
        result = run(
            Path(directory),
            accounts=args.accounts,
            rows_per_account=args.rows_per_account,
            queries=args.queries,
            budget_mb=args.budget_mb,
            max_cached_accounts=args.max_cached_accounts,
        )
    atomic_write_json(destination, result)
    print(
        {
            "status": result["status"],
            "rank_pairs": result["top5_identical_pairs"],
            "pairs_total": result["data"]["query_pairs"],
            "output": str(destination.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if result["status"] == "synthetic_gates_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
