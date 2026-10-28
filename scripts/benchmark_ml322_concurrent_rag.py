"""ML.3.22: simultaneous processes querying experimental RAG cache offline.

Safe by default. --run only, disposable synthetic databases and authority,
no changes to installed settings, real users or production services.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import queue
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.rag import RAGService  # noqa: E402
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from core.rag_source_provenance import SourceLedger  # noqa: E402
from scripts.benchmark_ml0_decision import block_network  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml317_resilience import backup_database, restore_database  # noqa: E402
from scripts.benchmark_ml321_integration_load import StubEncoder, _p  # noqa: E402
from scripts.preflight_ml319_external_authority import preflight  # noqa: E402


def _child_rss(pid: int) -> int | None:
    """Working set at one instant. No extra packages or private process data."""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wintypes.DWORD),
                ("faults", wintypes.DWORD),
                ("peak_working_set", ctypes.c_size_t),
                ("working_set", ctypes.c_size_t),
                ("a", ctypes.c_size_t),
                ("b", ctypes.c_size_t),
                ("c", ctypes.c_size_t),
                ("d", ctypes.c_size_t),
                ("e", ctypes.c_size_t),
                ("f", ctypes.c_size_t),
            ]

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        psapi = ctypes.WinDLL("psapi", use_last_error=True)
        psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(PMC), wintypes.DWORD]
        psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
        handle = kernel.OpenProcess(0x0400 | 0x0010, False, pid)
        if not handle:
            return None
        try:
            record = PMC()
            record.cb = ctypes.sizeof(record)
            return (
                int(record.working_set)
                if psapi.GetProcessMemoryInfo(handle, ctypes.byref(record), record.cb)
                else None
            )
        finally:
            kernel.CloseHandle(handle)
    try:
        import psutil

        return psutil.Process(pid).memory_info().rss
    except (ImportError, OSError):
        return None


def _worker(scratch, owner, is_revocation_target, repeats, start, resume, messages):
    """Actual separate Python process, not just threads sharing one RAG service."""
    old = None
    cached = None
    try:
        cfg = settings_for(Path(scratch))
        cfg.rag.enable_hybrid_search = False
        cfg.rag.enable_reranking = False
        cfg.rag.experimental_cache_budget_mb = 8
        cfg.rag.experimental_cache_max_accounts = 2
        cfg.rag.experimental_exact_cache = True
        with (
            patch.dict(os.environ, {ENV_ROOT: str(Path(scratch) / "authority")}),
            block_network(),
            patch.object(RAGService, "_get_model", lambda _self: StubEncoder()),
            acting_as(owner),
        ):
            legacy_cfg = cfg.model_copy(deep=True)
            legacy_cfg.rag.experimental_exact_cache = False
            old = RAGService(settings=legacy_cfg)
            cached = RAGService(settings=cfg)
            messages.put(("ready", owner, os.getpid()))
            if not start.wait(50):
                raise TimeoutError("Start gate was not released")
            began = time.monotonic()
            matches = 0
            pairs = 0
            isolated = True
            latency_original = []
            latency_cache = []
            revoked_not_exposed = False
            for i in range(repeats):
                prompt = f"probe-{i % 8}"
                tick = time.perf_counter()
                expected = old._dense_search(prompt, 5)[0]
                latency_original.append((time.perf_counter() - tick) * 1000)
                tick = time.perf_counter()
                if is_revocation_target and i == 0:
                    # Parent will revoke durable source at this exact
                    # before-return boundary; no customer data is involved.
                    from core.rag_experimental_cache import AccountMatrix

                    original_query = AccountMatrix.query
                    entered = [False]

                    def pause_delivery(
                        entry, vector, *, entered=entered, original_query=original_query, **kwargs
                    ):
                        if entry.owner == owner and not entered[0]:
                            entered[0] = True

                            def wait_for_parent():
                                messages.put(("delivery_boundary", owner, 0))
                                if not resume.wait(30):
                                    raise TimeoutError("Revocation gate timed out")

                            kwargs["before_return"] = wait_for_parent
                        return original_query(entry, vector, **kwargs)

                    with patch.object(AccountMatrix, "query", pause_delivery):
                        actual = cached._dense_search(prompt, 5)[0]
                else:
                    actual = cached._dense_search(prompt, 5)[0]
                latency_cache.append((time.perf_counter() - tick) * 1000)
                if is_revocation_target and i == 0:
                    # Original result precedes the revocation. Query again to
                    # compare results after parent has revoked the source.
                    expected = old._dense_search(prompt, 5)[0]
                    revoked_not_exposed = f"managed-{owner}" not in actual
                matches += int(actual == expected)
                pairs += 1
                isolated &= all(
                    item == f"managed-{owner}" or item.startswith(f"raw-{owner}-")
                    for item in actual
                )
            manager = cached._experimental_cache
            messages.put(
                (
                    "done",
                    owner,
                    {
                        "pairs": pairs,
                        "identical": matches,
                        "isolated": isolated,
                        "revocation_target_denied": revoked_not_exposed
                        if is_revocation_target
                        else None,
                        "legacy_ms": _p(latency_original),
                        "cache_ms": _p(latency_cache),
                        "elapsed_s": round(time.monotonic() - began, 3),
                        "cache_fallbacks": cached._experimental_cache_fallbacks,
                        "cached_matrix_bytes": manager.memory_bytes if manager else 0,
                        "cache_accounts_resident": len(manager._entries) if manager else 0,
                        "start_monotonic": began,
                        "finish_monotonic": time.monotonic(),
                    },
                )
            )
    except BaseException as exc:
        messages.put(("error", owner, type(exc).__name__))
    finally:
        for service in (cached, old):
            if service is not None:
                service.close()


def run(
    scratch: Path,
    *,
    accounts: int = 3,
    rows: int = 1000,
    queries: int = 3,
    sample_interval: float = 0.05,
) -> dict:
    if not 2 <= accounts <= 4 or not 33 <= rows <= 25_000:
        raise ValueError("Bounded synthetic workload: 2..4 accounts, 33..25000 rows")
    if not 2 <= queries <= 20 or not 0.02 <= sample_interval <= 0.5:
        raise ValueError("Bounded repetitions / RSS sample interval")
    scratch = Path(scratch)
    data = scratch / "data"
    authority = scratch / "authority"
    authority.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(authority, data_dir=data)
    owners = [f"test_account_{i}" for i in range(accounts)]
    with block_network(), patch.dict(os.environ, {ENV_ROOT: str(authority)}):
        for owner in owners:
            tenant_fixture(data, owner, dims=64, raw_count=rows - 1)
    # Snapshot represents an old, restorable application backup. External
    # revocation authority is intentionally *not* included in this backup.
    legacy_ledger_snapshot = scratch / "ledger-before-revocation.sqlite3"
    backup_database(data / "documents" / "rag_source_ledger.sqlite3", legacy_ledger_snapshot)

    ctx = multiprocessing.get_context("spawn")
    start = ctx.Event()
    resume = ctx.Event()
    messages = ctx.Queue()
    processes = [
        ctx.Process(
            target=_worker,
            args=(str(scratch), owner, idx == 0, queries, start, resume, messages),
            daemon=False,
        )
        for idx, owner in enumerate(owners)
    ]
    peak_sum_rss = None
    peak_per_worker = [0] * accounts
    samples = 0
    seen_pids = {}
    errors = []
    outcomes = {}
    revoked = False
    start_released = False
    deadline = time.monotonic() + 100

    def sample():
        nonlocal peak_sum_rss, samples
        rss_values = [_child_rss(p.pid) for p in processes if p.pid and p.is_alive()]
        measured = [v for v in rss_values if v is not None]
        if measured:
            samples += 1
            # Sum only when all workers are alive and all RSS reads succeed.
            if len(measured) == len(processes):
                current = sum(measured)
                peak_sum_rss = max(current, peak_sum_rss or 0)
            for idx, proc in enumerate(processes):
                if proc.pid:
                    val = _child_rss(proc.pid)
                    if val is not None:
                        peak_per_worker[idx] = max(peak_per_worker[idx], val)

    try:
        for process in processes:
            process.start()
        while len(outcomes) + len(errors) < accounts and time.monotonic() < deadline:
            sample()
            try:
                kind, owner, payload = messages.get(timeout=sample_interval)
            except queue.Empty:
                if any(p.exitcode not in (None, 0) for p in processes):
                    errors.append("worker_terminated")
                    break
                continue
            if kind == "ready":
                seen_pids[owner] = payload
                if len(seen_pids) == accounts:
                    start_released = True
                    start.set()
            elif kind == "delivery_boundary":
                # The revocation is committed to the real temporary ledger
                # and external tombstones BEFORE releasing this process.
                with patch.dict(os.environ, {ENV_ROOT: str(authority)}), acting_as(owner):
                    SourceLedger(data).revoke(f"record-{owner}")
                revoked = True
                resume.set()
            elif kind == "done":
                outcomes[owner] = payload
            elif kind == "error":
                errors.append(payload)
        if len(outcomes) != accounts:
            errors.append("worker_timeout_or_incomplete")
    finally:
        resume.set()
        start.set()
        for p in processes:
            p.join(timeout=3)
            if p.is_alive():
                p.terminate()
                p.join(timeout=3)
        messages.close()
        messages.join_thread()
    result_rows = [outcomes.get(owner) for owner in owners]
    reported = [row for row in result_rows if row]
    begins = [r["start_monotonic"] for r in reported]
    ends = [r["finish_monotonic"] for r in reported]
    overlap = len(reported) == accounts and max(begins) < min(ends)

    # Disaster-recovery fault injection: only the app's earlier ledger is
    # restored, never the external tombstone. Both the old and cache path
    # must continue denying the revoked managed source in a NEW service.
    restore_safe = False
    if revoked and len(outcomes) == accounts:
        restore_database(legacy_ledger_snapshot, data / "documents" / "rag_source_ledger.sqlite3")
        cfg = settings_for(scratch)
        cfg.rag.experimental_exact_cache = True
        cfg.rag.enable_hybrid_search = False
        cfg.rag.enable_reranking = False
        old_cfg = cfg.model_copy(deep=True)
        old_cfg.rag.experimental_exact_cache = False
        with (
            patch.dict(os.environ, {ENV_ROOT: str(authority)}),
            block_network(),
            patch.object(RAGService, "_get_model", lambda _self: StubEncoder()),
            acting_as(owners[0]),
        ):
            original_service = RAGService(settings=old_cfg)
            cache_service = RAGService(settings=cfg)
            try:
                id_to_deny = f"managed-{owners[0]}"
                still_stored = bool(cache_service.collection.get_by_ids([id_to_deny]))
                before = original_service._dense_search("probe-0", 5)[0]
                after = cache_service._dense_search("probe-0", 5)[0]
                restore_safe = still_stored and id_to_deny not in before and id_to_deny not in after
            finally:
                cache_service.close()
                original_service.close()

    # No IDs, sensitive passages, process IDs or full prompts in saved report.
    pre = preflight(data, authority)
    passed = (
        len(reported) == accounts
        and start_released
        and revoked
        and overlap
        and not errors
        and all(r["pairs"] == r["identical"] == queries and r["isolated"] for r in reported)
        and bool(result_rows[0]["revocation_target_denied"])
        and restore_safe
        and pre["local_revocations_missing_external"] == 0
        and pre["production_approved"] is False
        and all(p.exitcode == 0 for p in processes)
    )
    return {
        "stage": "ML.3.22",
        "status": "synthetic_concurrency_pass" if passed else "synthetic_concurrency_failed",
        "accounts": accounts,
        "total_synthetic_vectors": accounts * rows,
        "processes_started": len(seen_pids),
        "overlapping_process_queries": overlap,
        "query_pairs": sum(r["pairs"] for r in reported),
        "identical_top5_pairs": sum(r["identical"] for r in reported),
        "all_ids_account_isolated": all(r["isolated"] for r in reported),
        "revocation_committed_at_delivery_boundary": revoked,
        "revoked_managed_document_not_delivered": bool(
            reported and result_rows[0]["revocation_target_denied"]
        ),
        "old_local_ledger_restore_remains_denied": restore_safe,
        "external_revocation_db_was_not_restored": True,
        "worker_errors": errors,
        "worker_exit_codes": [p.exitcode for p in processes],
        "legacy_per_worker_p50_ms": [r["legacy_ms"]["p50_ms"] for r in reported],
        "cache_per_worker_p50_ms": [r["cache_ms"]["p50_ms"] for r in reported],
        "fallbacks_per_worker": [r["cache_fallbacks"] for r in reported],
        "rss_sample_interval_seconds": sample_interval,
        "rss_samples": samples,
        "rss_peak_sum_bytes_observed": peak_sum_rss,
        "rss_peak_per_worker_bytes_observed": peak_per_worker,
        "preflight_external_tombstones_missing": pre["local_revocations_missing_external"],
        "preflight_backup_acl_operator_approved": False,
        "customer_data_used": False,
        "real_encoder_used": False,
        "cache_enabled_in_normal_installation": False,
        "production_approved": False,
        "measurement_note": "Separate process working sets sampled; incomplete sampling is not a memory limit.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--accounts", type=int, default=3)
    parser.add_argument("--rows", type=int, default=1000)
    parser.add_argument("--queries", type=int, default=3)
    parser.add_argument("--output", default=".tmp/ml322/concurrent-report.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    out_root = ROOT / ".tmp" / "ml322"
    out_root.mkdir(parents=True, exist_ok=True)
    destination = validate_managed_path(ROOT / args.output, data_root=out_root)
    if destination.exists() or destination.suffix != ".json":
        parser.error("Use a new JSON path under .tmp/ml322")
    with tempfile.TemporaryDirectory(prefix="multi-process-", dir=out_root) as area:
        report = run(Path(area), accounts=args.accounts, rows=args.rows, queries=args.queries)
    atomic_write_json(destination, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "pairs": report["identical_top5_pairs"],
                "total": report["query_pairs"],
                "rss_samples": report["rss_samples"],
                "output": str(destination.relative_to(ROOT)),
            }
        )
    )
    return 0 if report["status"] == "synthetic_concurrency_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
