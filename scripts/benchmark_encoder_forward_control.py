"""Opt-in local encoder equivalence and hook cleanup check, without GGUF inference."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from scripts.benchmark_enterprise_firetest import config, offline_controls


def run(lab: Path) -> int:
    report = {"synthetic_only": True, "real_encoder": True, "gguf_inference": False, "checks": {}}
    offline_controls(report)
    import numpy as np
    import torch

    from core.embeddings import (
        create_sentence_transformer,
        encode_retrieval_query,
        encode_static_descriptions,
    )
    from core.operation_control import bind_control

    torch.set_num_threads(4)
    cfg = config(lab / "instance")
    model = create_sentence_transformer(cfg.embedding_model)
    report["model"] = cfg.embedding_model
    report["device"] = str(model.device)
    report["torch_threads"] = torch.get_num_threads()
    texts = [
        "EMPRESA FICTICIA AZUL: entrega em sete dias uteis.",
        "EMPRESA FICTICIA VERDE: saldo inicial de cento e vinte pecas.",
        "CONTRATO FICTICIO: revisar pedido e comprovante.",
        "RELATORIO FICTICIO: recebimentos e auditoria de documentos.",
    ]
    query = "Qual o prazo de entrega da empresa ficticia Azul?"
    report["fixture_sha256"] = hashlib.sha256(json.dumps([texts, query]).encode()).hexdigest()
    counts = []
    original = model.encode

    def observed(*args, **kwargs):
        counts.append(sum(len(module._forward_pre_hooks) for module in model.modules()))
        return original(*args, **kwargs)

    model.encode = observed
    try:
        started = time.perf_counter()
        baseline = np.asarray(encode_static_descriptions(model, texts))
        baseline_query = np.asarray(encode_retrieval_query(model, query))
        report["baseline_ms"] = round((time.perf_counter() - started) * 1000, 3)
        baseline_counts = list(counts)
        counts.clear()
        started = time.perf_counter()
        with bind_control(lambda: False):
            controlled = np.asarray(encode_static_descriptions(model, texts))
            controlled_query = np.asarray(encode_retrieval_query(model, query))
        report["controlled_ms"] = round((time.perf_counter() - started) * 1000, 3)
        report["hook_counts_baseline"] = baseline_counts
        report["hook_counts_controlled"] = list(counts)
        report["maximum_vector_abs_difference"] = float(np.max(np.abs(baseline - controlled)))
        report["maximum_query_abs_difference"] = float(
            np.max(np.abs(baseline_query - controlled_query))
        )
        report["checks"]["vector_shape_preserved"] = baseline.shape == controlled.shape
        report["checks"]["index_vectors_unchanged"] = bool(
            np.allclose(baseline, controlled, rtol=1e-6, atol=1e-7)
        )
        report["checks"]["query_vector_unchanged"] = bool(
            np.allclose(baseline_query, controlled_query, rtol=1e-6, atol=1e-7)
        )
        before_scores = baseline @ baseline_query
        after_scores = controlled @ controlled_query
        report["checks"]["ranking_preserved"] = bool(
            np.array_equal(np.argsort(-before_scores), np.argsort(-after_scores))
        )
        report["checks"]["checkpoints_active_for_controlled_calls"] = bool(counts) and all(
            count > 0 for count in counts
        )
        report["checks"]["no_hooks_left_after_encoding"] = all(
            not module._forward_pre_hooks for module in model.modules()
        )
    finally:
        model.encode = original
    report["passed"] = bool(report["checks"]) and all(report["checks"].values())
    atomic_write_json(
        validate_managed_path(lab / "encoder_equivalence.json", data_root=lab), report
    )
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["passed"] else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    lab = (ROOT / args.output_dir).resolve()
    if not args.run or not any(
        lab.is_relative_to(ROOT / name) and lab != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use --run and a new folder beneath output/ or .tmp/")
    lab.mkdir(parents=True, exist_ok=False)
    return run(lab)


if __name__ == "__main__":
    raise SystemExit(main())
