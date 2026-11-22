"""Run local ML regressions from a disposable source snapshot, never live data."""

from __future__ import annotations

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path

SOURCE_DIRS = (
    "core",
    "ai",
    "workers",
    "ui",
    "processors",
    "integrations",
    "evals",
    "scripts",
    "tools",
    "tests",
    "docs",
    "installer",
    "logo",
    ".github",
)
ROOT_FILES = {
    "pyproject.toml",
    "pytest.ini",
    "setup.cfg",
    "setup.py",
    "README.md",
    "AGENTS.md",
    "requirements.txt",
    "requirements-dev.in",
    "requirements-web.in",
    "requirements.in",
}


def _ignored(directory, names):
    rejected = []
    for name in names:
        path = Path(directory) / name
        if (
            name
            in {
                ".git",
                ".venv",
                "__pycache__",
                ".tmp",
                ".pytest_cache",
                ".mypy_cache",
                ".ruff_cache",
            }
            or name.startswith(".env")
            or ".gguf" in name.lower()
            or path.suffix.lower()
            in {
                ".pem",
                ".key",
                ".db",
                ".sqlite",
                ".sqlite3",
                ".db-wal",
                ".db-shm",
                ".sqlite3-wal",
                ".sqlite3-shm",
                ".pyc",
            }
            or path.is_symlink()
            or getattr(path, "is_junction", lambda: False)()
        ):
            rejected.append(name)
    return rejected


def _run_git(repo: Path, *args: str):
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def git_metadata(repo: Path) -> dict:
    status = _run_git(repo, "status", "--porcelain")
    return {
        "git_head": _run_git(repo, "rev-parse", "HEAD"),
        "git_branch": _run_git(repo, "rev-parse", "--abbrev-ref", "HEAD"),
        "git_dirty": None if status is None else bool(status),
    }


def environment_metadata() -> dict:
    try:
        pytest_version = version("pytest")
    except PackageNotFoundError:
        pytest_version = None
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "pytest_version": pytest_version,
    }


def parse_collection_counts(log_text: str) -> dict:
    match = re.search(
        r"collected (\d+) items(?: / (\d+) deselected)?(?: / (\d+) selected)?",
        log_text,
    )
    if not match:
        return {"available": False}
    collected = int(match.group(1))
    deselected = int(match.group(2) or 0)
    selected = int(match.group(3) or collected - deselected)
    return {
        "available": True,
        "collected": collected,
        "deselected": deselected,
        "selected": selected,
    }


def summarize_junit(path: Path) -> dict:
    if not path.is_file():
        return {"available": False}
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError:
        return {"available": False}
    cases = list(root.iter("testcase"))
    failed = []
    errored = []
    skipped = []
    duration = 0.0
    for case in cases:
        classname = case.get("classname") or ""
        name = case.get("name") or ""
        node = f"{classname}::{name}" if classname else name
        duration += float(case.get("time") or 0)
        failure = case.find("failure")
        error = case.find("error")
        if failure is not None:
            message = failure.get("message") or (failure.text or "").strip()
            failed.append({"node": node, "message": message[:500]})
        elif error is not None:
            message = error.get("message") or (error.text or "").strip()
            errored.append({"node": node, "message": message[:500]})
        skip = case.find("skipped")
        if skip is not None:
            message = skip.get("message") or (skip.text or "").strip()
            skipped.append({"node": node, "message": message[:500]})
    return {
        "available": True,
        "total": len(cases),
        "passed": len(cases) - len(failed) - len(errored) - len(skipped),
        "failures": len(failed),
        "errors": len(errored),
        "skipped": len(skipped),
        "duration_seconds": round(duration, 3),
        "failed_nodes": failed,
        "error_nodes": errored,
        "skipped_nodes": skipped,
    }


def build_snapshot(repo: Path, destination: Path):
    from core.file_security import validate_managed_path

    destination = validate_managed_path(destination, data_root=repo / ".tmp")
    destination.mkdir(parents=True, exist_ok=False)
    for name in SOURCE_DIRS:
        source = repo / name
        if source.is_dir() and name not in _ignored(repo, [name]):
            shutil.copytree(source, destination / name, ignore=_ignored)
    for source in repo.iterdir():
        if (
            source.is_file()
            and (source.name in ROOT_FILES or source.suffix == ".py")
            and source.name not in _ignored(repo, [source.name])
        ):
            shutil.copy2(source, destination / source.name)
    # Only static UI assets, never weights, recordings, private manifests or keys.
    resources = repo / "resources"
    if resources.is_dir() and "resources" not in _ignored(repo, ["resources"]):
        for source in resources.rglob("*"):
            if (
                source.is_file()
                and source.suffix.lower() in {".ico", ".png", ".svg", ".ttf", ".otf"}
                and not source.is_symlink()
            ):
                relative = source.relative_to(resources)
                if any(
                    part in _ignored(resources.joinpath(*relative.parts[:i]), [part])
                    for i, part in enumerate(relative.parts)
                ):
                    continue
                target = destination / "resources" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
    return {
        str(p.relative_to(destination)).replace("\\", "/"): hashlib.sha256(
            p.read_bytes()
        ).hexdigest()
        for p in destination.rglob("*")
        if p.is_file()
    }


