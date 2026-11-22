"""Opt-in cold metadata catalog benchmark with synthetic per-account vector rows."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import offline_controls


def run(lab: Path, count: int) -> int:
    import psutil

    from core.documents import DocumentLibraryService
    from core.rag_isolation import rag_db_path, trusted_chunk_metadata
    from core.resource_access import Principal, bind_principal
    from core.settings import Settings
    from core.vector_store import LocalVectorCollection

    report = {
        "synthetic_only": True,
        "documents_per_account": count,
        "scope": "direct library catalog; synthetic unverified text and toy vectors",
        "not_measured": ["managed PDF proof", "embedding throughput", "HTTP", "LLM", "GPU"],
        "checks": {},
    }
    offline_controls(report)
    cfg = Settings(
        _env_file=None,
        base_dir=lab / "instance",
        data_dir=lab / "instance/data",
        resources_dir=lab / "models",
        logs_dir=lab / "logs",
    )
    cfg.agent.explicit_module_access = False
    cfg.decision.enabled = False
    cfg.rag.experimental_exact_cache = False
    library = DocumentLibraryService(settings=cfg)
    try:
        for owner in ("A", "B"):
            collection = LocalVectorCollection(rag_db_path(cfg.data_dir, owner))
            texts = [f"FATO_FICTICIO_EXCLUSIVO_{owner}_{index}" for index in range(count)]
            collection.add(
                ids=[f"chunk-{index}" for index in range(count)],
                documents=texts,
                embeddings=[[1.0, 0.0] for _ in texts],
                metadatas=[
                    trusted_chunk_metadata(
                        owner=owner,
                        doc_name=f"{owner}_document_{index:04d}.txt",
                        text=text,
                        chunk=text,
                        chunk_index=0,
                        untrusted_metadata=None,
                    )
                    for index, text in enumerate(texts)
                ],
            )
        process = psutil.Process()
        report["rss_before_catalog_bytes"] = process.memory_info().rss
        modules_before = set(sys.modules)
        report["calls"] = []
        for owner in ("A", "B", "A"):
            with bind_principal(Principal(owner, "user", (("knowledge", ("read",)),))):
                start = time.perf_counter()
                rows = library.list_documents()
                report["calls"].append(
                    {"owner": owner, "elapsed_ms": round((time.perf_counter() - start) * 1000, 3)}
                )
                report["checks"][f"account_{owner}_exact_count"] = len(rows) == count
                report["checks"][f"account_{owner}_private_names"] = all(
                    row["filename"].startswith(owner + "_document_") for row in rows
                )
        report["rss_after_catalog_bytes"] = process.memory_info().rss
        report["ml_modules_imported_by_catalog"] = [
            name
            for name in ("torch", "sentence_transformers", "transformers", "ai.rag")
            if name not in modules_before and name in sys.modules
        ]
        report["checks"]["model_stack_not_imported"] = not report["ml_modules_imported_by_catalog"]
        report["checks"]["rag_service_not_instantiated"] = library._rag_service is None
        report["checks"]["experimental_cache_off"] = not cfg.rag.experimental_exact_cache
    finally:
        library.shutdown()
        if library._rag_service is not None:
            library._rag_service.close()
    report["passed"] = bool(report["checks"]) and all(report["checks"].values())
    atomic_write_json(validate_managed_path(lab / "catalog.json", data_root=lab), report)
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--documents", type=int, default=100)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    if not args.run or not 1 <= args.documents <= 1000:
        parser.error("Use --run and a bounded count of 1..1000 documents per account")
    lab = (ROOT / args.output_dir).resolve()
    if not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab, args.documents)


if __name__ == "__main__":
    raise SystemExit(main())
