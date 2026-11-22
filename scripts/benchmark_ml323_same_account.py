"""ML.3.23: deterministic cross-process read/write and revocation races.

Disposable synthetic SQLite, exact-cache opt-in *in child test objects only*.
Run with --run; default installation, customer sources and model files untouched.
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import queue
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.rag import RAGService  # noqa: E402
from core.operation_control import OperationCancelled, bind_control  # noqa: E402
from core.rag_isolation import rag_db_path, trusted_chunk_metadata  # noqa: E402
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from core.rag_source_provenance import SourceLedger  # noqa: E402
from core.vector_store import LocalVectorCollection  # noqa: E402
from scripts.benchmark_ml0_decision import block_network  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml321_integration_load import StubEncoder, _p  # noqa: E402
from scripts.benchmark_ml322_concurrent_rag import _child_rss  # noqa: E402
from scripts.preflight_ml319_external_authority import preflight  # noqa: E402

OWNER = "same_account_fixture"
ADDED_ID = "synthetic-added"


def _writer(scratch, requests, replies, output):
    """Independent authorized SQLite writer in the SAME principal as reader."""
    try:
        data = Path(scratch) / "data"
        authority = Path(scratch) / "authority"
        with patch.dict(os.environ, {ENV_ROOT: str(authority)}), block_network(), acting_as(OWNER):
            collection = LocalVectorCollection(rag_db_path(data, OWNER))
            for expected_phase in ("insert", "revoke", "delete"):
                instruction = requests.get(timeout=35)
                if instruction != expected_phase:
                    raise RuntimeError("Unexpected phase order")
                if instruction == "insert":
                    vec = np.zeros(64, dtype=np.float32)
                    vec[0] = 1.0
                    text = "SYNTHETIC_NEW_PASSAGE_ONLY"
                    collection.add(
                        ids=[ADDED_ID],
                        embeddings=[vec.tolist()],
                        documents=[text],
                        metadatas=[
                            trusted_chunk_metadata(
                                owner=OWNER,
                                doc_name="synthetic-new",
                                chunk=text,
                                text=text,
                                chunk_index=100000,
                                untrusted_metadata=None,
                            )
                        ],
                    )
                elif instruction == "revoke":
                    SourceLedger(data).revoke(f"record-{OWNER}")
                else:
                    collection.delete(ids=[ADDED_ID])
                replies.put(instruction)
        output.put(("writer", {"status": "pass", "mutations": 3}))
    except BaseException as exc:
        output.put(("writer", {"status": "failed", "error": type(exc).__name__}))


class LegacyPostFilterReference(RAGService):
    """Historical candidate-limit contract, retained only as a benchmark control."""

    def _exact_dense_results(self, query_embedding, fetch_size):
        return self.collection.query(query_embeddings=query_embedding, n_results=fetch_size)


def _reader(scratch, requests, replies, output, raw_rows, contract):
    """Hold cache scan at final proof and force a distinct writer to commit."""
    service, baseline = None, None
    try:
        authority = Path(scratch) / "authority"
        cfg = settings_for(Path(scratch))
        cfg.rag.enable_hybrid_search = False
        cfg.rag.enable_reranking = False
        cfg.rag.experimental_exact_cache = True
        cfg.rag.experimental_cache_budget_mb = 8
        cfg.rag.experimental_cache_max_accounts = 2
        old_cfg = cfg.model_copy(deep=True)
        old_cfg.rag.experimental_exact_cache = False
        with (
            patch.dict(os.environ, {ENV_ROOT: str(authority)}),
            block_network(),
            patch.object(RAGService, "_get_model", lambda _self: StubEncoder()),
            acting_as(OWNER),
        ):
            reference = LegacyPostFilterReference if contract == "legacy_postfilter" else RAGService
            service = reference(settings=cfg)
            baseline = reference(settings=old_cfg)
            first = service._dense_search("probe-0", 5)[0]
            if f"managed-{OWNER}" not in first or service._experimental_cache_successes != 1:
                raise AssertionError("Warmup lacked managed source or cache")
            from core.rag_experimental_cache import AccountMatrix

            original_query = AccountMatrix.query
            checks = {}
            observed = []
            cancelled = False
            elapsed = []
            for phase in ("insert", "revoke", "delete"):
                signaled = [False]
                should_cancel = [False]

                def during_scan(
                    matrix,
                    value,
                    *,
                    signaled=signaled,
                    phase=phase,
                    should_cancel=should_cancel,
                    **kwargs,
                ):
                    if matrix.owner == OWNER and not signaled[0]:
                        signaled[0] = True

                        def before_delivery():
                            requests.put(phase)
                            actual_phase = replies.get(timeout=30)
                            if actual_phase != phase:
                                raise AssertionError("Wrong writer acknowledgement")
                            if phase == "delete":
                                should_cancel[0] = True

                        kwargs["before_return"] = before_delivery
                    return original_query(matrix, value, **kwargs)

                tick = time.perf_counter()
                with patch.object(AccountMatrix, "query", during_scan):
                    if phase == "delete":
                        with bind_control(lambda should_cancel=should_cancel: should_cancel[0]):
                            try:
                                service._dense_search("probe-0", 5)
                            except OperationCancelled:
                                cancelled = True
                    else:
                        result = service._dense_search("probe-0", 5)[0]
                elapsed.append((time.perf_counter() - tick) * 1000)
                if not signaled[0]:
                    raise AssertionError("Mutation not coordinated at cached boundary")
                if phase != "delete":
                    truth = baseline._dense_search("probe-0", 5)[0]
                    observed.append(result == truth)
                    checks[phase + "_ranking_equal"] = result == truth
                    checks[phase + "_foreign_ids_absent"] = all(
                        item == f"managed-{OWNER}"
                        or item == ADDED_ID
                        or item.startswith(f"raw-{OWNER}-")
                        for item in result
                    )
                    if phase == "revoke":
                        checks["revoked_source_never_delivered"] = f"managed-{OWNER}" not in result

            final_expected = baseline._dense_search("probe-0", 5)[0]
            final_cache = service._dense_search("probe-0", 5)[0]
            checks["after_delete_identical"] = final_expected == final_cache
            checks["after_delete_baseline_prefix"] = (
                final_cache[: len(final_expected)] == final_expected
            )
            checks["safe_backfill_only"] = final_cache == final_expected or (
                len(final_cache) <= 5
                and len(final_cache) > len(final_expected)
                and checks["after_delete_baseline_prefix"]
                and all(item.startswith(f"raw-{OWNER}-") for item in final_cache)
            )
            checks["deleted_vector_absent"] = ADDED_ID not in final_cache
            final_comparison = {
                "legacy_count": len(final_expected),
                "cached_count": len(final_cache),
                "same_order_shared_prefix": checks["after_delete_baseline_prefix"],
                "extra_cache_candidates": max(0, len(final_cache) - len(final_expected)),
            }
            checks["cancel_propagated_without_result"] = cancelled
            checks["managed_still_denied"] = f"managed-{OWNER}" not in final_cache
            checks["no_cross_owner"] = all(item.startswith(f"raw-{OWNER}-") for item in final_cache)
            checks["cache_rebuilt_or_fell_back"] = bool(
                service._experimental_cache_fallbacks
                or (service._experimental_cache and service._experimental_cache.builds > 1)
            )
            required = {
                key: value
                for key, value in checks.items()
                if key not in ("after_delete_identical", "after_delete_baseline_prefix")
            }
            output.put(
                (
                    "reader",
                    {
                        "status": "pass" if all(required.values()) else "failed",
                        "checks": checks,
                        "final_rank_comparison": final_comparison,
                        "critical_phase_ms": _p(elapsed),
                        "initial_vectors": raw_rows,
                        "cache_successes": service._experimental_cache_successes,
                        "cache_fallbacks": service._experimental_cache_fallbacks,
                    },
                )
            )
    except BaseException as exc:
        output.put(("reader", {"status": "failed", "error": type(exc).__name__}))
    finally:
        for obj in (service, baseline):
            if obj is not None:
                obj.close()


def run(
    scratch: Path,
    *,
    rows: int = 500,
    sample_seconds: float = 0.05,
    contract: str = "legacy_postfilter",
) -> dict:
    if contract not in {"legacy_postfilter", "authorized_top_k"}:
        raise ValueError("Unknown ranking contract")
    if not (33 <= rows <= 25000) or not (0.02 <= sample_seconds <= 0.5):
        raise ValueError("Synthetic rows or sample period outside bounded range")
    scratch = Path(scratch)
    data = scratch / "data"
    authority = scratch / "authority"
    authority.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(authority, data_dir=data)
    with block_network(), patch.dict(os.environ, {ENV_ROOT: str(authority)}):
        tenant_fixture(data, OWNER, dims=64, raw_count=rows - 1)

    context = mp.get_context("spawn")
    requests, replies, outputs = context.Queue(), context.Queue(), context.Queue()
    writer = context.Process(target=_writer, args=(str(scratch), requests, replies, outputs))
    reader = context.Process(
        target=_reader, args=(str(scratch), requests, replies, outputs, rows, contract)
    )
    processes = (writer, reader)
    reports = {}
    errors = []
    samples = 0
    peak_sum = None
    max_process = [0, 0]
    deadline = time.monotonic() + 95
    try:
        writer.start()
        reader.start()
        while len(reports) < 2 and time.monotonic() < deadline:
            active = [
                _child_rss(process.pid) if process.is_alive() else None for process in processes
            ]
            if all(v is not None for v in active):
                samples += 1
                peak_sum = max(peak_sum or 0, sum(active))
                for i, value in enumerate(active):
                    max_process[i] = max(max_process[i], value)
            try:
                who, record = outputs.get(timeout=sample_seconds)
                reports[who] = record
            except queue.Empty:
                if any(p.exitcode not in (None, 0) for p in processes):
                    errors.append("worker_exited_before_completion")
                    break
        if len(reports) < 2:
            errors.append("incomplete_or_timeout")
    finally:
        for process in processes:
            process.join(timeout=3)
            if process.is_alive():
                process.terminate()
                process.join(timeout=3)
        for item in (requests, replies, outputs):
            item.close()
            item.join_thread()

    readonly_preflight = preflight(data, authority)
    passed = (
        len(reports) == 2
        and not errors
        and all(reports[k]["status"] == "pass" for k in ("reader", "writer"))
        and all(p.exitcode == 0 for p in processes)
        and readonly_preflight["local_revocations_missing_external"] == 0
    )
    reader_report = reports.get("reader", {})
    parity_ok = reader_report.get("checks", {}).get("after_delete_identical", False)
    status = (
        "synthetic_same_account_failed"
        if not passed
        else ("synthetic_same_account_pass" if parity_ok else "synthetic_safety_pass_parity_gap")
    )
    return {
        "stage": "ML.3.23",
        "ranking_contract": contract,
        "status": status,
        "security_gates_pass": passed,
        "legacy_exact_top5_parity_gate_pass": bool(parity_ok and passed),
        "rows_original": rows,
        "writer_mutations": reports.get("writer", {}).get("mutations", 0),
        "reader_checks": reader_report.get("checks", {}),
        "final_rank_comparison": reader_report.get("final_rank_comparison"),
        "reader_critical_phase_latency_ms": reader_report.get("critical_phase_ms"),
        "cache_successes": reader_report.get("cache_successes"),
        "cache_fallbacks": reader_report.get("cache_fallbacks"),
        "worker_errors": errors
        + [
            record.get("error") or "gate_failed"
            for record in reports.values()
            if record["status"] != "pass"
        ],
        "worker_exit_codes": [p.exitcode for p in processes],
        "rss_samples_all_workers": samples,
        "rss_sample_period_s": sample_seconds,
        "rss_observed_max_sum_bytes": peak_sum,
        "rss_observed_max_individual_bytes": max_process,
        "missing_external_tombstones": readonly_preflight["local_revocations_missing_external"],
        "operator_backup_acl_approved": False,
        "production_approved": False,
        "real_models_used": False,
        "customer_data_used": False,
        "installed_cache_flag_changed": False,
        "limitations": "Two processes; deterministic mutation barriers; discrete RSS, synthetic vectors.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--rows", type=int, default=500)
    parser.add_argument("--output", default=".tmp/ml323/same-account.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    out_root = ROOT / ".tmp/ml323"
    out_root.mkdir(parents=True, exist_ok=True)
    path = validate_managed_path(ROOT / args.output, data_root=out_root)
    if path.exists() or path.suffix != ".json":
        parser.error("Only new JSON output inside .tmp/ml323 is permitted")
    with tempfile.TemporaryDirectory(prefix="same-account-", dir=out_root) as directory:
        result = run(Path(directory), rows=args.rows)
    atomic_write_json(path, result)
    print(
        json.dumps(
            {
                "status": result["status"],
                "checks": sum(result["reader_checks"].values()),
                "sample_count": result["rss_samples_all_workers"],
                "output": str(path.relative_to(ROOT)),
            }
        ),
        flush=True,
    )
    return 0 if result["security_gates_pass"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
