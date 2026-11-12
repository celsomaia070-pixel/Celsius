"""Source-only checks: do not certify models, GPU, wheels, or production readiness."""

import ast
import hashlib
import json
import re
import unittest
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


class CommercialSourceContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))
        cls.lock = tomllib.loads((ROOT / "pylock.toml").read_text("utf-8"))
        cls.packages = {x["name"]: x for x in cls.lock["packages"]}

    def test_lock_count_hash_and_sources(self):
        packages = self.lock["packages"]
        self.assertEqual(len(packages), 149)
        self.assertEqual(len(self.packages), 149, "Duplicate package names")
        source = (ROOT / "requirements.in").read_bytes().replace(b"\r\n", b"\n")
        header = "# Celsius requirements.in sha256: " + hashlib.sha256(source).hexdigest()
        self.assertEqual((ROOT / "pylock.toml").read_text("utf-8").splitlines()[0], header)
        for pkg in packages:
            self.assertTrue(pkg.get("name") and pkg.get("version"))
            sources = pkg.get("wheels", []) + ([pkg["sdist"]] if pkg.get("sdist") else [])
            self.assertTrue(sources, pkg["name"])
            for source in sources:
                self.assertRegex(source["hashes"]["sha256"], SHA256)

    def test_security_floor(self):
        self.assertEqual(self.project["project"]["requires-python"], ">=3.11")
        for name, version in (
            ("pillow", "13.0.0"),
            ("pypdf", "6.21.4"),
            ("llama-cpp-python", "0.3.36"),
        ):
            self.assertEqual(self.packages[name]["version"], version)
        for group in ("documents", "all"):
            deps = self.project["project"]["optional-dependencies"][group]
            self.assertIn("Pillow>=13.0,<14.0", deps)
            self.assertIn("pypdf>=6.21.4,<7.0", deps)

    def test_security_bootstrap_and_gpu_asset_are_pinned(self):
        vulkan = json.loads((ROOT / "tools/windows_vulkan_wheel.json").read_text("utf-8"))
        self.assertEqual(vulkan["version"], "0.3.36")
        self.assertEqual(vulkan["platform"], "win_amd64")
        self.assertEqual(vulkan["backend"], "vulkan")
        self.assertRegex(vulkan["sha256"], SHA256)
        self.assertTrue(vulkan["download_url"].startswith("https://github.com/abetlen/"))
        pip = json.loads((ROOT / "tools/windows_pip_bootstrap.json").read_text("utf-8"))
        self.assertEqual((pip["name"], pip["version"]), ("pip", "26.3"))
        self.assertEqual(pip["wheel"], "pip-26.3-py3-none-any.whl")
        self.assertRegex(pip["sha256"], SHA256)
        self.assertTrue(pip["source_url"].startswith("https://files.pythonhosted.org/"))

    def test_first_party_code_does_not_enable_diskcache(self):
        violations = []
        for part in ("ai", "core", "workers"):
            for file in (ROOT / part).rglob("*.py"):
                tree = ast.parse(file.read_text("utf-8"), filename=str(file))
                for node in ast.walk(tree):
                    if (
                        isinstance(node, ast.Import)
                        and any(
                            entry.name == "diskcache" or entry.name.startswith("diskcache.")
                            for entry in node.names
                        )
                        or (
                            isinstance(node, ast.ImportFrom)
                            and node.module
                            and (node.module == "diskcache" or node.module.startswith("diskcache."))
                        )
                        or isinstance(node, ast.Name)
                        and node.id == "LlamaDiskCache"
                        or isinstance(node, ast.Attribute)
                        and node.attr
                        in (
                            "LlamaDiskCache",
                            "set_cache",
                        )
                    ):
                        violations.append(str(file))
        self.assertFalse(violations, violations)
        doc = (ROOT / "docs/INTEGRACAO_COMERCIAL_20261106.md").read_text("utf-8")
        self.assertIn("PYSEC-2026-2447", doc)

    def test_native_cache_is_rechecked_on_every_inference_entry(self):
        """Source-only gate; runtime behavior remains covered by pytest."""
        tree = ast.parse((ROOT / "core/llama_cpp.py").read_text("utf-8"))
        manager = next(
            node
            for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "LlamaManager"
        )
        methods = {node.name: node for node in manager.body if isinstance(node, ast.FunctionDef)}
        guard_name = "_ensure_uncached_before_inference_unlocked"
        for name in (
            "prompt_token_count",
            "_warm_up_async",
            "create_chat_completion",
            "create_completion",
        ):
            with self.subTest(endpoint=name):
                calls = (
                    node
                    for node in ast.walk(methods[name])
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                )
                guard_lines = [node.lineno for node in calls if node.func.attr == guard_name]
                self.assertTrue(guard_lines, f"{name} bypasses the runtime cache gate")
                native_lines = [
                    node.lineno
                    for node in ast.walk(methods[name])
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and node.func.attr
                    in ("create_chat_completion", "create_completion", "token_bos", "token_eos")
                ]
                self.assertTrue(native_lines, f"{name}: no native entry found")
                self.assertLess(
                    min(guard_lines),
                    min(native_lines),
                    f"{name}: cache gate must precede native work",
                )

        guard = methods[guard_name]
        calls = [
            node
            for node in ast.walk(guard)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_reject_llama_cache"
        ]
        self.assertEqual(len(calls), 1, "Runtime check must call the fail-closed validator")
        assignments = {
            target.attr
            for node in ast.walk(guard)
            if isinstance(node, ast.Assign)
            and isinstance(node.value, ast.Constant)
            and node.value.value in (None, False)
            for target in node.targets
            if isinstance(target, ast.Attribute)
        }
        self.assertIn("_llm", assignments, "Rejected native object must be detached")
        self.assertIn("_started", assignments, "Rejected model must not remain ready")


if __name__ == "__main__":
    unittest.main()
