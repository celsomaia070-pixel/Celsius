"""Passive model status never starts inference, loads weights or hides uncertainty."""

from unittest.mock import Mock

import pytest

from core.model_availability import passive_model_status


@pytest.mark.parametrize(
    ("runtime", "expected"),
    [
        ({"loaded": False, "model_id": None}, "unloaded_or_loading"),
        ({"loaded": False, "model_id": None, "loading": True}, "loading"),
        (
            {"loaded": False, "model_id": None, "last_load_error_type": "ValueError"},
            "failed_to_load",
        ),
        ({"loaded": True, "model_id": "sample", "loading": True}, "loading"),
        ({"loaded": True, "model_id": None}, "identity_unknown"),
        ({"loaded": True, "model_id": "other"}, "different_model_loaded"),
        ({"loaded": True, "model_id": "sample", "inference_busy": True}, "busy"),
        ({"loaded": True, "model_id": "sample", "cpu_fallback": True}, "cpu_fallback"),
        ({"loaded": True, "model_id": "sample"}, "loaded_not_probed"),
    ],
)
def test_distinguishes_runtime_states_without_starting_model(runtime, expected):
    manager = Mock()
    manager.runtime_info.return_value = runtime
    result = passive_model_status(manager, requested_model_id="sample")
    assert result["state"] == expected
    assert result["gpu_offload_verified"] is False
    manager.runtime_info.assert_called_once_with()
    manager.start.assert_not_called()
    manager.is_healthy.assert_not_called()


def test_fallback_state_does_not_claim_gpu_speed_or_weights_ready():
    manager = Mock()
    manager.runtime_info.return_value = {
        "loaded": True,
        "model_id": "sample",
        "cpu_fallback": True,
        "inference_busy": False,
        "gpu_offload_available": True,
    }
    result = passive_model_status(manager, requested_model_id="sample")
    assert result["state"] == "cpu_fallback"
    assert not result["gpu_offload_verified"]


@pytest.mark.parametrize("invalid", [None, [], "offline", {"loaded": "yes"}])
def test_inconsistent_or_unavailable_info_fails_conservatively(invalid):
    manager = Mock()
    manager.runtime_info.return_value = invalid
    result = passive_model_status(manager, requested_model_id="sample")
    assert result["state"] in {"state_unavailable", "unloaded_or_loading"}
    assert result["gpu_offload_verified"] is False
    manager.start.assert_not_called()


def test_manager_runtime_failure_is_redacted():
    manager = Mock()
    manager.runtime_info.side_effect = RuntimeError("private/model/path")
    result = passive_model_status(manager, requested_model_id="sample")
    assert result["state"] == "state_unavailable"
    assert "private" not in str(result)


@pytest.mark.parametrize("name", ["", "  ", None, 1])
def test_refuses_unknown_requested_identity(name):
    with pytest.raises(ValueError):
        passive_model_status(Mock(), requested_model_id=name)
