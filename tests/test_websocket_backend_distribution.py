"""Commercial WebSocket packaging contract, using no customer data or network."""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = "websockets>=16.0,<17.0"


def test_websocket_is_part_of_web_and_full_installation_contract():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    optional = project["project"]["optional-dependencies"]
    assert PIN in optional["web"]
    assert PIN in optional["all"]
    for name in ("requirements.in", "requirements.txt", "requirements-web.in"):
        assert PIN in (ROOT / name).read_text(encoding="utf-8").splitlines()


def test_websocket_artifact_is_locked_with_integrity_hash():
    lock_content = (ROOT / "pylock.toml").read_text(encoding="utf-8")
    lock = tomllib.loads(lock_content)
    canonical = (ROOT / "requirements.in").read_bytes().replace(b"\r\n", b"\n")
    expected_header = "# Celsius requirements.in sha256: " + hashlib.sha256(canonical).hexdigest()
    assert lock_content.startswith(expected_header + "\n")
    matching = [p for p in lock["packages"] if p["name"] == "websockets"]
    assert len(matching) == 1
    package = matching[0]
    assert package["version"].startswith("16.")
    assert package["wheels"]
    for wheel in package["wheels"]:
        assert wheel["url"].startswith("https://files.pythonhosted.org/")
        assert len(wheel["hashes"]["sha256"]) == 64


@pytest.mark.integration
def test_uvicorn_real_loopback_websocket_upgrade():
    """Real loopback socket and HTTP 101 upgrade, with synthetic ASGI data."""
    script = ROOT / "scripts" / "verify_websocket_backend.py"
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "WEBSOCKET_UPGRADE_OK" in result.stdout
