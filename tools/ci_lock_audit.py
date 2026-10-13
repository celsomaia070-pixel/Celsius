"""Export every pinned PEP 751 package to pip-audit without installing ML binaries.

The lock is platform-specific; the vulnerability inventory covers its entire
recorded package set, including optional model, speech, GPU, and UI packages.
"""

from __future__ import annotations

import os
from pathlib import Path

import tomllib

ROOT = Path(__file__).resolve().parents[1]


def locked_requirements(lock: dict) -> str:
    lines = []
    for package in lock.get("packages", []):
        name = package.get("name")
        version = package.get("version")
        if not isinstance(name, str) or not isinstance(version, str) or not name or not version:
            raise ValueError("Invalid pinned package in pylock.toml")
        lines.append(f"{name}=={version}")
    if not lines:
        raise ValueError("pylock.toml has no pinned packages")
    return "\n".join(lines) + "\n"


def main() -> None:
    with (ROOT / "pylock.toml").open("rb") as handle:
        lock = tomllib.load(handle)
    output = Path(os.environ.get("RUNNER_TEMP", str(ROOT))) / "celsius-audit-lock.txt"
    output.write_text(locked_requirements(lock), encoding="utf-8")
    print(f"Audit manifest ready: {len(lock['packages'])} pinned dependencies")


if __name__ == "__main__":
    main()
