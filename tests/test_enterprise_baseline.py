"""Contratos do baseline: isolamento, ausência de conteúdo privado e falhas visíveis."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from evals import enterprise_baseline as baseline

ROOT = Path(__file__).resolve().parents[1]


def test_inventory_preserves_partial_capabilities_instead_of_claiming_completion():
    result = baseline.inventory(ROOT)
    modules = {module["id"]: module for module in result["modules"]}
    assert len(modules) == 13
    assert modules["inventory"]["source_tools"]
    assert modules["finance"]["source_tools"] == []
    assert modules["notifications"]["source_tools"] == []
    assert all(module["verified_end_to_end"] is None for module in modules.values())
    assert result["additional_source_ids"] == ["memory"]
    assert "gerar_relatorio_local" in result["derived_or_file_tools"]
    assert {mode["id"] for mode in result["modes"]} == {
        "assistente",
        "executor",
        "documentos",
        "estoque",
        "pesquisador",
        "desenvolvedor",
    }
    assert "gerar_relatorio_local" in next(
        mode["tools"] for mode in result["modes"] if mode["id"] == "executor"
    )


def test_environment_only_copies_allowed_settings_fields(monkeypatch):
    monkeypatch.setattr(baseline.importlib.metadata, "version", lambda name: "test-version")
    settings = SimpleNamespace(
        model=SimpleNamespace(llm_model="synthetic", num_ctx=2048, api_key="PRIVATE_SECRET"),
        agent=SimpleNamespace(
            chat_max_tokens=256, task_max_tokens=512, explicit_module_access=True
        ),
        private_document="PRIVATE_DOCUMENT",
        whatsapp_token="PRIVATE_TOKEN",
    )
    encoded = json.dumps(baseline.environment(settings))
    assert "synthetic" in encoded
    assert "PRIVATE_" not in encoded
    assert "not_measured_by_inventory" in encoded


def test_child_preferences_and_data_are_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("CELSIUS_PREFERENCES_FILE", "live-private-preferences.json")
    monkeypatch.setenv("CELSIUS_INVENTORY_FILE", "live-private-inventory.json")
    env = baseline.isolated_env(tmp_path)
    for name in (
        "CELSIUS_PREFERENCES_FILE",
        "CELSIUS_CUSTOMER_PROFILE_FILE",
        "CELSIUS_DATA_DIR",
        "CELSIUS_INVENTORY_FILE",
        "CELSIUS_MEMORIAS_FILE",
        "CELSIUS_CHATS_FILE",
    ):
        Path(env[name]).relative_to(tmp_path)
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["CELSIUS_TELEMETRY__ENABLED"] == "false"


def test_junit_does_not_copy_documents_credentials_or_parametrized_content(tmp_path, monkeypatch):
    import core.file_security as security

    monkeypatch.setattr(security, "_allowed_roots", [tmp_path])
    path = tmp_path / "tests.xml"
    path.write_text(
        '<testsuites><testsuite><testcase name="test_safe[PRIVATE_PARAM]">'
        '<failure message="PRIVATE_SECRET">PRIVATE_DOCUMENT</failure>'
        "<system-out>PRIVATE_TOKEN</system-out></testcase>"
        '<testcase name="test_ok"/><testcase name="test_skip"><skipped/></testcase>'
        "</testsuite></testsuites>",
        encoding="utf-8",
    )
    result = baseline.junit_summary(path)
    assert result == {
        "passed": 1,
        "failed": 1,
        "errors": 0,
        "skipped": 1,
        "failure_tests": ["test_safe"],
    }
    assert "PRIVATE" not in json.dumps(result)


@pytest.mark.parametrize("kind", ["suite", "measurement"])
def test_timeout_is_not_reported_as_success(tmp_path, monkeypatch, kind):
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("synthetic", 10, output=b"PRIVATE_CONTENT")

    monkeypatch.setattr(baseline.subprocess, "run", timeout)
    if kind == "suite":
        result = baseline.run_suite(ROOT, tmp_path, "quick", 10)
    else:
        result = baseline.run_measurement(ROOT, tmp_path, "fast", 1, 10)
    assert result["status"] == "timeout"
    assert result["complete"] is False
    assert "PRIVATE" not in json.dumps(result)


def test_timeout_progress_only_retains_test_filenames():
    error = subprocess.TimeoutExpired(
        "synthetic", 10, output=b"tests/test_synthetic.py PRIVATE_TEXT PRIVATE_SECRET"
    )
    result = baseline._timeout_report(error, 10)
    assert result["last_test_files"] == ["test_synthetic.py"]
    assert "PRIVATE" not in json.dumps(result)


def test_unsupported_suite_and_measurement_do_not_launch_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(baseline.subprocess, "run", lambda *a, **k: pytest.fail("child launched"))
    with pytest.raises(ValueError):
        baseline.run_suite(ROOT, tmp_path, "everything", 10)
    with pytest.raises(ValueError):
        baseline.run_measurement(ROOT, tmp_path, "external", 1, 10)


def test_report_retains_pytest_failure_without_raw_output(tmp_path, monkeypatch):
    import core.file_security as security

    monkeypatch.setattr(security, "_allowed_roots", [tmp_path])

    def failed(*args, **kwargs):
        (tmp_path / "pytest-results.xml").write_text(
            '<testsuites><testsuite><testcase name="test_failed">'
            "<failure>PRIVATE_TEXT</failure></testcase></testsuite></testsuites>",
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=1, stdout=b"PRIVATE_TEXT", stderr=b"PRIVATE_SECRET")

    monkeypatch.setattr(baseline.subprocess, "run", failed)
    result = baseline.run_suite(ROOT, tmp_path, "quick", 10)
    assert result["status"] == "failed" and result["failed"] == 1
    assert result["complete"] is True
    assert "PRIVATE" not in json.dumps(result)


def test_all_real_encoder_tests_are_marked_without_excluding_dataset_checks():
    import ast

    tree = ast.parse((ROOT / "tests/test_golden_set.py").read_text(encoding="utf-8"))
    real = []
    cheap = []
    for function in tree.body:
        if not isinstance(function, ast.FunctionDef) or not function.name.startswith("test_"):
            continue
        loads_encoder = any(
            isinstance(node, ast.Call)
            and (
                isinstance(node.func, ast.Name)
                and node.func.id in {"_current", "_lexical"}
                or isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "harness"
                and node.func.attr == "run"
            )
            for node in ast.walk(function)
        )
        markers = {ast.unparse(decorator) for decorator in function.decorator_list}
        if loads_encoder:
            assert {"pytest.mark.slow", "pytest.mark.real_model"} <= markers, function.name
            real.append(function.name)
        else:
            assert "pytest.mark.real_model" not in markers
            cheap.append(function.name)
    assert len(real) == 10 and len(cheap) == 6
