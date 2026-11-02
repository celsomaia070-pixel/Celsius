"""ML.3.12 offline stress experiment: concurrent source ledger, crash recovery, RAG scale.

--run only; all generated sources are fictional in .tmp/ml312.
Measurements are empirical on one local PC, not production SLOs.
"""

from __future__ import annotations

import argparse
import os
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import block_network, sample_memory  # noqa: E402
from scripts.benchmark_ml311_provenance import StubEncoder, acting_as  # noqa: E402

VOLUMES = (100, 1000, 5000)
CRASH_CODES = {"vector_without_ledger": 76, "tombstone_before_vector_delete": 77}
FIXTURE_TEXT = "INVENTED_ONLY_SYNTHETIC_CONCURRENCY_CONTENT"


def settings_for(scratch: Path):
    from core.settings import Settings

    config = Settings(
        _env_file=None,
        base_dir=scratch,
        data_dir=scratch / "data",
        resources_dir=scratch / "models",
        logs_dir=scratch / "logs",
    )
    config.agent.explicit_module_access = True
    config.rag.enable_reranking = False
    config.decision.enabled = False
    return config


def managed_source(config, owner: str, record_id: str, *, document_name: str | None = None):
    from core.rag_source_provenance import SourceLedger

    with acting_as(owner):
        ledger = SourceLedger(config.data_dir)
        ledger.root.mkdir(parents=True, exist_ok=True)
        filename = f"invented-{record_id}.txt"
        (ledger.root / filename).write_text(
            f"{FIXTURE_TEXT} owner_token_{owner} {record_id}", encoding="utf-8"
        )
        receipt = ledger.enroll(record_id, document_name or filename, filename)
        return ledger, receipt


def child_crash(scratch: Path, mode: str) -> None:
    """Hard process exit at a *specific* durability boundary; never uses real DB."""
    from ai.rag import RAGService

    if mode not in CRASH_CODES:
        raise ValueError("Unapproved crash mode")
    config = settings_for(scratch)
    with (
        block_network(),
        acting_as("crash_account"),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as decision,
    ):
        decision.return_value.enabled = False
        ledger, receipt = managed_source(
            config, "crash_account", "crash-1", document_name="crash-file"
        )
        service = RAGService(settings=config)
        text = f"{FIXTURE_TEXT} for interrupted transaction"
        if mode == "vector_without_ledger":
            # Real index_document persists vector, then invokes the ledger.
            # Simulate an abrupt shutdown at the ledger boundary.
            ledger_type = type(ledger)
            with patch.object(
                ledger_type, "register_passages", side_effect=lambda *_a, **_k: os._exit(76)
            ):
                service.index_document(text, "crash-file", _source_receipt=receipt)
            os._exit(90)  # pragma: no cover - must not return normally
        else:
            service.index_document(text, "crash-file", _source_receipt=receipt)
            ledger.revoke("crash-1")
            os._exit(77)  # before removing any old vector rows


def crash_probe(scratch: Path, mode: str) -> dict:
    from ai.rag import RAGService
    from core.rag_source_provenance import SourceLedger

    scratch.mkdir(parents=True, exist_ok=True)
    args = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        mode,
        "--scratch",
        str(scratch),
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            args,
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=45,
            check=False,
            env={**os.environ, "HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"},
        )
        code = completed.returncode
    except subprocess.TimeoutExpired:
        return {"mode": mode, "child_timed_out": True, "pass": False}
    config = settings_for(scratch)
    with (
        acting_as("crash_account"),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as decision,
    ):
        decision.return_value.enabled = False
        service = RAGService(settings=config)
        try:
            lingering_rows = service.collection.count()
            returned = service.search_context(FIXTURE_TEXT)
            revoked = SourceLedger(config.data_dir).source_is_revoked("crash-1")
        finally:
            service.close()
    expected_revoked = mode == "tombstone_before_vector_delete"
    return {
        "mode": mode,
        "child_exit": code,
        "expected_child_exit": CRASH_CODES[mode],
        "vector_rows_left_after_crash": lingering_rows,
        "revoked": revoked,
        "stale_source_exposed": any("interrupted transaction" in x for x in returned),
        "pass": (
            code == CRASH_CODES[mode]
            and lingering_rows > 0
            and revoked == expected_revoked
            and not any("interrupted transaction" in x for x in returned)
        ),
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
    }


