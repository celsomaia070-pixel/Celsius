"""Optional ML.2.2 local Qwen3 embeddings + linear classifier baseline.

Runs only when explicitly opted in. It uses locally cached weights on CPU,
reads only the reviewed synthetic intent datasets and persists aggregate JSON.
No model download, model artifacts, customer documents, messages or app changes.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.message_intent import normalize_text  # noqa: E402
from evals.ml2_intent_cases import all_cases  # noqa: E402
from evals.ml23_stress_cases import stress_cases  # noqa: E402
from scripts.benchmark_ml22_intents import (  # noqa: E402
    challenge_breakdown,
    confidence_profile,
    evaluate,
    partition_cases,
)

MODEL_ALIAS = "qwen3-embedding-0.6b"
MIN_AVAILABLE_BYTES = 6 * 1024**3
MAX_CASES = 200


def model_cache_config_available() -> bool:
    """A cache *hint*, not evidence that the model weights can be loaded."""
    from huggingface_hub import try_to_load_from_cache

    from core.embeddings import resolve_embedding_model_name

    config = try_to_load_from_cache(resolve_embedding_model_name(MODEL_ALIAS), "config.json")
    return isinstance(config, str) and Path(config).is_file()


def run_offline_embedding_baseline(
    *,
    encoder_factory=None,
    ram_available_bytes: int | None = None,
) -> dict:
    """CPU-only experiment, designed for isolated subprocess invocation.

    Tests can inject an in-memory encoder without reading any HF model.
    """
    import numpy as np
    import psutil
    from sklearn.linear_model import LogisticRegression

    slices = partition_cases(all_cases())
    challenge = stress_cases()
    source = [c for split in ("train", "val", "test") for c in slices[split]]
    if len(source) + len(challenge) > MAX_CASES:
        raise ValueError("Dataset exceeds bounded offline evaluation capacity")
    sentences = [normalize_text(c.text) for c in source]
    stress_text = [normalize_text(c.text) for c in challenge]
    # Some training examples intentionally normalize alike inside one split.
    # Leakage means an utterance crosses *independent* dataset boundaries.
    if len(set(stress_text)) != len(stress_text) or set(sentences) & set(stress_text):
        raise ValueError("Cross-set normalized utterance leakage")
    start_rows = {
        split: sum(len(slices[s]) for s in ("train", "val", "test")[:idx])
        for idx, split in enumerate(("train", "val", "test"))
    }
    ram_available = (
        psutil.virtual_memory().available if ram_available_bytes is None else ram_available_bytes
    )
    base = {
        "status": "not_started",
        "model_alias": MODEL_ALIAS,
        "device": "cpu",
        "dataset_counts": {key: len(items) for key, items in slices.items()}
        | {"stress": len(challenge)},
        "source": "reviewed_synthetic_only",
        "user_text_exported": False,
        "saved_model_weights": False,
        "model_revision_verified": False,
        "model_license_verified": False,
        "production_routing_modified": False,
        "ram_available_at_start_bytes": int(ram_available),
    }
    if ram_available < MIN_AVAILABLE_BYTES:
        base["status"] = "skipped_insufficient_free_ram"
        return base

    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_DATASETS_OFFLINE"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"

    if encoder_factory is None:
        if not model_cache_config_available():
            base["status"] = "skipped_no_local_cache"
            return base
        import torch
        from sentence_transformers import SentenceTransformer

        from core.embeddings import resolve_embedding_model_name

        torch.set_num_threads(min(4, max(1, os.cpu_count() or 1)))
        name = resolve_embedding_model_name(MODEL_ALIAS)

        def encoder_factory():
            return SentenceTransformer(
                name,
                device="cpu",
                local_files_only=True,
                trust_remote_code=False,
            )

    process = psutil.Process()
    rss_pre = process.memory_info().rss
    started = time.perf_counter()
    try:
        model = encoder_factory()
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        base["status"] = "skipped_encoder_unavailable"
        base["unavailable_exception_type"] = type(exc).__name__
        return base
    base["cold_model_load_ms"] = round((time.perf_counter() - started) * 1000, 2)
    # Bound token length for short intent utterances in this isolated process.
    if hasattr(model, "max_seq_length"):
        model.max_seq_length = min(int(model.max_seq_length or 128), 128)

    def embed(model, values: list[str]):
        started = time.perf_counter()
        vectors = np.asarray(
            model.encode(
                values,
                batch_size=4,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            ),
            dtype=np.float32,
        )
        if vectors.ndim != 2 or len(vectors) != len(values):
            raise ValueError("Invalid embedding count/shape")
        if not np.isfinite(vectors).all() or not np.any(vectors):
            raise ValueError("Invalid embedding numerical values")
        return vectors, round((time.perf_counter() - started) * 1000, 2)

    try:
        regular, reg_ms = embed(model, sentences)
        stress_vectors, stress_ms = embed(model, stress_text)
        train, val, test = (
            regular[start_rows[split] : start_rows[split] + len(slices[split])]
            for split in ("train", "val", "test")
        )
        labels_train = [c.label for c in slices["train"]]
        labels_val = [c.label for c in slices["val"]]
        labels_test = [c.label for c in slices["test"]]
        labels_stress = [c.label for c in challenge]
        clf = LogisticRegression(max_iter=250, class_weight="balanced", random_state=42)
        start_fit = time.perf_counter()
        clf.fit(train, labels_train)
        fit_ms = round((time.perf_counter() - start_fit) * 1000, 2)
        predicted_val = clf.predict(val).tolist()
        predicted_test = clf.predict(test).tolist()
        predicted_stress = clf.predict(stress_vectors).tolist()
        index = {label: i for i, label in enumerate(clf.classes_)}
        val_probs = clf.predict_proba(val)
        validation_confidences = [
            float(row[index[label]]) for row, label in zip(val_probs, predicted_val, strict=True)
        ]
        base.update(
            {
                "status": "completed_offline_shadow_only",
                "embeddings": {
                    "dimension": int(regular.shape[1]),
                    "train_val_test_batch_ms": reg_ms,
                    "stress_batch_ms": stress_ms,
                    "amortized_embedding_ms": round(
                        (reg_ms + stress_ms) / (len(sentences) + len(stress_text)), 2
                    ),
                    "batch_not_interactive_latency": True,
                },
                "linear_fit_ms": fit_ms,
                "validation": evaluate(labels_val, predicted_val),
                "validation_confidence_profile": confidence_profile(
                    labels_val,
                    predicted_val,
                    validation_confidences,
                ),
                "test": evaluate(labels_test, predicted_test),
                "stress": evaluate(labels_stress, predicted_stress),
                "stress_breakdown": challenge_breakdown(challenge, predicted_stress),
                "rss_process_delta_bytes": process.memory_info().rss - rss_pre,
                "rss_not_model_only": True,
                "critical_gate_passed": (
                    evaluate(labels_test, predicted_test)["critical_misrouting_count"] == 0
                    and evaluate(labels_stress, predicted_stress)["critical_misrouting_count"] == 0
                ),
                "limitations": [
                    "Not an access decision or online routing rule",
                    "Small synthetic corpus; incomplete generalization",
                    "Warm batch throughput is not time-to-first-token or online latency",
                    "Classifier scores are not calibrated probabilities",
                    "RSS is process-level, not isolated model allocation",
                    "No model license/revision verification or VRAM measurement",
                ],
            }
        )
    finally:
        del model
    return base


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline-local-encoder", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/ML23-local-embedding-intent.json",
    )
    args = parser.parse_args()
    if not args.offline_local_encoder:
        print("No model loaded. Add --offline-local-encoder for isolated CPU evaluation.")
        return 0
    output = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if output.suffix.lower() != ".json":
        parser.error("Output must be JSON inside the project's .tmp directory")
    report = run_offline_embedding_baseline()
    output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output, report)
    print(
        json.dumps(
            {
                "status": report["status"],
                "validation_accuracy": report.get("validation", {}).get("accuracy"),
                "test_accuracy": report.get("test", {}).get("accuracy"),
                "stress_accuracy": report.get("stress", {}).get("accuracy"),
                "stress_critical": report.get("stress", {}).get("critical_misrouting_count"),
                "output": str(output),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
