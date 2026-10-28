from pathlib import Path

import pytest

from scripts.validate_ml_regression import (
    build_snapshot,
    environment_metadata,
    parse_collection_counts,
    regression_environment,
    summarize_junit,
    validate_node,
)


def test_snapshot_copies_source_without_live_state_or_model_weights(tmp_path):
    repo = tmp_path / "repo"
    for name, text in {
        "core/a.py": "VALUE = 1\n",
        "requirements-web.in": "synthetic manifest\n",
        "tests/test_a.py": "pass\n",
        "data/users.json": "private",
        ".env": "secret",
        "resources/weights.gguf": "weights",
        "core/private.key": "key",
    }.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    destination = repo / ".tmp/run/source"
    hashes = build_snapshot(repo, destination)
    assert set(hashes) == {"core/a.py", "tests/test_a.py", "requirements-web.in"}
    (destination / "core/a.py").write_text("changed", encoding="utf-8")
    assert (repo / "core/a.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    with pytest.raises(FileExistsError):
        build_snapshot(repo, destination)
    with pytest.raises(PermissionError):
        build_snapshot(repo, tmp_path / "outside")


def test_child_environment_drops_live_celsius_paths(monkeypatch, tmp_path):
    monkeypatch.setenv("CELSIUS_DATA_DIR", "live-data")
    monkeypatch.setenv("CELSIUS_RAG_REVOCATION_AUTHORITY_DIR", "live-authority")
    monkeypatch.setenv("PYTEST_ADDOPTS", "--unexpected-option")
    env = regression_environment(tmp_path)
    assert "CELSIUS_DATA_DIR" not in env
    assert "CELSIUS_RAG_REVOCATION_AUTHORITY_DIR" not in env
    assert "PYTEST_ADDOPTS" not in env
    assert Path(env["CELSIUS_PREFERENCES_FILE"]).is_relative_to(tmp_path)
    assert env["HF_HUB_OFFLINE"] == "1"
    assert env["PYTHONUNBUFFERED"] == "1"
    assert env["GIT_CEILING_DIRECTORIES"] == str(tmp_path.resolve().parent)


def test_selected_nodes_cannot_escape_the_test_directory(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_sample.py").write_text("pass\n", encoding="utf-8")
    assert (
        validate_node(tmp_path, "tests/test_sample.py::test_example")
        == "tests/test_sample.py::test_example"
    )
    with pytest.raises(PermissionError):
        validate_node(tmp_path, "../outside.py")
    with pytest.raises(ValueError):
        validate_node(tmp_path, "tests/missing.py")


def test_junit_summary_separates_failures_errors_and_skips(tmp_path):
    report = tmp_path / "tests.xml"
    report.write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite tests="4" failures="1" errors="1" skipped="1">
    <testcase classname="tests.test_a" name="test_ok" time="0.1" />
    <testcase classname="tests.test_a" name="test_fail" time="0.2">
      <failure message="boom">trace</failure>
    </testcase>
    <testcase classname="tests.test_a" name="test_error" time="0.3">
      <error message="crashed">trace</error>
    </testcase>
    <testcase classname="tests.test_a" name="test_skip" time="0.0">
      <skipped message="dependency missing" />
    </testcase>
  </testsuite>
</testsuites>
""",
        encoding="utf-8",
    )
    summary = summarize_junit(report)
    assert summary["available"] is True
    assert summary["total"] == 4
    assert summary["passed"] == 1
    assert summary["failures"] == 1
    assert summary["errors"] == 1
    assert summary["skipped"] == 1
    assert summary["failed_nodes"][0]["node"] == "tests.test_a::test_fail"
    assert summary["error_nodes"][0]["message"] == "crashed"
    assert summary["skipped_nodes"][0]["message"] == "dependency missing"


def test_junit_summary_handles_missing_and_invalid_reports(tmp_path):
    missing = summarize_junit(tmp_path / "missing.xml")
    assert missing == {"available": False}
    invalid = tmp_path / "invalid.xml"
    invalid.write_text("<testsuites>", encoding="utf-8")
    assert summarize_junit(invalid) == {"available": False}


def test_collection_counts_cover_selected_and_deselected_runs():
    assert parse_collection_counts("collected 4711 items / 59 deselected / 4652 selected") == {
        "available": True,
        "collected": 4711,
        "deselected": 59,
        "selected": 4652,
    }
    assert parse_collection_counts("collected 27 items") == {
        "available": True,
        "collected": 27,
        "deselected": 0,
        "selected": 27,
    }
    assert parse_collection_counts("no tests ran") == {"available": False}


def test_environment_metadata_is_json_serializable():
    metadata = environment_metadata()
    assert metadata["python_version"]
    assert metadata["system"]
    assert "pytest_version" in metadata