def thread_probe(scratch: Path, *, workers: int = 6, docs_each: int = 3) -> dict:
    """Real independent SourceLedger and RAGService instances in each thread."""
    from ai.rag import RAGService

    config = settings_for(scratch)
    from core.circuit_breaker import get_circuit_breaker

    get_circuit_breaker("rag:index").reset()
    get_circuit_breaker("rag:search").reset()
    started = time.perf_counter()
    results = []

    def one(task: int):
        # Alternate owners to exercise shared ledger and same-owner writes.
        owner = f"acc_{task % 3}"
        with acting_as(owner):
            service = RAGService(settings=config)
            checks = []
            try:
                for idx in range(docs_each):
                    rec_id = f"task{task}-doc{idx}"
                    ledger, receipt = managed_source(
                        config, owner, rec_id, document_name=f"source_{rec_id}"
                    )
                    content = f"{FIXTURE_TEXT} owner_token_{owner} {rec_id}"
                    created = service.index_document(
                        content, f"source_{rec_id}", _source_receipt=receipt
                    )
                    passage = service.collection.get(where={"nome_doc": f"source_{rec_id}"})
                    valid = bool(
                        created
                        and passage["ids"]
                        and ledger.valid_passage(
                            passage["ids"][0], passage["documents"][0], passage["metadatas"][0]
                        )
                    )
                    checks.append(valid)
                # Ensure foreign-owner labels never appear in context.
                output = service.search_context(f"owner_token_{owner}")
                no_foreign = not any(
                    f"owner_token_acc_{i}" in str(output) for i in range(3) if f"acc_{i}" != owner
                )
                return {
                    "task": task,
                    "owner": owner,
                    "indexed": sum(checks),
                    "expected": docs_each,
                    "no_foreign_content": no_foreign,
                }
            finally:
                service.close()

    with (
        block_network(),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as decision,
    ):
        decision.return_value.enabled = False
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = [executor.submit(one, i) for i in range(workers)]
            errors = []
            for future in as_completed(futures):
                try:
                    results.append(future.result())
                except Exception as exc:
                    errors.append(type(exc).__name__)
    finished = time.perf_counter()
    return {
        "workers": workers,
        "docs_each": docs_each,
        "attempted_documents": workers * docs_each,
        "valid_documents": sum(item["indexed"] for item in results),
        "no_cross_owner_contents": all(item["no_foreign_content"] for item in results),
        "error_types": errors,
        "pass": (
            not errors
            and len(results) == workers
            and sum(item["indexed"] for item in results) == workers * docs_each
            and all(item["no_foreign_content"] for item in results)
        ),
        "elapsed_ms": round((finished - started) * 1000, 2),
    }


def process_writer(scratch: Path, slot: int) -> int:
    """Independent Python interpreter, gated to start both SQLite writers together."""
    import json

    from ai.rag import RAGService

    config = settings_for(scratch)
    scratch.mkdir(parents=True, exist_ok=True)
    (scratch / f"writer-ready-{slot}").write_text("1", encoding="ascii")
    deadline = time.monotonic() + 35
    while not (scratch / "writer-release").is_file():
        if time.monotonic() >= deadline:
            return 92
        time.sleep(0.03)
    try:
        with (
            block_network(),
            acting_as("parallel_account"),
            patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
            patch("ai.rag.get_decision_client") as decision,
        ):
            decision.return_value.enabled = False
            service = RAGService(settings=config)
            try:
                for idx in range(5):
                    rec = f"parallel-{slot}-{idx}"
                    _ledger, receipt = managed_source(
                        config, "parallel_account", rec, document_name=f"parallel-source-{rec}"
                    )
                    document = f"{FIXTURE_TEXT} multiprocessing-worker={slot} record={rec}"
                    if (
                        service.index_document(
                            document, f"parallel-source-{rec}", _source_receipt=receipt
                        )
                        <= 0
                    ):
                        raise RuntimeError("Indexing failed inside parallel writer")
            finally:
                service.close()
    except Exception as exc:
        (scratch / f"writer-result-{slot}.json").write_text(
            json.dumps({"ok": False, "error_type": type(exc).__name__}),
            encoding="utf-8",
        )
        return 91
    (scratch / f"writer-result-{slot}.json").write_text(json.dumps({"ok": True}), encoding="utf-8")
    return 0


