"""Audit the actual release venv WITHOUT exemptions, after native provenance gate.

The generic dependency lock is audited separately; it still includes the public
upstream diskcache dependency. This runtime check verifies the installed bytes.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.verify_native_release import verify_release_native


def main() -> int:
    try:
        verify_release_native()
        packages: dict[str, str] = {}
        for distribution in metadata.distributions():
            name = distribution.metadata.get("Name", "").casefold().replace("_", "-")
            if not name or name in {"celsius", "llama-cpp-python"}:
                continue
            if name in packages and packages[name] != distribution.version:
                raise RuntimeError(f"Ambiguous installed package version: {name}")
            packages[name] = distribution.version
        with tempfile.TemporaryDirectory(prefix="celsius-release-audit-") as folder:
            manifest = Path(folder) / "requirements.txt"
            manifest.write_text(
                "".join(f"{name}=={version}\n" for name, version in sorted(packages.items())),
                encoding="utf-8",
            )
            command = [
                sys.executable, "-m", "pip_audit", "-r", str(manifest),
                "--no-deps", "--disable-pip", "--strict", "--progress-spinner", "off",
            ]
            print(f"Auditing {len(packages)} public distributions; no vulnerabilities ignored.", flush=True)
            result = subprocess.run(command, check=False, timeout=180)
            return result.returncode
    except (OSError, RuntimeError, metadata.PackageNotFoundError, subprocess.TimeoutExpired) as exc:
        print(f"Release environment audit FAILED: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
