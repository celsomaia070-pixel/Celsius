"""Fail closed if first-party runtime starts using vulnerable DiskCache pickle paths.

CVE-2025-69872 / PYSEC-2026-2447: llama-cpp-python imports diskcache,
but Celsius does not currently request LlamaDiskCache or set_cache.
This is a *limited first-party static guard*, not a remediation of the
installed vulnerable upstream dependency or a production release approval.
"""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_DIRS = ("ai", "core", "workers")


def _unsafe_cache_calls(source: ast.AST) -> list[str]:
    found = []
    for node in ast.walk(source):
        if isinstance(node, ast.Import):
            for item in node.names:
                if item.name == "diskcache" or item.name.startswith("diskcache."):
                    found.append("diskcache import")
        elif isinstance(node, ast.ImportFrom):
            if node.module and (node.module == "diskcache" or node.module.startswith("diskcache.")):
                found.append("diskcache from-import")
        elif isinstance(node, ast.Name) and node.id == "LlamaDiskCache":
            found.append("LlamaDiskCache reference")
        elif isinstance(node, ast.Attribute) and node.attr == "LlamaDiskCache":
            found.append("LlamaDiskCache attribute")
        elif isinstance(node, ast.Call) and (
            isinstance(node.func, ast.Attribute) and node.func.attr == "set_cache"
        ):
            found.append("set_cache() call")
    return found


def test_first_party_runtime_does_not_enable_vulnerable_native_disk_cache():
    violations = {}
    for directory in RUNTIME_DIRS:
        for path in sorted((ROOT / directory).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            matches = _unsafe_cache_calls(
                ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            )
            if matches:
                violations[str(path.relative_to(ROOT))] = matches
    assert not violations, (
        "A dependencia diskcache 5.6.3 permanece vulneravel. "
        "O uso de cache em disco exige analise e correcao upstream: "
        f"{violations}"
    )


def test_static_guard_detects_new_cache_references():
    examples = (
        ("import diskcache", "diskcache import"),
        ("from diskcache import Cache", "diskcache from-import"),
        ("instance = LlamaDiskCache('user-dir')", "LlamaDiskCache reference"),
        ("llama.set_cache(untrusted)", "set_cache() call"),
    )
    for source, expected in examples:
        assert expected in _unsafe_cache_calls(ast.parse(source))