def process_parallel_probe(scratch: Path) -> dict:
    """Two *separate* interpreters write to the same owner's DB simultaneously."""
    import json

    from ai.rag import RAGService
    from core.rag_source_provenance import SourceLedger

    scratch.mkdir(parents=True, exist_ok=True)
    processes = []
    started = time.perf_counter()
    try:
        for slot in range(2):
            args = [
                sys.executable,
                str(Path(__file__).resolve()),
                "--parallel-writer",
                str(slot),
                "--scratch",
                str(scratch),
            ]
            processes.append(
                subprocess.Popen(
                    args,
                    cwd=ROOT,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env={
                        **os.environ,
                        "HF_HUB_OFFLINE": "1",
                        "TRANSFORMERS_OFFLINE": "1",
                    },
                )
            )
        deadline = time.monotonic() + 45
        while not all((scratch / f"writer-ready-{n}").exists() for n in range(2)):
            if any(proc.poll() is not None for proc in processes) or time.monotonic() > deadline:
                return {"pass": False, "error": "worker_not_ready"}
            time.sleep(0.05)
        (scratch / "writer-release").write_text("go", encoding="ascii")
        try:
            codes = [proc.wait(timeout=45) for proc in processes]
        except subprocess.TimeoutExpired:
            return {"pass": False, "error": "worker_timeout"}
        results = [
            json.loads((scratch / f"writer-result-{slot}.json").read_text("utf-8"))
            if (scratch / f"writer-result-{slot}.json").is_file()
            else {"ok": False, "error_type": "MissingResult"}
            for slot in range(2)
        ]
        with (
            acting_as("parallel_account"),
            patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
            patch("ai.rag.get_decision_client") as decision,
        ):
            decision.return_value.enabled = False
            service = RAGService(settings=settings_for(scratch))
            try:
                rows = service.collection.get()
                count = len(rows["ids"])
                ledger = SourceLedger(service.settings.data_dir)
                verified = sum(
                    ledger.valid_passage(item_id, text, metadata)
                    for item_id, text, metadata in zip(
                        rows["ids"], rows["documents"], rows["metadatas"], strict=True
                    )
                )
            finally:
                service.close()
        return {
            "pass": codes == [0, 0]
            and all(r["ok"] for r in results)
            and count == 10
            and verified == 10,
            "process_count": 2,
            "expected_chunks": 10,
            "persisted_chunks": count,
            "verified_chunks": verified,
            "exit_codes": codes,
            "error_types": [r.get("error_type") for r in results if not r["ok"]],
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
        }
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=10)


def scale_probe(scratch: Path, volumes: tuple[int, ...] = VOLUMES) -> list[dict]:
    """Bulk-load synthetic chunks; measure real SQLite cosine and RAG hybrid.

    This does not measure PDF extraction, model embedding, or NLI inference.
    """
    from ai.rag import RAGService
    from core.rag_isolation import trusted_chunk_metadata
    from core.vector_store import LocalVectorCollection

    scratch.mkdir(parents=True, exist_ok=True)
    config = settings_for(scratch)
    rows = []
    with (
        acting_as("scale_audit"),
        block_network(),
        patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
        patch("ai.rag.get_decision_client") as decision,
    ):
        decision.return_value.enabled = False
        service = RAGService(settings=config)
        try:
            for n in volumes:
                with tempfile.TemporaryDirectory(prefix="scale-", dir=scratch) as d:
                    store = LocalVectorCollection(Path(d) / "vectors.sqlite3")
                    entries = [
                        (f"item_{i}", f"FICTIONAL_PERFORMANCE_NOTE_{i} never real data")
                        for i in range(n)
                    ]
                    started = time.perf_counter()
                    store.add(
                        ids=[x[0] for x in entries],
                        embeddings=[[1.0, 0.0, 0.0, 0.0] for _ in entries],
                        documents=[x[1] for x in entries],
                        metadatas=[
                            trusted_chunk_metadata(
                                owner="scale_audit",
                                doc_name=f"doc_{i}",
                                text=x[1],
                                chunk=x[1],
                                chunk_index=0,
                                untrusted_metadata=None,
                            )
                            for i, x in enumerate(entries)
                        ],
                    )
                    insert_ms = (time.perf_counter() - started) * 1000
                    query_samples = []
                    verify_samples = []
                    for _ in range(3):
                        t0 = time.perf_counter()
                        found = store.query(query_embeddings=[[1.0, 0.0, 0.0, 0.0]], n_results=6)
                        query_samples.append((time.perf_counter() - t0) * 1000)
                        t1 = time.perf_counter()
                        checked = store.get_by_ids(found["ids"][0])
                        verify_samples.append((time.perf_counter() - t1) * 1000)
                        if len(checked) != 6:
                            raise ValueError("Synthetic 6-candidate query lost rows")
                    # Use an independent RAGService pointed at this temporary DB
                    # for full hybrid latency, but never touch the real project DB.
                    original = service._client
                    original_collection = service._collection
                    original_scope = service._active_rag_owner
                    service._client = store
                    service._collection = store
                    service._active_rag_owner = "scale_audit"
                    service._bm25_dirty = True
                    # _init_collection only swaps when principal changes, preserving
                    # the explicitly injected synthetic store.
                    t2 = time.perf_counter()
                    actual = service.search_context("FICTIONAL_PERFORMANCE_NOTE", top_k=3)
                    hybrid_ms = (time.perf_counter() - t2) * 1000
                    service._client = original
                    service._collection = original_collection
                    service._active_rag_owner = original_scope
                    service._bm25_dirty = True
                    rows.append(
                        {
                            "chunks": n,
                            "bulk_insert_ms": round(insert_ms, 2),
                            "cosine_query_3runs_ms": [round(v, 2) for v in query_samples],
                            "cosine_query_median_ms": round(statistics.median(query_samples), 2),
                            "candidate_validation_median_ms": round(
                                statistics.median(verify_samples), 2
                            ),
                            "rag_hybrid_first_query_ms": round(hybrid_ms, 2),
                            "rag_results": len(actual),
                            "sqlite_file_bytes": store.path.stat().st_size,
                            "vector_embedding_computation_included": False,
                            "production_document_pipeline_included": False,
                        }
                    )
        finally:
            service.close()
    return rows


