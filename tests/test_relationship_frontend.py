"""Regressões do consumidor real, com fetch/DOM sintéticos e sem servidor/modelo."""

import shutil
import subprocess
from pathlib import Path

import pytest


def test_relationship_frontend_node_regressions():
    node = shutil.which("node")
    if node is None:
        pytest.skip(
            "Node indisponível; executar tests/js/relationships.test.cjs em ambiente com Node"
        )
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [node, "--test", str(root / "tests/js/relationships.test.cjs")],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
