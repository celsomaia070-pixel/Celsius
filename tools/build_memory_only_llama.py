"""Build a traceable GGUF wheel retaining native binaries and removing disk cache code."""

from __future__ import annotations

import argparse
import ast
import base64
import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json

UPSTREAM_VERSION = "0.3.35"
VERSION = UPSTREAM_VERSION + "+celsius.nocache.1"
POLICY = "celsius-memory-only-v1"
_DISABLED_CLASS = '''class LlamaDiskCache:
    """Disk serialization is unavailable in the Celsius inference runtime."""

    def __init__(self, *args, **kwargs):
        raise RuntimeError("Disk cache is disabled in the Celsius memory-only runtime")
'''


def patch_cache_source(source: str) -> str:
    tree = ast.parse(source)
    imports = [
        node
        for node in tree.body
        if isinstance(node, ast.Import) and any(item.name == "diskcache" for item in node.names)
    ]
    classes = [
        node
        for node in tree.body
        if isinstance(node, ast.ClassDef) and node.name == "LlamaDiskCache"
    ]
    if len(imports) != 1 or len(classes) != 1 or len(imports[0].names) != 1:
        raise ValueError("Unrecognized upstream cache implementation")
    lines = source.splitlines(keepends=True)
    for node, replacement in sorted(
        [(imports[0], ""), (classes[0], _DISABLED_CLASS)],
        key=lambda item: item[0].lineno,
        reverse=True,
    ):
        lines[node.lineno - 1 : node.end_lineno] = [replacement]
    result = "".join(lines)
    updated = ast.parse(result)
    expected = [ast.dump(node) for node in tree.body if node not in (imports[0], classes[0])]
    preserved = [
        ast.dump(node)
        for node in updated.body
        if not isinstance(node, ast.ClassDef) or node.name != "LlamaDiskCache"
    ]
    if expected != preserved:
        raise ValueError("The RAM cache or another upstream statement changed")
    return result


