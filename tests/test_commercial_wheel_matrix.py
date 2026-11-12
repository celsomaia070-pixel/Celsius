"""Verify Windows wheel compatibility diagnostics do not imply installation."""

from pathlib import Path

import pytest

from scripts.audit_commercial_wheel_matrix import assess, target_tags


def _packages():
    return [
        {"name": "pure-example", "version": "1.0"},
        {"name": "compiled-example", "version": "1.0"},
        {"name": "stable-example", "version": "1.0"},
    ]


def test_wheel_matrix_reports_real_target_tag_gap(tmp_path: Path):
    for name in (
        "pure_example-1.0-py3-none-any.whl",
        "compiled_example-1.0-cp314-cp314-win_amd64.whl",
        "stable_example-1.0-cp311-abi3-win_amd64.whl",
    ):
        (tmp_path / name).touch()
    result = assess(_packages(), tmp_path, ["3.11", "3.12", "3.14"])
    assert result["lock_package_count"] == 3
    assert result["validation"].startswith("filenames_and_tags_only")
    assert result["python_versions"]["3.11"]["missing_packages"] == ["compiled-example"]
    assert result["python_versions"]["3.12"]["missing_packages"] == ["compiled-example"]
    assert result["python_versions"]["3.14"]["missing_count"] == 0


def test_matrix_rejects_unsupported_python_and_duplicate_package(tmp_path):
    with pytest.raises(ValueError, match="3.11"):
        target_tags("3.10")
    with pytest.raises(ValueError, match="Versao alvo"):
        target_tags("bad")
    with pytest.raises(ValueError, match="repetidos"):
        assess([_packages()[0], _packages()[0]], tmp_path, ["3.14"])


def test_matrix_rejects_symlink_wheel(tmp_path):
    source = tmp_path / "external.whl"
    source.touch()
    link = tmp_path / "pure_example-1.0-py3-none-any.whl"
    try:
        link.symlink_to(source)
    except OSError:
        pytest.skip("Current Windows account cannot create a symlink")
    result = assess([_packages()[0]], tmp_path, ["3.14"])
    assert result["python_versions"]["3.14"]["missing_count"] == 1
