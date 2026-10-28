"""Offline V1/V2 draft: real RAG retrieval and a conservative abstention baseline."""

from __future__ import annotations

import argparse
import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np


def summarize_splits(results):
    summary = {}
    for split in ("calibration", "test"):
        rows = [item for item in results if item["split"] == split and item["answerable"]]
        summary[split] = {
            "answerable_cases": len(rows),
            "recall_at_3_macro": float(np.mean([x["source_coverage"] for x in rows]))
            if rows
            else None,
        }
    return summary


def run(scratch: Path, *, encoder_factory=None, available_ram=None):
    from core.json_persistence import read_json
    from evals.rag_corpus import validate_corpus
    from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available
    from scripts.benchmark_ml322_real_encoder import MIN_AVAILABLE_BYTES, _free_memory_bytes

    root = Path(__file__).resolve().parents[1]
    corpus = read_json(root / "evals/corpora/reembolso_draft_v1.json", {})
    validated = validate_corpus(corpus)
    report = {
        "stage": "V1-V2-draft",
        "corpus_sha256": validated["sha256"],
        "corpus_reviewed_independently": False,
        "quality_gate_approved": False,
        "customer_data_used": False,
        "production_config_modified": False,
        "real_encoder": encoder_factory is None,
        "model": MODEL_ALIAS,
        "answer_generation_used": False,
        "baseline": "abstain_without_verified_support",
    }
    memory = _free_memory_bytes() if available_ram is None else available_ram
    if memory is None or memory < MIN_AVAILABLE_BYTES:
        return report | {"status": "skipped_low_or_unknown_free_ram"}
    if encoder_factory is None and not model_cache_config_available():
        return report | {"status": "skipped_encoder_not_cached"}
    with patch.dict(
        os.environ,
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_DATASETS_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
        },
    ):
        if encoder_factory is None:
            import torch
            from sentence_transformers import SentenceTransformer

            from core.embeddings import resolve_embedding_model_name

            torch.set_num_threads(2)

            def encoder_factory():
                return SentenceTransformer(
                    resolve_embedding_model_name(MODEL_ALIAS),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                )

        start = time.perf_counter()
        encoder = encoder_factory()
        report["encoder_load_ms"] = round((time.perf_counter() - start) * 1000, 2)
        from scripts.benchmark_ml0_decision import block_network

        with block_network():
            return report | _measure(Path(scratch), corpus, encoder)


def _measure(scratch, corpus, encoder):
    from ai.rag import RAGService
    from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority
    from core.rag_source_provenance import SourceLedger
    from scripts.benchmark_ml311_provenance import acting_as
    from scripts.benchmark_ml312_concurrency import settings_for

    config = settings_for(scratch)
    config.rag.enable_hybrid_search = False
    config.rag.enable_reranking = False
    config.rag.experimental_exact_cache = False
    authority = scratch / "authority"
    authority.mkdir(parents=True, exist_ok=True)
    RevocationAuthority.provision(authority, data_dir=config.data_dir)
    indexed, results, foreign = 0, [], 0
    with (
        patch.dict(os.environ, {ENV_ROOT: str(authority)}),
        patch.object(RAGService, "_get_model", lambda _: encoder),
    ):
        for owner in ("synthetic-other", "synthetic-owner"):
            with acting_as(owner):
                service = RAGService(settings=config)
                try:
                    ledger = SourceLedger(config.data_dir)
                    ledger.root.mkdir(parents=True, exist_ok=True)
                    for doc in (d for d in corpus["documents"] if d["owner_id"] == owner):
                        filename = f"{owner}-{doc['id']}.txt"
                        (ledger.root / filename).write_text(doc["text"], encoding="utf-8")
                        receipt = ledger.enroll(doc["id"], doc["id"], filename)
                        service.index_document(doc["text"], doc["id"], _source_receipt=receipt)
                        indexed += 1
                    if owner == "synthetic-owner":
                        for case in corpus["cases"]:
                            start = time.perf_counter()
                            ids, _, _, metadata = service._dense_search(case["question"], 3)
                            found = [m.get("nome_doc") for m in metadata]
                            foreign += sum(m.get("owner_id") != owner for m in metadata)
                            results.append(
                                {
                                    "id": case["id"],
                                    "split": case["split"],
                                    "expected_sources": case["expected_document_ids"],
                                    "retrieved_sources": found,
                                    "source_coverage": (
                                        len(set(found) & set(case["expected_document_ids"]))
                                        / len(case["expected_document_ids"])
                                        if case["answerable"]
                                        else None
                                    ),
                                    "decision": "abstain",
                                    "answerable": case["answerable"],
                                    "search_ms": round((time.perf_counter() - start) * 1000, 2),
                                    "retrieved_chunks": len(ids),
                                }
                            )
                finally:
                    service.close()
    positives = [x for x in results if x["answerable"]]
    return {
        "status": "draft_measured",
        "indexed_documents": indexed,
        "foreign_sources_delivered": foreign,
        "cases": results,
        "recall_at_3_macro": float(np.mean([x["source_coverage"] for x in positives])),
        "splits": summarize_splits(results),
        "false_abstentions": len(positives),
        "false_answers": 0,
        "all_abstain_is_accepted": False,
        "independent_holdout_required": True,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(".tmp/ml-v1/flow-draft.json"))
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    root = Path(__file__).resolve().parents[1]
    output = validate_managed_path(root / args.output, data_root=root / ".tmp/ml-v1")
    with tempfile.TemporaryDirectory(prefix="celsius-flow-v1-") as folder:
        report = run(Path(folder))
    atomic_write_json(output, report)
    print({key: report[key] for key in ("stage", "status", "quality_gate_approved")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
