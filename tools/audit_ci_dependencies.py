"""Build a strict, pinned third-party dependency audit input for GitHub CI.

The CPU PyTorch wheel is tagged +cpu, which isn't a published PyPI release
identifier for the advisory endpoint. Audit its *public upstream version*
without exempting torch or any other third-party distribution.

No dependency installs, model downloads, network calls or app-data reads.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from importlib import metadata
from pathlib import Path

from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10 in the CI test matrix
    import tomli as tomllib


def public_audit_version(name: str, installed: str) -> str:
    canonical = canonicalize_name(name)
    try:
        parsed = Version(installed)
    except InvalidVersion as exc:
        raise ValueError("Invalid installed distribution version") from exc
    if parsed.local is None:
        return str(parsed)
    if canonical == "torch" and parsed.local == "cpu":
        return parsed.public
    raise ValueError(f"Local build {canonical} cannot be mapped to a public audited version")


def pinned_inventory(distributions, *, project_name: str) -> tuple[list[str], dict]:
    own_name = canonicalize_name(project_name)
    pinned: dict[str, str] = {}
    torch_normalized = False
    skipped_self = 0
    for dist in distributions:
        label = str(dist.metadata.get("Name") or "").strip()
        if not label or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", label):
            raise ValueError("Distribution without a valid name")
        name = canonicalize_name(label)
        if name == own_name:
            skipped_self += 1
            continue
        installed = str(dist.version)
        audited = public_audit_version(name, installed)
        if name in pinned and pinned[name] != audited:
            raise ValueError(f"Conflicting installed distributions: {name}")
        pinned[name] = audited
        torch_normalized = torch_normalized or (name == "torch" and installed != audited)
    if len(pinned) < 1:
        raise ValueError("Refusing an empty third-party dependency audit")
    if "torch" not in pinned:
        raise ValueError("PyTorch is missing from the runtime dependency audit")
    lines = [f"{name}=={version}" for name, version in sorted(pinned.items())]
    return lines, {
        "third_party_distributions": len(pinned),
        "excluded_only_local_project": own_name,
        "local_project_distributions_excluded": skipped_self,
        "torch_cpu_tag_normalized": torch_normalized,
        "audited_torch_public_version": pinned["torch"],
        "other_local_builds": "rejected",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    runner_tmp = Path(os.environ.get("RUNNER_TEMP") or Path(__file__).resolve().parents[1] / ".tmp")
    try:
        output.relative_to(runner_tmp.resolve())
    except ValueError:
        parser.error("Audit inventory output must be inside RUNNER_TEMP or local .tmp")
    if output.suffix != ".txt" or output.exists():
        parser.error("Output must be a new .txt file")
    root = Path(__file__).resolve().parents[1]
    settings = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project_name = settings["project"]["name"]
    lines, details = pinned_inventory(metadata.distributions(), project_name=project_name)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print(json.dumps(details, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
