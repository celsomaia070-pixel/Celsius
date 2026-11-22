"""ML.3.22 optional REAL local encoder parity probe; network never used.

Only --run loads a locally cached CPU encoder. Synthetic isolated accounts
and temporary SQLite only. No model training, weights or installation flags.
"""

from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ai.rag import RAGService  # noqa: E402
from core.rag_revocation_authority import ENV_ROOT, RevocationAuthority  # noqa: E402
from scripts.benchmark_ml0_decision import block_network  # noqa: E402
from scripts.benchmark_ml23_encoder import MODEL_ALIAS, model_cache_config_available  # noqa: E402
from scripts.benchmark_ml311_provenance import acting_as  # noqa: E402
from scripts.benchmark_ml312_concurrency import settings_for  # noqa: E402
from scripts.benchmark_ml316_lab import tenant_fixture  # noqa: E402
from scripts.benchmark_ml321_integration_load import _p, _rss_bytes  # noqa: E402

MIN_AVAILABLE_BYTES = 6 * 1024**3
SENTENCES = ("Consulta sintética sobre documentos.", "Qual é a informação fictícia?")


def _free_memory_bytes():
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [
                ("length", wintypes.DWORD),
                ("memory_load", wintypes.DWORD),
                ("total_phys", ctypes.c_ulonglong),
                ("avail_phys", ctypes.c_ulonglong),
                ("total_pagefile", ctypes.c_ulonglong),
                ("avail_pagefile", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("avail_virtual", ctypes.c_ulonglong),
                ("avail_extended", ctypes.c_ulonglong),
            ]

        obj = MemoryStatus()
        obj.length = ctypes.sizeof(obj)
        if ctypes.WinDLL("kernel32").GlobalMemoryStatusEx(ctypes.byref(obj)):
            return int(obj.avail_phys)
        return None
    try:
        import psutil

        return int(psutil.virtual_memory().available)
    except ImportError:
        return None


def run(scratch: Path, *, encoder_factory=None, available_ram=None) -> dict:
    scratch = Path(scratch)
    report = {
        "stage": "ML.3.22-real-encoder",
        "status": "not_started",
        "encoder": MODEL_ALIAS,
        "backend": "cpu",
        "offline_local_only": True,
        "synthetic_accounts": 2,
        "top5_pairs": 0,
        "matching_top5_pairs": 0,
        "model_weights_downloaded": False,
        "saved_model_weights": False,
        "production_approved": False,
        "normal_cache_flag_modified": False,
        "test_data": "fictional_only",
    }
    memory = _free_memory_bytes() if available_ram is None else available_ram
    report["available_ram_bytes"] = memory
    if memory is None or memory < MIN_AVAILABLE_BYTES:
        report["status"] = "skipped_low_or_unknown_free_ram"
        return report
    if encoder_factory is None and not model_cache_config_available():
        report["status"] = "skipped_encoder_not_cached"
        return report

    # Offline env is scoped to this process and restored afterwards.
    with patch.dict(
        os.environ,
        {
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "HF_DATASETS_OFFLINE": "1",
            "TOKENIZERS_PARALLELISM": "false",
        },
    ):
        # The Python socket monkeypatch in block_network interferes with
        # PyTorch model initialization on Windows. Local-only flags plus
        # SentenceTransformer(local_files_only=True) prevent downloads;
        # block_network is applied later to the actual RAG queries.
        if encoder_factory is None:
            import torch
            from sentence_transformers import SentenceTransformer

            from core.embeddings import resolve_embedding_model_name

            torch.set_num_threads(min(4, max(1, os.cpu_count() or 1)))

            def encoder_factory():
                return SentenceTransformer(
                    resolve_embedding_model_name(MODEL_ALIAS),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                )

        before_load_rss = _rss_bytes()
        t0 = time.perf_counter()
        try:
            encoder = encoder_factory()
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            report.update(
                status="skipped_encoder_load_failed",
                load_error_type=type(exc).__name__,
            )
            return report
        report["encoder_init_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if hasattr(encoder, "max_seq_length"):
            encoder.max_seq_length = min(int(encoder.max_seq_length or 128), 128)
        t0 = time.perf_counter()
        embeddings = np.asarray(
            encoder.encode(list(SENTENCES), show_progress_bar=False),
            dtype=np.float32,
        )
        report["encoder_two_queries_ms"] = round((time.perf_counter() - t0) * 1000, 2)
        if embeddings.shape != (2, 1024) or not np.isfinite(embeddings).all():
            report.update(status="invalid_encoder_output", embedding_shape=list(embeddings.shape))
            return report
        report["embedding_dimensions"] = int(embeddings.shape[1])
        report["rss_before_encoder_load_bytes"] = before_load_rss
        report["rss_after_encoder_encode_bytes"] = _rss_bytes()

        class LocalEncoder:
            def encode(self, lines, **_kwargs):
                # All queries are already encoded by the actual local model.
                # Used only to avoid repeated slow inference in parity loop.
                index = {label: i for i, label in enumerate(SENTENCES)}
                return embeddings[[index[label] for label in lines]]

        data = scratch / "data"
        root = scratch / "authority"
        root.mkdir(parents=True, exist_ok=True)
        RevocationAuthority.provision(root, data_dir=data)
        cfg = settings_for(scratch)
        cfg.rag.enable_hybrid_search = False
        cfg.rag.enable_reranking = False
        cfg.rag.experimental_cache_budget_mb = 8
        original = cfg.model_copy(deep=True)
        original.rag.experimental_exact_cache = False
        cfg.rag.experimental_exact_cache = True
        original_times, cached_times = [], []
        with patch.dict(os.environ, {ENV_ROOT: str(root)}), block_network():
            for owner in ("real_stub_a", "real_stub_b"):
                tenant_fixture(data, owner, dims=1024, raw_count=32)
                with (
                    acting_as(owner),
                    patch.object(RAGService, "_get_model", lambda _self: LocalEncoder()),
                ):
                    legacy = RAGService(settings=original)
                    service = RAGService(settings=cfg)
                    try:
                        for prompt in SENTENCES:
                            start = time.perf_counter()
                            expected = legacy._dense_search(prompt, 5)[0]
                            original_times.append((time.perf_counter() - start) * 1000)
                            start = time.perf_counter()
                            received = service._dense_search(prompt, 5)[0]
                            cached_times.append((time.perf_counter() - start) * 1000)
                            report["top5_pairs"] += 1
                            report["matching_top5_pairs"] += int(expected == received)
                            if not all(
                                x.startswith(f"raw-{owner}-") or x == f"managed-{owner}"
                                for x in received
                            ):
                                report["status"] = "cross_tenant_result"
                    finally:
                        legacy.close()
                        service.close()
        report["legacy_ms"] = _p(original_times)
        report["cache_ms"] = _p(cached_times)
        if report["status"] != "cross_tenant_result":
            report["status"] = (
                "real_encoder_parity_pass"
                if report["matching_top5_pairs"] == report["top5_pairs"] == 4
                else "real_encoder_parity_failed"
            )
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml322/real-encoder.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    folder = ROOT / ".tmp/ml322"
    folder.mkdir(parents=True, exist_ok=True)
    target = validate_managed_path(ROOT / args.output, data_root=folder)
    if target.exists() or target.suffix != ".json":
        parser.error("Require new JSON file in .tmp/ml322")
    with tempfile.TemporaryDirectory(dir=folder, prefix="real-offline-") as scratch:
        report = run(Path(scratch))
    atomic_write_json(target, report)
    print(
        {
            "status": report["status"],
            "rank_pairs": report["matching_top5_pairs"],
            "pairs": report["top5_pairs"],
            "output": str(target.relative_to(ROOT)),
        },
        flush=True,
    )
    return (
        0
        if report["status"] == "real_encoder_parity_pass"
        else (3 if report["status"].startswith("skipped") else 2)
    )


if __name__ == "__main__":
    raise SystemExit(main())
