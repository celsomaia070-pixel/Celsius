"""Audit the reproducibility of the commercial locked Windows distribution.

Read-only by default. Optionally creates a hash-pinned wheel-only manifest;
it never installs, downloads, starts Celsius or accesses business data.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from pathlib import Path

import tomllib
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "pylock.toml"


def _file_sha256(file: Path) -> str:
    hasher = hashlib.sha256()
    with file.open("rb") as reader:
        for block in iter(lambda: reader.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def audit(lock: Path, wheelhouse: Path) -> dict:
    document = tomllib.loads(lock.read_text(encoding="utf-8"))
    compatible = set(sys_tags())
    packages = document["packages"]
    rows = []
    for entry in packages:
        name = entry["name"]
        version = entry["version"]
        selection = None
        for item in entry.get("wheels", []):
            try:
                parsed_name, parsed_version, _, wheel_tags = parse_wheel_filename(item["name"])
            except ValueError:
                continue
            if parsed_name.replace("_", "-") != name or str(parsed_version) != version:
                continue
            if not compatible.intersection(wheel_tags):
                continue
            expected = item.get("hashes", {}).get("sha256", "")
            if len(expected) != 64:
                continue
            selection = (item["name"], expected)
            break
        if selection is None:
            rows.append(
                {
                    "name": name,
                    "version": version,
                    "status": "source_only_or_no_compatible_wheel",
                    "source_archive": bool(entry.get("sdist")),
                }
            )
            continue
        filename, expected = selection
        file = wheelhouse / filename
        if not file.is_file():
            status = "missing_wheel"
        elif _file_sha256(file) == expected:
            status = "verified"
        else:
            status = "hash_mismatch"
        rows.append(
            {
                "name": name,
                "version": version,
                "status": status,
                "wheel": filename,
                "sha256": expected,
            }
        )
    counts = {
        key: sum(row["status"] == key for row in rows) for key in {item["status"] for item in rows}
    }
    unsafe = [row for row in rows if row["status"] != "verified"]
    return {
        "ready_for_offline_installation": not unsafe,
        "python": platform.python_version(),
        "platform": f"{sys.platform}/{platform.machine()}",
        "package_count": len(packages),
        "counts": counts,
        "packages": rows,
        "notes": [
            "Wheels are checked for the running Python/OS architecture only.",
            "Source-only llama-cpp-python requires a separately validated Vulkan build.",
            "Verified wheels do not establish a release-ready installation or working GPU.",
        ],
    }


def hashed_wheel_requirements(report: dict) -> str:
    lines = [
        "# Partial wheel-only requirements, hash-pinned from pylock.toml.",
        "# Does NOT include source-only dependencies or validate native GPU support.",
        "# Download only into an isolated wheelhouse with --require-hashes.",
    ]
    for item in report["packages"]:
        if "wheel" not in item:
            continue
        lines.append(f"{item['name']}=={item['version']} --hash=sha256:{item['sha256']}")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=LOCK)
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--pinned-wheels", type=Path)
    args = parser.parse_args()
    report = audit(args.lock, args.wheelhouse)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    if args.pinned_wheels:
        args.pinned_wheels.parent.mkdir(parents=True, exist_ok=True)
        args.pinned_wheels.write_text(
            hashed_wheel_requirements(report),
            encoding="utf-8",
        )
    print(
        "WHEEL_AUDIT",
        f"packages={report['package_count']}",
        *(f"{key}={value}" for key, value in sorted(report["counts"].items())),
        f"ready={report['ready_for_offline_installation']}",
    )
    for row in report["packages"]:
        if row["status"] in {"source_only_or_no_compatible_wheel", "hash_mismatch"}:
            print("BLOCKER", row["name"], row["version"], row["status"])
    return 0 if report["ready_for_offline_installation"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
