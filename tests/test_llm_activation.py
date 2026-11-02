import importlib.metadata
import json
from types import SimpleNamespace

import pytest

from core.json_persistence import atomic_write_json
from core.model_releases import get_release, runtime_contract_digest
from scripts.activate_llm_release import activate


@pytest.fixture
def activation_files(tmp_path, monkeypatch):
    preferences = tmp_path / "preferences.json"
    original = {
        "customer": {"user_name": "Fictício"},
        "custom_section": {"keep": True},
        "model": {"llm_model": "qwen3-8b-q4km", "enabled_llm_model_ids": ["qwen3-8b-q4km"]},
    }
    atomic_write_json(preferences, original)
    control = {"environment_fixed": False}

    class Settings:
        local_preferences_file = preferences

        def __init__(self):
            self.model = SimpleNamespace()

        def initialize(self):
            value = json.loads(preferences.read_text(encoding="utf-8"))["model"]
            self.model.llm_model = (
                "qwen3-8b-q4km" if control["environment_fixed"] else value["llm_model"]
            )
            self.model.enabled_llm_model_ids = value["enabled_llm_model_ids"]

        def get_model_path(self, model):
            return tmp_path / (model + ".gguf")

        def get_mmproj_path(self, model):
            return tmp_path / (model + ".mmproj.gguf")

    monkeypatch.setattr("core.settings.Settings", Settings)
    monkeypatch.setattr("core.model_downloader.verify_model_file", lambda *a: "verified")
    monkeypatch.setattr("core.file_security.restrict_private_file", lambda *a: None)

    def report(model):
        release = get_release(model)
        path = tmp_path / (model + ".json")
        atomic_write_json(
            path,
            {
                "model_id": model,
                "status": "passed",
                "native_exit_code": 0,
                "revision": release.revision,
                "model_sha256": release.sha256,
                "projector_sha256": release.mmproj_sha256,
                "backend_version": importlib.metadata.version("llama-cpp-python"),
                "runtime_contract_sha256": runtime_contract_digest(),
                "cases": [
                    {"name": name, "passed": True}
                    for name in ["text", "tool_protocol", "tool_history", "vision"]
                ],
            },
        )
        return path

    return preferences, original, control, report


def test_activation_preserves_customer_and_unknown_fields_and_creates_rollback(activation_files):
    preferences, original, _, report = activation_files
    primary, other = "qwen3.5-9b-q4km", "gemma4-e4b-q4_0"
    backup = activate(primary, [other], [report(primary), report(other)])
    result = json.loads(preferences.read_text(encoding="utf-8"))
    assert result["customer"] == original["customer"]
    assert result["custom_section"] == original["custom_section"]
    assert result["model"]["llm_model"] == primary
    assert result["model"]["vision_llm_model"] == primary
    assert result["model"]["single_model_resident"] is True
    assert json.loads(backup.read_text(encoding="utf-8")) == original


@pytest.mark.parametrize(
    "field,value",
    [
        ("status", "failed"),
        ("cases", []),
        ("revision", "main"),
        ("runtime_contract_sha256", "stale"),
        ("native_exit_code", 3221226505),
        ("native_exit_code", None),
        ("native_exit_code", False),
    ],
)
def test_invalid_receipt_cannot_change_active_preferences(activation_files, field, value):
    preferences, original, _, report = activation_files
    path = report("qwen3.5-9b-q4km")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    receipt[field] = value
    atomic_write_json(path, receipt)
    with pytest.raises(ValueError):
        activate("qwen3.5-9b-q4km", [], [path])
    assert json.loads(preferences.read_text(encoding="utf-8")) == original


def test_environment_override_rolls_back_selection_instead_of_claiming_success(activation_files):
    preferences, original, control, report = activation_files
    control["environment_fixed"] = True
    with pytest.raises(ValueError, match="ambiente"):
        activate("qwen3.5-9b-q4km", [], [report("qwen3.5-9b-q4km")])
    assert json.loads(preferences.read_text(encoding="utf-8")) == original


def test_legacy_receipt_without_native_exit_cannot_activate(activation_files):
    preferences, original, _, report = activation_files
    path = report("qwen3.5-9b-q4km")
    receipt = json.loads(path.read_text(encoding="utf-8"))
    del receipt["native_exit_code"]
    atomic_write_json(path, receipt)
    with pytest.raises(ValueError, match="Validação incompleta"):
        activate("qwen3.5-9b-q4km", [], [path])
    assert json.loads(preferences.read_text(encoding="utf-8")) == original


def test_corrupt_artifact_is_rejected_before_any_preference_change(activation_files, monkeypatch):
    preferences, original, _, report = activation_files

    def bad(*args):
        raise ValueError("hash mismatch")

    monkeypatch.setattr("core.model_downloader.verify_model_file", bad)
    with pytest.raises(ValueError, match="hash mismatch"):
        activate("qwen3.5-9b-q4km", [], [report("qwen3.5-9b-q4km")])
    assert json.loads(preferences.read_text(encoding="utf-8")) == original


@pytest.mark.parametrize(
    ("worker_status", "exit_code", "expected_status", "return_code"),
    [
        ("worker_passed", 0, "passed", 0),
        ("worker_passed", 7, "failed", 1),
        (None, 0, "failed", 1),
    ],
)
def test_validation_receipt_requires_normal_worker_exit(
    tmp_path, monkeypatch, worker_status, exit_code, expected_status, return_code
):
    import sys

    from scripts import validate_llm_release as cli

    output = tmp_path / "receipt.json"
    atomic_write_json(output, {"model_id": "old", "status": "passed", "native_exit_code": 0})
    monkeypatch.setattr("core.json_persistence.restrict_private_file", lambda path: None)

    class FakeProcess:
        def wait(self, timeout=None):
            if worker_status is not None:
                atomic_write_json(output, {"model_id": "new", "status": worker_status})
            return exit_code

    monkeypatch.setattr(cli.subprocess, "Popen", lambda *args, **kwargs: FakeProcess())
    monkeypatch.setattr(sys, "argv", ["validate", "--model", "new", "--output", str(output)])
    assert cli.main() == return_code
    receipt = json.loads(output.read_text(encoding="utf-8"))
    assert receipt["status"] == expected_status
    assert receipt["native_exit_code"] == exit_code
    assert receipt["model_id"] == "new"
