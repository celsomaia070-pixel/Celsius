"""Run document progress interaction checks against the shipped JavaScript."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_document_progress_frontend():
    node = shutil.which("node")
    if node is None:
        pytest.skip("Node unavailable; run tests/js/document_progress.test.cjs with Node")
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, "--test", str(root / "tests/js/document_progress.test.cjs")],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
