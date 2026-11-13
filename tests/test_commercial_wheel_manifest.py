"""Fail-closed checks for the commercial offline wheel provenance gate."""

from __future__ import annotations

import hashlib
import json
import sys

import pytest

from scripts.prepare_commercial_wheel_manifest import (
    OFFICIAL_VULKAN_RELEASE,
    OFFICIAL_VULKAN_SHA256,
    ROOT,
    checked_wheel,
    prepare,
)


def test_official_vulkan_release_asset_is_pinned():
    vendor = json.loads((ROOT / "tools" / "windows_vulkan_wheel.json").read_text("utf-8"))
    assert vendor["download_url"] == OFFICIAL_VULKAN_RELEASE
    assert vendor["sha256"] == OFFICIAL_VULKAN_SHA256
    assert vendor["name"] == "llama-cpp-python"
    assert vendor["version"] == "0.3.36"
    assert vendor["backend"] == "vulkan"
    assert vendor["platform"] == "win_amd64"


def test_wheel_integrity_is_checked_not_merely_filename(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Windows Vulkan distribution")
    file = tmp_path / "llama_cpp_python-0.3.36-py3-none-win_amd64.whl"
    file.write_bytes(b"synthetic valid digest only")
    expected = hashlib.sha256(file.read_bytes()).hexdigest()
    result = checked_wheel(tmp_path, file.name, "llama-cpp-python", "0.3.36", expected)
    assert result["sha256"] == expected
    file.write_bytes(b"tampered wheel")
    with pytest.raises(ValueError, match="SHA-256 divergente"):
        checked_wheel(tmp_path, file.name, "llama-cpp-python", "0.3.36", expected)
    with pytest.raises(ValueError, match="incompatível"):
        checked_wheel(tmp_path, file.name, "llama-cpp-python", "0.3.35", expected)


def test_vendor_ledger_modification_is_not_accepted(tmp_path):
    if sys.platform != "win32":
        pytest.skip("Windows Vulkan distribution")
    req = b"synthetic-req==1.0\n"
    (tmp_path / "requirements.in").write_bytes(req)
    lock_header = "# Celsius requirements.in sha256: " + hashlib.sha256(req).hexdigest()
    (tmp_path / "pylock.toml").write_text(
        lock_header + '\nlock-version = "1.0"\n', encoding="utf-8"
    )
    (tmp_path / "tools").mkdir()
    vendor = json.loads((ROOT / "tools" / "windows_vulkan_wheel.json").read_text("utf-8"))
    vendor["sha256"] = "0" * 64
    (tmp_path / "tools" / "windows_vulkan_wheel.json").write_text(
        json.dumps(vendor), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="lançamento oficial"):
        prepare(tmp_path, tmp_path)


def test_pdf_parser_security_floor_and_locked_version():
    import tomllib

    from packaging.version import Version

    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
    lock = tomllib.loads((ROOT / "pylock.toml").read_text("utf-8"))
    for group in ("documents", "all"):
        assert "pypdf>=6.21.4,<7.0" in project["project"]["optional-dependencies"][group]
    package = [p for p in lock["packages"] if p["name"] == "pypdf"]
    assert len(package) == 1
    assert Version(package[0]["version"]) >= Version("6.21.4")
    assert "pypdf>=6.21.4,<7.0" in (ROOT / "requirements.in").read_text("utf-8")
