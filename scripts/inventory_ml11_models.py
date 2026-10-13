"""ML.1.1: passive offline inventory of configured Celsius model resources.

No files other than the opt-in JSON report are created; model weights are NOT
loaded. A cached Hugging Face config does not imply complete model weights.
Licenses, revisions, GPU offload and multilingual support are NOT guessed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path  # noqa: E402
from core.json_persistence import atomic_write_json  # noqa: E402
from core.model_catalog import CELSIUS_MODEL_CATALOG, ModelCapability  # noqa: E402

_EMBEDDING_HUB_IDS = {
    "qwen3-embedding-0.6b": "Qwen/Qwen3-Embedding-0.6B",
    "qwen3-embedding-4b": "Qwen/Qwen3-Embedding-4B",
}
_MAX_HASH_BYTES = 16 * 1024**3


def hash_local_weight(path: Path, *, limit: int = _MAX_HASH_BYTES) -> str:
    """Explicit opt-in: stream known GGUF only, never follow links or directories."""
    if path.is_symlink() or not path.is_file() or path.suffix.lower() != ".gguf":
        raise ValueError("Only regular GGUF files may be hashed")
    if path.stat().st_size > limit:
        raise ValueError("GGUF exceeds bounded verification limit")
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            digest.update(block)
    return digest.hexdigest()


def model_entry(spec: Any, settings: Any, *, include_hash: bool = False) -> dict:
    """Return stable, path-free catalog facts and conservative availability."""
    embedding = ModelCapability.EMBEDDING in spec.capabilities
    entry = {
        "model_id": spec.id,
        "catalog_family": spec.family,
        "tasks": [cap.value for cap in spec.capabilities],
        "backend_expected": "sentence-transformers" if embedding else "llama.cpp",
        "format_expected": "HF" if embedding else "GGUF",
        "quantization_recommended": spec.recommended_quant,
        "estimated_minimum_ram_gb": spec.min_ram_gb,
        "estimated_minimum_vram_mb": spec.min_vram_mb,
        "file_bytes": None,
        "sha256": None,
        "digest_status": "not_requested",
        "availability": "not_verified",
        "license": None,
        "license_status": "unverified_review_model_card_before_distribution",
        "model_revision": None,
        "multilingual_supported": None,
        "gpu_offload_verified": False,
        "measured_inference_cost": None,
        "data_access": "model_directory_metadata_only",
    }
    if embedding:
        hub_id = _EMBEDDING_HUB_IDS.get(spec.id)
        if hub_id is None:
            entry["availability"] = "unmapped_embedding_id"
        else:
            from huggingface_hub import try_to_load_from_cache

            cached = try_to_load_from_cache(hub_id, "config.json")
            entry["availability"] = (
                "cache_metadata_only"
                if isinstance(cached, str) and Path(cached).is_file()
                else "not_cached"
            )
        entry["digest_status"] = "not_applicable_to_cache_metadata"
        return entry

    from core.config import get_model_by_id

    registered = get_model_by_id(spec.id)
    if registered is None:
        entry["availability"] = "unmapped_gguf_id"
        return entry

    path = settings.get_model_path(spec.id)
    # No fallback 'model.gguf' for unknown IDs. Never read outside the two
    # configured model-resource roots, including through symbolic links.
    roots = (settings.resources_dir, settings.bundled_resources_dir)
    if path.is_symlink() or not any(
        path.resolve().is_relative_to(root.resolve()) for root in roots
    ):
        entry["availability"] = "untrusted_model_path"
        return entry
    if path.is_file() and path.suffix.lower() == ".gguf":
        entry["availability"] = "file_present_not_load_verified"
        entry["file_bytes"] = path.stat().st_size
        if include_hash:
            entry["sha256"] = hash_local_weight(path)
            entry["digest_status"] = "sha256_verified"
    else:
        entry["availability"] = "not_installed"
    return entry


def inventory(settings: Any, *, include_hash: bool = False, specs=None) -> dict:
    catalog = tuple(CELSIUS_MODEL_CATALOG.values()) if specs is None else tuple(specs)
    return {
        "schema": "celsius_ml11_model_inventory_v1",
        "scope": "offline_read_only_model_metadata",
        "model_count": len(catalog),
        "hash_read_explicit": include_hash,
        "models": [model_entry(spec, settings, include_hash=include_hash) for spec in catalog],
        "limitations": [
            "File presence is not proof of readable weights or working inference.",
            "Hugging Face config cache is not proof that embedding weights exist.",
            "No license, revision, multilingual performance, RAM/VRAM or timing claimed without evidence.",
            "Model absolute paths and user prompts are never included in the report.",
            "No downloads, subprocesses, inference, DB writes or service changes.",
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scan-local", action="store_true")
    parser.add_argument("--hash-local-gguf", action="store_true")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / ".tmp/enterprise-plan/ML11-model-inventory.json",
    )
    args = parser.parse_args()
    if not args.scan_local:
        print("No models inspected. Use --scan-local for metadata-only inventory.")
        return 0
    destination = validate_managed_path(args.output.resolve(), data_root=ROOT / ".tmp")
    if destination.suffix.lower() != ".json":
        parser.error("Output must be JSON inside Celsius .tmp")
    from core.settings import get_settings

    result = inventory(get_settings(), include_hash=args.hash_local_gguf)
    destination.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(destination, result)
    print(
        json.dumps(
            {
                "models": result["model_count"],
                "file_present": sum(
                    m["availability"] == "file_present_not_load_verified" for m in result["models"]
                ),
                "embedding_metadata_cached": sum(
                    m["availability"] == "cache_metadata_only" for m in result["models"]
                ),
                "hash_read_explicit": args.hash_local_gguf,
                "output": str(destination),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
