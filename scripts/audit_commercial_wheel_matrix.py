"""Report which locked Windows wheels are present for each Python version.

Read-only filename/tag audit. Does NOT verify hashes, dependencies,
installation, GPU, or production suitability.
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

import tomllib
from packaging.tags import compatible_tags, cpython_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]


def target_tags(version: str) -> set:
    parts = version.split(".")
    if len(parts) != 2 or parts[0] != "3" or not parts[1].isdigit():
        raise ValueError("Versao alvo deve ser 3.11, 3.12, 3.14 etc.")
    minor = int(parts[1])
    if minor < 11:
        raise ValueError("Este projeto requer Python 3.11 ou superior.")
    abi = f"cp3{minor}"
    tags = set(cpython_tags(python_version=(3, minor), abis=[abi], platforms=["win_amd64"]))
    tags.update(
        compatible_tags(python_version=(3, minor), interpreter=abi, platforms=["win_amd64"])
    )
    return tags


def assess(packages: list[dict], wheelhouse: Path, versions: list[str]) -> dict:
    if not wheelhouse.is_dir():
        raise FileNotFoundError(f"Wheelhouse ausente: {wheelhouse}")
    wheels = defaultdict(list)
    for path in wheelhouse.glob("*.whl"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            name, version, _, tags = parse_wheel_filename(path.name)
        except ValueError:
            continue
        wheels[(canonicalize_name(name), str(version))].append(tags)
    if len({canonicalize_name(p["name"]) for p in packages}) != len(packages):
        raise ValueError("Pacotes repetidos no lock.")
    results = {}
    for version in versions:
        supported = target_tags(version)
        missing = []
        for package in packages:
            alternatives = wheels.get(
                (canonicalize_name(package["name"]), str(package["version"])), []
            )
            if not any(tags & supported for tags in alternatives):
                missing.append(package["name"])
        results[version] = {
            "compatible_wheel_count": len(packages) - len(missing),
            "missing_count": len(missing),
            "missing_packages": missing,
            "complete_by_filename_and_tags": not missing,
        }
    return {
        "platform": "win_amd64",
        "lock_package_count": len(packages),
        "validation": "filenames_and_tags_only; no hashes or installation verification",
        "python_versions": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=ROOT / "pylock.toml")
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--versions", nargs="+", default=["3.11", "3.12", "3.14"])
    parser.add_argument("--output", type=Path)
    parser.add_argument("--fail-on-missing", action="store_true")
    args = parser.parse_args()
    packages = tomllib.loads(args.lock.read_text("utf-8"))["packages"]
    result = assess(packages, args.wheelhouse, args.versions)
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    print(rendered, end="")
    return int(
        args.fail_on_missing
        and any(item["missing_count"] for item in result["python_versions"].values())
    )


if __name__ == "__main__":
    raise SystemExit(main())
