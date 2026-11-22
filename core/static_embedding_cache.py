"""Cache descartável dos catálogos públicos; nunca de consultas ou dados do usuário."""

from __future__ import annotations

import hashlib
import json
import math
import re
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json
from core.operation_control import check_control
from core.turn_metrics import phase

_MAX_BYTES = 8 * 1024 * 1024
_MAX_ENTRIES = 128
_MAX_DIMENSION = 4096
_DTYPE_LIMITS = {
    "float16": 65504.0,
    "float32": 3.4028234663852886e38,
    "float64": 1.7976931348623157e308,
}
_KNOWN_MODULES = {
    "sentence_transformers.models.Transformer.Transformer",
    "sentence_transformers.models.Pooling.Pooling",
    "sentence_transformers.models.Normalize.Normalize",
    "sentence_transformers.base.modules.transformer.Transformer",
    "sentence_transformers.sentence_transformer.modules.pooling.Pooling",
    "sentence_transformers.sentence_transformer.modules.normalize.Normalize",
}


def _dimension(model) -> int:
    method = getattr(model, "get_embedding_dimension", None)
    return method() if callable(method) else model.get_sentence_embedding_dimension()


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()


def _model_identity(model: Any, model_name: str) -> str | None:
    from core.embedding_worker import IsolatedSentenceTransformer

    if isinstance(model, IsolatedSentenceTransformer):
        return model.catalog_identity(model_name)
    try:
        transformer = model._first_module()
        config = transformer.auto_model.config
        revision = config._commit_hash
        if not isinstance(revision, str) or not re.fullmatch(r"[a-fA-F0-9]{40,64}", revision):
            return None
        dimension = _dimension(model)
        if type(dimension) is not int or not 0 < dimension <= _MAX_DIMENSION:
            return None
        modules = list(model._modules.values())
        # Sem revisão verificável/configuração conhecida, recalcular é mais seguro.
        if any(
            f"{type(item).__module__}.{type(item).__qualname__}" not in _KNOWN_MODULES
            for item in modules
        ):
            return None
        return _digest(
            {
                "format": 1,
                "model": model_name,
                "revision": revision,
                "config": config.to_dict(),
                "modules": [(type(item).__qualname__, item.get_config_dict()) for item in modules],
                "prompts": model.prompts,
                "default_prompt": model.default_prompt_name,
                "truncate_dim": model.truncate_dim,
                "dimension": dimension,
                "device": str(model.device),
                "dtype": str(transformer.auto_model.dtype),
                "versions": {
                    name: version(name)
                    for name in ("sentence-transformers", "transformers", "torch")
                },
            }
        )
    except (AttributeError, TypeError, ValueError, PackageNotFoundError):
        return None


def _valid_entry(entry: Any) -> bool:
    if not isinstance(entry, dict) or set(entry) != {"dtype", "vector"}:
        return False
    values = entry["vector"]
    dtype = entry["dtype"]
    if dtype not in ("float16", "float32", "float64"):
        return False
    return (
        isinstance(values, list)
        and 0 < len(values) <= _MAX_DIMENSION
        and all(
            type(value) in (int, float)
            and abs(value) <= _DTYPE_LIMITS[dtype]
            and math.isfinite(value)
            for value in values
        )
        and any(value != 0 for value in values)
    )


def _read(path, identity: str, dimension: int) -> dict:
    try:
        with path.open("rb") as handle:
            raw = handle.read(_MAX_BYTES + 1)
        if len(raw) > _MAX_BYTES:
            return {}
        record = json.loads(raw)
        entries = record["entries"]
        if (
            record["schema"] != 1
            or record["identity"] != identity
            or not isinstance(entries, dict)
            or len(entries) > _MAX_ENTRIES
            or record["digest"] != _digest(entries)
            or any(
                not re.fullmatch(r"[a-f0-9]{64}", key)
                or not _valid_entry(entry)
                or len(entry["vector"]) != dimension
                for key, entry in entries.items()
            )
        ):
            return {}
        return entries
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return {}


def encode_catalog_descriptions(model, texts: list[str], *, catalog: str, model_name: str):
    """Reutiliza somente vetores estáticos com identidade, conteúdo e integridade válidos."""
    from core.embeddings import encode_static_descriptions
    from core.settings import get_settings

    check_control()
    if catalog not in {"tools", "modes"}:
        raise ValueError("Catálogo estático desconhecido")
    identity = _model_identity(model, model_name)
    if not texts or identity is None or len(texts) > _MAX_ENTRIES:
        return encode_static_descriptions(model, texts)
    try:
        root = get_settings().data_dir
        path = validate_managed_path(
            root / "cache" / "static_embeddings" / f"{catalog}-{identity}.json", data_root=root
        )
    except (OSError, PermissionError):
        return encode_static_descriptions(model, texts)

    import numpy as np

    keys = [hashlib.sha256(text.encode()).hexdigest() for text in texts]
    with phase("static_catalog_cache"):
        entries = _read(path, identity, _dimension(model))
    check_control()
    missing = list(dict.fromkeys(key for key in keys if key not in entries))
    if missing:
        source = dict(zip(keys, texts, strict=True))
        vectors = encode_static_descriptions(model, [source[key] for key in missing])
        check_control()
        updates = {
            key: {"dtype": str(vector.dtype), "vector": vector.tolist()}
            for key, vector in zip(missing, vectors, strict=True)
        }
        if not all(_valid_entry(entry) for entry in updates.values()):
            # Cache é opcional: nunca corrigir/truncar um vetor produzido pelo encoder.
            fresh = dict(zip(missing, vectors, strict=True))
            return [
                fresh[key]
                if key in fresh
                else np.asarray(entries[key]["vector"], dtype=entries[key]["dtype"])
                for key in keys
            ]
        entries.update(updates)
        if len(entries) > _MAX_ENTRIES:
            entries = {key: entries[key] for key in dict.fromkeys(keys)}
        record = {"schema": 1, "identity": identity, "entries": entries, "digest": _digest(entries)}
        if len(json.dumps(record).encode()) <= _MAX_BYTES:
            try:
                with phase("static_catalog_cache"):
                    # Escritas concorrentes podem perder acertos de cache, nunca dados de negócio.
                    atomic_write_json(path, record)
            except OSError:
                pass
    check_control()
    return [np.asarray(entries[key]["vector"], dtype=entries[key]["dtype"]) for key in keys]