def regression_environment(source: Path):
    env = {key: value for key, value in os.environ.items() if not key.startswith("CELSIUS_")}
    for key in ("PYTEST_ADDOPTS", "PYTEST_CURRENT_TEST"):
        env.pop(key, None)
    env.update(
        {
            "PYTHONPATH": str(source),
            "GIT_CEILING_DIRECTORIES": str(source.resolve().parent),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUNBUFFERED": "1",
            "QT_QPA_PLATFORM": "offscreen",
            "HF_HUB_OFFLINE": "1",
            "TRANSFORMERS_OFFLINE": "1",
            "OMP_NUM_THREADS": "2",
            "MKL_NUM_THREADS": "2",
            "CELSIUS_BASE_DIR": str(source / "frozen-data"),
            "CELSIUS_PREFERENCES_FILE": str(source / "data/celsius_settings.json"),
            "CELSIUS_CUSTOMER_PROFILE_FILE": str(source / "data/customer_profile.json"),
            "CELSIUS_MEMORIAS_FILE": str(source / "data/memorias.json"),
            "CELSIUS_AGENT__EXPLICIT_MODULE_ACCESS": "false",
            "CELSIUS_DECISION__ENABLED": "false",
            "CELSIUS_TELEMETRY_ENABLED": "false",
        }
    )
    return env


def validate_node(source: Path, node: str) -> str:
    from core.file_security import validate_managed_path

    if not isinstance(node, str) or not node or len(node) > 1024:
        raise ValueError("Bounded test identifier required.")
    filename = node.split("::", 1)[0]
    path = validate_managed_path(source / filename, data_root=source / "tests")
    if path.suffix != ".py" or not path.is_file():
        raise ValueError("Existing Python test file required.")
    return node


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--workdir", type=Path)
    parser.add_argument(
        "--node", action="append", default=[], help="Test file or node under tests/."
    )
    parser.add_argument(
        "--maxfail",
        type=int,
        default=1,
        help="Stop after N failures; 0 records every failure.",
    )
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    if args.maxfail < 0:
        raise ValueError("--maxfail must be zero or positive.")
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    started = time.monotonic()
    started_at = datetime.now(timezone.utc).isoformat()
    repo = Path(__file__).resolve().parents[1]
    work = validate_managed_path(
        repo / (args.workdir or Path(".tmp/ml0-regressions") / uuid.uuid4().hex),
        data_root=repo / ".tmp",
    )
    source = work / "source"
    fingerprints = build_snapshot(repo, source)
    if len(args.node) > 100:
        raise ValueError("At most 100 selected nodes are allowed.")
    nodes = [validate_node(source, node) for node in args.node]
    manifest = hashlib.sha256(
        "\n".join(f"{name}:{digest}" for name, digest in sorted(fingerprints.items())).encode(
            "utf-8"
        )
    ).hexdigest()
    report = {
        "stage": "ML.0-regression",
        "state": "running",
        "started_at": started_at,
        "git": git_metadata(repo),
        "environment": environment_metadata(),
        "source_sha256": fingerprints,
        "snapshot_file_count": len(fingerprints),
        "snapshot_manifest_sha256": manifest,
        "private_config_databases_models_copied": False,
        "selected_markers": "not slow and not integration and not real_model",
        "maxfail": args.maxfail,
        "hosted_ci_approved": False,
        "global_plan_complete": False,
        "selected_nodes": nodes,
    }
    atomic_write_json(work / "receipt.json", report)
    with (work / "pytest.log").open("w", encoding="utf-8") as log:
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-m",
                report["selected_markers"],
                "--disable-warnings",
                f"--maxfail={args.maxfail}",
                f"--junitxml={work / 'tests.xml'}",
                *nodes,
            ],
            cwd=source,
            env=regression_environment(source),
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS if sys.platform == "win32" else 0,
        )
    log_text = (work / "pytest.log").read_text(encoding="utf-8", errors="replace")
    report.update(
        state="completed" if result.returncode == 0 else "failed_or_native_abort",
        exit_code=result.returncode,
        finished_at=datetime.now(timezone.utc).isoformat(),
        duration_seconds=round(time.monotonic() - started, 3),
        collection=parse_collection_counts(log_text),
        tests=summarize_junit(work / "tests.xml"),
    )
    atomic_write_json(work / "receipt.json", report)
    print({"state": report["state"], "exit_code": result.returncode, "workdir": str(work)})
    return 0 if result.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