def build(payload: dict[str, bytes], output: Path) -> tuple[Path, dict]:
    metadata_names = [name for name in payload if name.endswith(".dist-info/METADATA")]
    if len(metadata_names) != 1:
        raise ValueError("Expected exactly one distribution")
    old_metadata = metadata_names[0]
    old_dist = old_metadata.rsplit("/", 1)[0]
    description = payload[old_metadata].decode("utf-8").replace("\r\n", "\n")
    if re.search(r"^Version: (.+)$", description, re.M).group(1).strip() != UPSTREAM_VERSION:
        raise ValueError("Binding version has not been reviewed for the memory-only patch")
    source = payload["llama_cpp/llama_cache.py"].decode("utf-8")
    patched = patch_cache_source(source).encode("utf-8")
    if not re.search(r"^Requires-Dist: diskcache", description, re.M):
        raise ValueError("Expected the upstream diskcache requirement")
    description = re.sub(r"^Requires-Dist: diskcache[^\n]*\n", "", description, flags=re.M)
    description = description.replace(
        "Version: " + UPSTREAM_VERSION + "\n", "Version: " + VERSION + "\n", 1
    )
    new_dist = "llama_cpp_python-" + VERSION + ".dist-info"
    result = {}
    original_hashes = {}
    for name, body in payload.items():
        if Path(name).is_absolute() or ".." in name.split("/") or "\\" in name or ":" in name:
            raise ValueError("Invalid path in native binding payload")
        if "__pycache__" in name or name.endswith(".pyc"):
            continue
        if name.startswith(old_dist + "/") and name.rsplit("/", 1)[-1] in {
            "RECORD",
            "INSTALLER",
            "REQUESTED",
            "direct_url.json",
        }:
            continue
        if not name.startswith(("llama_cpp/", "bin/", "include/", "lib/", old_dist + "/")):
            raise ValueError("Unexpected path in native binding wheel")
        original_hashes[name] = hashlib.sha256(body).hexdigest()
        target = new_dist + name[len(old_dist) :] if name.startswith(old_dist + "/") else name
        result[target] = body
    result["llama_cpp/llama_cache.py"] = patched
    result[new_dist + "/METADATA"] = description.encode("utf-8")
    wheel_metadata = result[new_dist + "/WHEEL"].decode("utf-8")
    tags = re.findall(r"^Tag: (.+)$", wheel_metadata, re.M)
    if len(tags) != 1 or not re.fullmatch(
        r"[A-Za-z0-9_.]+-[A-Za-z0-9_.]+-[A-Za-z0-9_.]+", tags[0].strip()
    ):
        raise ValueError("One platform ABI tag is required")
    receipt = {
        "policy": POLICY,
        "version": VERSION,
        "upstream_version": UPSTREAM_VERSION,
        "upstream_file_sha256": original_hashes,
        "payload_sha256": {name: hashlib.sha256(body).hexdigest() for name, body in result.items()},
        "native_binaries_changed": False,
    }
    for name, body in result.items():
        if (
            name.endswith((".dll", ".so", ".dylib"))
            and hashlib.sha256(body).hexdigest() != original_hashes[name]
        ):
            raise ValueError("Native binary changed")
    result["llama_cpp/_celsius_runtime.json"] = json.dumps(
        receipt, sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    rows = []
    for name, body in sorted(result.items()):
        digest = (
            base64.urlsafe_b64encode(hashlib.sha256(body).digest()).rstrip(b"=").decode("ascii")
        )
        rows.append((name, "sha256=" + digest, len(body)))
    record_name = new_dist + "/RECORD"
    rows.append((record_name, "", ""))
    stream = io.StringIO(newline="")
    csv.writer(stream).writerows(rows)
    result[record_name] = stream.getvalue().encode("utf-8")
    destination = output / f"llama_cpp_python-{VERSION}-{tags[0].strip()}.whl"
    if destination.exists():
        raise FileExistsError(destination)
    with zipfile.ZipFile(destination, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, body in sorted(result.items()):
            entry = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, body)
    receipt["wheel_sha256"] = hashlib.sha256(destination.read_bytes()).hexdigest()
    return destination, receipt


def verify_distribution(dist) -> dict:
    if str(dist.version) != VERSION:
        raise ValueError("Unsupported local inference distribution")
    path = Path(dist.locate_file("llama_cpp/_celsius_runtime.json"))
    record = json.loads(path.read_text(encoding="utf-8"))
    if record.get("policy") != POLICY or record.get("version") != VERSION:
        raise ValueError("Missing memory-only runtime provenance")
    files = record.get("payload_sha256")
    if not files or not {"llama_cpp/llama_cache.py", "llama_cpp/llama.py"} <= files.keys():
        raise ValueError("Incomplete memory-only runtime provenance")
    for name, digest in files.items():
        if ".." in Path(name).parts or Path(name).is_absolute():
            raise ValueError("Invalid runtime provenance path")
        target = Path(dist.locate_file(name))
        if hashlib.sha256(target.read_bytes()).hexdigest() != digest:
            raise ValueError("Inference runtime payload changed: " + name)
    cache = Path(dist.locate_file("llama_cpp/llama_cache.py")).read_text(encoding="utf-8")
    if any(
        isinstance(node, ast.Import) and any(alias.name == "diskcache" for alias in node.names)
        for node in ast.walk(ast.parse(cache))
    ):
        raise ValueError("Disk serialization remains importable through the binding")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--installed", action="store_true")
    source.add_argument("--source-wheel", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    output = validate_managed_path((ROOT / args.output_dir).resolve(), data_root=ROOT)
    if not any(
        output.is_relative_to(ROOT / name) and output != ROOT / name for name in ("output", ".tmp")
    ):
        parser.error("Use a new lab output below output/ or .tmp/")
    output.mkdir(parents=True, exist_ok=False)
    if args.installed:
        dist = metadata.distribution("llama-cpp-python")
        payload = {
            str(name).replace("\\", "/"): Path(dist.locate_file(name)).read_bytes()
            for name in dist.files
            if str(name).replace("\\", "/").startswith(
                ("llama_cpp/", "bin/", "include/", "lib/", "llama_cpp_python-")
            )
        }
    else:
        wheel = validate_managed_path((ROOT / args.source_wheel).resolve(), data_root=ROOT)
        with zipfile.ZipFile(wheel) as archive:
            payload = {
                name: archive.read(name) for name in archive.namelist() if not name.endswith("/")
            }
    path, receipt = build(payload, output)
    atomic_write_json(output / "build_provenance.json", receipt)
    print(
        json.dumps({"wheel": str(path), "sha256": receipt["wheel_sha256"], "policy": POLICY}),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