def run(scratch: Path, *, volumes: tuple[int, ...] = VOLUMES) -> dict:
    scratch.mkdir(parents=True, exist_ok=True)
    with sample_memory() as memory:
        started = time.perf_counter()
        threaded = thread_probe(scratch / "threads")
        parallel = process_parallel_probe(scratch / "parallel")
        crashes = [crash_probe(scratch / mode, mode) for mode in CRASH_CODES]
        scale = scale_probe(scratch / "scale", volumes=volumes)
        return {
            "schema_version": 1,
            "stage": "ML.3.12",
            "status": "synthetic_concurrency_crash_recovery_pass"
            if threaded["pass"] and parallel["pass"] and all(r["pass"] for r in crashes)
            else "synthetic_concurrency_crash_recovery_fail",
            "threaded": threaded,
            "parallel_processes": parallel,
            "crash_recovery": crashes,
            "scale": scale,
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
            "memory": memory,
            "scope": "isolated_temporary_SQLite_real_RAG_toy_vectors",
            "synthetic_data_only": True,
            "network_accessed": False,
            "real_models_loaded": False,
            "production_modified": False,
            "end_to_end_latency_measured": False,
            "multi_process_crash_injection": True,
            "production_homologated": False,
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml312/concurrency-audit.json")
    parser.add_argument("--worker", choices=tuple(CRASH_CODES))
    parser.add_argument("--parallel-writer", choices=("0", "1"))
    parser.add_argument("--scratch")
    parser.add_argument("--small", action="store_true", help="100 and 1000 chunks only")
    args = parser.parse_args(argv)
    if args.worker or args.parallel_writer is not None:
        if not args.scratch:
            parser.error("Worker requires scratch")
        from core.file_security import validate_managed_path

        # Crash injection must never be allowed on a path outside ignored
        # research fixtures, even when manually called via --worker.
        scratch = validate_managed_path(Path(args.scratch), data_root=ROOT / ".tmp/ml312")
        if args.parallel_writer is not None:
            return process_writer(scratch, int(args.parallel_writer))
        child_crash(scratch, args.worker)
        return 90
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml312", data_root=ROOT / ".tmp")
    target = validate_managed_path(ROOT / args.output, data_root=area)
    if target.suffix != ".json" or target.exists():
        parser.error("New JSON under .tmp/ml312 required")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="synthetic-", dir=area, ignore_cleanup_errors=True
    ) as d:
        report = run(Path(d), volumes=(100, 1000) if args.small else VOLUMES)
        atomic_write_json(target, report)
    print(
        {
            "status": report["status"],
            "threads_pass": report["threaded"]["pass"],
            "parallel_processes_pass": report["parallel_processes"]["pass"],
            "crash_gates_pass": sum(r["pass"] for r in report["crash_recovery"]),
            "measurements": len(report["scale"]),
            "report": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] == "synthetic_concurrency_crash_recovery_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
