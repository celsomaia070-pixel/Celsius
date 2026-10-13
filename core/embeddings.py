"""Embedding model helpers for Celsius.

Keep user-facing aliases stable while loading the real provider model ids.
"""

from __future__ import annotations

import hashlib
import threading
from typing import Any

from core.operation_control import OperationTimeoutError, cancellable_lock, check_control
from core.turn_metrics import phase

EMBEDDING_MODEL_ALIASES = {
    "qwen3-embedding-0.6b": "Qwen/Qwen3-Embedding-0.6B",
    "qwen3-embedding-4b": "Qwen/Qwen3-Embedding-4B",
}
_MODEL_CACHE: dict[str, Any] = {}
_MODEL_CACHE_LOCK = threading.RLock()


def encode_static_descriptions(model: Any, texts: list[str]):
    """Bound CPU padding/work per batch without changing shared model settings."""
    check_control()
    device = getattr(model, "device", None)
    if str(device) == "cpu":
        vectors = []
        for start in range(0, len(texts), 4):
            check_control()
            with cancellable_lock(_MODEL_CACHE_LOCK):
                vectors.extend(
                    model.encode(texts[start : start + 4], batch_size=4, show_progress_bar=False)
                )
    else:
        with cancellable_lock(_MODEL_CACHE_LOCK):
            vectors = model.encode(texts)
    check_control()
    return vectors


def encode_retrieval_query(model: Any, text: str):
    """Instruction-aware retrieval uses query prompts, never on indexed descriptions."""
    check_control()
    prompts = getattr(model, "prompts", None)
    options = {"prompt_name": "query"} if isinstance(prompts, dict) and "query" in prompts else {}
    prompt = prompts.get("query", "") if isinstance(prompts, dict) else ""
    if isinstance(prompt, str) and prompt.startswith("Instruct:"):
        prompt = (
            "Instruct: Given a user request, retrieve descriptions of tools or agents "
            "that can carry out the requested action.\nQuery: "
        )
        options = {"prompt": prompt}
    from core.turn_metrics import current_metrics

    metrics = current_metrics()
    cache = getattr(metrics, "_retrieval_queries", {}) if metrics is not None else {}
    key = (id(model), hashlib.sha256((str(prompt) + "\0" + text).encode("utf-8")).digest())
    if key in cache:
        return cache[key]
    with phase("embedding_query"), cancellable_lock(_MODEL_CACHE_LOCK):
        vector = model.encode([text], **options)[0]
    check_control()
    if metrics is not None:
        cache[key] = vector
        metrics._retrieval_queries = cache
    return vector


def resolve_embedding_model_name(model_name: str) -> str:
    """Return the loadable SentenceTransformer model id for *model_name*."""
    normalized = (model_name or "").strip()
    return EMBEDDING_MODEL_ALIASES.get(normalized.lower(), normalized)


def create_sentence_transformer(model_name: str):
    """Return one shared SentenceTransformer instance per resolved model."""
    from sentence_transformers import SentenceTransformer

    resolved_name = resolve_embedding_model_name(model_name)
    with cancellable_lock(_MODEL_CACHE_LOCK):
        model = _MODEL_CACHE.get(resolved_name)
        if model is None:
            # Separar o custo frio do encoder do carregamento do LLM principal.
            with phase("embedding_load"):
                model = SentenceTransformer(
                    resolved_name,
                    local_files_only=True,
                )
                check_control()
                _MODEL_CACHE[resolved_name] = model
        return model


def clear_sentence_transformer_cache() -> None:
    """Clear shared models for controlled shutdowns and isolated tests."""
    with _MODEL_CACHE_LOCK:
        _MODEL_CACHE.clear()


def try_get_sentence_transformer(model_name: str) -> Any | None:
    """Return the shared model, or ``None`` when it cannot be loaded.

    Several call sites (sub-agent classification, tool retrieval, mode routing)
    need the same model and must all degrade to a lexical path rather than
    fail. They share this accessor so the singleton and its failure handling
    live in one place instead of being re-implemented per caller.
    """
    try:
        return create_sentence_transformer(model_name)
    except OperationTimeoutError:
        raise
    except Exception:
        return None
