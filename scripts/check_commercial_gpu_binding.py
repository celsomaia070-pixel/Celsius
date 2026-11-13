"""Commercial GPU binding release gate (does not load model weights).

Run inside the *candidate installation* environment. Returning success here
still requires a separate real-GGUF inference demonstration before release.
"""

from __future__ import annotations

import importlib.metadata
import json
from pathlib import Path

import tomllib
from packaging.version import Version

ROOT = Path(__file__).resolve().parents[1]


def check_gpu_binding(*, lock: Path = ROOT / "pylock.toml") -> dict:
    packages = tomllib.loads(lock.read_text(encoding="utf-8"))["packages"]
    matching = [item for item in packages if item["name"] == "llama-cpp-python"]
    if len(matching) != 1:
        return {"status": "blocked", "reason": "missing_or_ambiguous_locked_binding"}
    expected = matching[0]["version"]
    try:
        installed = importlib.metadata.version("llama-cpp-python")
    except importlib.metadata.PackageNotFoundError:
        return {
            "status": "blocked",
            "reason": "llama_cpp_not_installed",
            "expected_version": expected,
        }
    if Version(installed).public != Version(expected).public:
        return {
            "status": "blocked",
            "reason": "binding_version_mismatch",
            "expected_version": expected,
            "installed_version": installed,
        }
    try:
        from llama_cpp import llama_cpp

        supported = bool(llama_cpp.llama_supports_gpu_offload())
    except (AttributeError, ImportError, OSError, ValueError) as exc:
        return {
            "status": "blocked",
            "reason": "binding_not_importable",
            "error_type": type(exc).__name__,
            "expected_version": expected,
            "installed_version": installed,
        }
    return {
        "status": "candidate_gpu_capable" if supported else "blocked",
        "reason": "gpu_offload_api_supported" if supported else "gpu_offload_not_supported",
        "expected_version": expected,
        "installed_version": installed,
        "real_model_inference_approved": False,
        "production_release_approved": False,
    }


if __name__ == "__main__":
    report = check_gpu_binding()
    print("COMMERCIAL_GPU_GATE", json.dumps(report, sort_keys=True))
    raise SystemExit(0 if report["status"] == "candidate_gpu_capable" else 2)
