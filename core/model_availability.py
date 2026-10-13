"""ML.1.2: passive GGUF model runtime status from the existing manager.

A lightweight report suitable for future UI/health endpoints. Unlike
MultiModelManager.get_manager(), this helper NEVER loads a model.
"""

from __future__ import annotations

from typing import Any


def passive_model_status(manager: Any, *, requested_model_id: str) -> dict[str, Any]:
    """Read an existing manager's runtime_info once; never warm up or switch."""
    if not isinstance(requested_model_id, str) or not requested_model_id.strip():
        raise ValueError("A model ID is required")
    try:
        runtime = manager.runtime_info()
    except Exception:
        # Do not leak filenames or exceptions to clients.
        return {
            "requested_model_id": requested_model_id,
            "loaded_model_id": None,
            "state": "state_unavailable",
            "busy": None,
            "cpu_fallback": None,
            "gpu_offload_verified": False,
        }
    if not isinstance(runtime, dict):
        return {
            "requested_model_id": requested_model_id,
            "loaded_model_id": None,
            "state": "state_unavailable",
            "busy": None,
            "cpu_fallback": None,
            "gpu_offload_verified": False,
        }

    loaded = runtime.get("loaded") is True
    actual = runtime.get("model_id") if isinstance(runtime.get("model_id"), str) else None
    busy = runtime.get("inference_busy") is True
    fallback = runtime.get("cpu_fallback") is True
    loading = runtime.get("loading") is True
    had_failure = isinstance(runtime.get("last_load_error_type"), str)
    if loading:
        state = "loading"
    elif not loaded and had_failure:
        state = "failed_to_load"
    elif not loaded:
        state = "unloaded_or_loading"
    elif actual is None:
        state = "identity_unknown"
    elif actual != requested_model_id:
        state = "different_model_loaded"
    elif busy:
        state = "busy"
    elif fallback:
        state = "cpu_fallback"
    else:
        state = "loaded_not_probed"

    return {
        "requested_model_id": requested_model_id,
        "loaded_model_id": actual if loaded else None,
        "state": state,
        "busy": busy,
        "loading": loading,
        "last_load_failed": had_failure,
        "cpu_fallback": fallback if loaded else None,
        # Runtime_info reports backend availability, NOT verified real offload.
        "gpu_offload_verified": False,
    }
