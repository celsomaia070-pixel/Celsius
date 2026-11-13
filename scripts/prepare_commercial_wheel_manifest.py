"""Build a complete hash-verified Windows trial manifest, without installing.

Preserves pip's PyPI-source pylock.toml. A separate pinned official GitHub
Vulkan wheel supplements only llama-cpp-python; two locally built pure-Python
wheels retain their exact verified source/wheel provenance.

A complete wheelhouse is NOT production release approval.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from pathlib import Path

import tomllib
from packaging.tags import compatible_tags, cpython_tags, sys_tags
from packaging.utils import canonicalize_name, parse_wheel_filename

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "pylock.toml"
VULKAN_LEDGER = ROOT / "tools" / "windows_vulkan_wheel.json"
SOURCE_BUILTS = frozenset({"odfpy", "openai-whisper"})
OFFICIAL_VULKAN_RELEASE = (
    "https://github.com/abetlen/llama-cpp-python/releases/download/"
    "v0.3.36-vulkan/llama_cpp_python-0.3.36-py3-none-win_amd64.whl"
)
OFFICIAL_VULKAN_SHA256 = "b3d58d70e9fa6216f3d1919bb6141a98eb22eb889e14a44d080dd250e969fab4"
PIP_BOOTSTRAP_VERSION = "26.3"
PIP_BOOTSTRAP_WHEEL = "pip-26.3-py3-none-any.whl"
PIP_BOOTSTRAP_SHA256 = "f3b60b20ffaadd4415ed7957212a38ac63fa4c5fa375bd0f4a797777940fad13"
PIP_BOOTSTRAP_URL = (
    "https://files.pythonhosted.org/packages/"
    "07/25/ee8c38ae72d66b844ce8eb9711ba905dba21ca1a8a0c960057c41cd23337/"
    "pip-26.3-py3-none-any.whl"
)


def sha256(path: Path) -> str:
    hash_value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hash_value.update(block)
    return hash_value.hexdigest()


def checked_wheel(
    wheelhouse: Path, filename: str, package_name: str, version: str, expected: str
) -> dict:
    parsed_name, parsed_version, _, wheel_tags = parse_wheel_filename(filename)
    if canonicalize_name(parsed_name) != canonicalize_name(package_name):
        raise ValueError(f"Pacote inesperado no wheel: {package_name}")
    if str(parsed_version) != version or not set(sys_tags()).intersection(wheel_tags):
        raise ValueError(f"Wheel incompatível com este Python/Windows: {filename}")
    file = wheelhouse / filename
    if not file.is_file() or file.is_symlink():
        raise ValueError(f"Wheel ausente ou não regular: {filename}")
    digest = sha256(file)
    if digest != expected or len(expected) != 64:
        raise ValueError(f"SHA-256 divergente para {filename}")
    return {"wheel": filename, "sha256": digest}


def prepare_pip_bootstrap(root: Path, lab: Path) -> tuple[str, dict]:
    """Validate a pinned, offline installer tool separate from runtime dependencies."""
    bootstrap = json.loads((root / "tools" / "windows_pip_bootstrap.json").read_text("utf-8"))
    if (
        bootstrap.get("name") != "pip"
        or bootstrap.get("version") != PIP_BOOTSTRAP_VERSION
        or bootstrap.get("wheel") != PIP_BOOTSTRAP_WHEEL
        or bootstrap.get("sha256") != PIP_BOOTSTRAP_SHA256
        or bootstrap.get("source_url") != PIP_BOOTSTRAP_URL
        or bootstrap.get("platform") != "win_amd64"
    ):
        raise ValueError("Metadados do bootstrap pip divergentes do hash oficial fixado.")
    checked_wheel(
        lab / "wheelhouse",
        PIP_BOOTSTRAP_WHEEL,
        "pip",
        PIP_BOOTSTRAP_VERSION,
        PIP_BOOTSTRAP_SHA256,
    )
    manifest = (
        "# Bootstrap de pip, separado das 149 bibliotecas de runtime.\n"
        f"pip=={PIP_BOOTSTRAP_VERSION} --hash=sha256:{PIP_BOOTSTRAP_SHA256}\n"
    )
    receipt = {
        "name": "pip",
        "version": PIP_BOOTSTRAP_VERSION,
        "wheel": PIP_BOOTSTRAP_WHEEL,
        "sha256": PIP_BOOTSTRAP_SHA256,
        "source_url": PIP_BOOTSTRAP_URL,
        "runtime_package_count_unchanged": 149,
        "security_audit_complete": False,
    }
    return manifest, receipt


def prepare(root: Path, lab: Path) -> tuple[str, dict]:
    if sys.platform != "win32":
        raise ValueError("Manifesto exclusivo para Windows 64 bits.")
    lock_bytes = (root / "pylock.toml").read_bytes()
    lock = tomllib.loads(lock_bytes.decode("utf-8"))
    requirements = (root / "requirements.in").read_bytes().replace(b"\r\n", b"\n")
    lock_header = "# Celsius requirements.in sha256: " + hashlib.sha256(requirements).hexdigest()
    if lock_bytes.decode("utf-8").splitlines()[0] != lock_header:
        raise ValueError("Lock e requirements.in divergentes.")

    vendor = json.loads((root / "tools" / "windows_vulkan_wheel.json").read_text("utf-8"))
    if (
        vendor.get("name") != "llama-cpp-python"
        or vendor.get("version") != "0.3.36"
        or vendor.get("backend") != "vulkan"
        or vendor.get("platform") != "win_amd64"
        or vendor.get("download_url") != OFFICIAL_VULKAN_RELEASE
        or vendor.get("asset_name") != OFFICIAL_VULKAN_RELEASE.rsplit("/", 1)[-1]
        or vendor.get("sha256") != OFFICIAL_VULKAN_SHA256
    ):
        raise ValueError("Registro Vulkan não corresponde ao lançamento oficial fixado.")
    built_receipt = json.loads((lab / "local-built-provenance.json").read_text("utf-8"))
    if built_receipt.get("excluded") != "llama-cpp-python":
        raise ValueError("Proveniência de builds locais inesperada.")
    built_lookup = {row["package"]: row for row in built_receipt["source_builds"]}
    if set(built_lookup) != SOURCE_BUILTS:
        raise ValueError("Registro de builds locais incompleto ou inesperado.")

    wheelhouse = lab / "wheelhouse"
    sourcehouse = lab / "sourcehouse"
    entries: list[dict] = []
    seen = set()
    for package in lock["packages"]:
        name, version = package["name"], package["version"]
        if name in seen:
            raise ValueError(f"Pacote repetido no lock: {name}")
        seen.add(name)
        if name == "llama-cpp-python":
            if version != vendor["version"]:
                raise ValueError("Versão nativa divergente do lock.")
            if package.get("sdist", {}).get("hashes", {}).get("sha256") != vendor.get(
                "upstream_sdist_sha256"
            ):
                raise ValueError("Hash da fonte nativa divergente do lock.")
            meta = checked_wheel(wheelhouse, vendor["asset_name"], name, version, vendor["sha256"])
            category = "upstream_official_vulkan_asset"
        elif name in SOURCE_BUILTS:
            original = package.get("sdist", {})
            source = sourcehouse / original.get("name", "")
            record = built_lookup[name]
            source_expected = original.get("hashes", {}).get("sha256")
            if not source.is_file() or sha256(source) != source_expected:
                raise ValueError(f"Fonte bloqueada ou adulterada: {name}")
            if (
                record["version"] != version
                or record["verified_source_sha256"] != source_expected
                or record.get("reproducible_binary") is not False
            ):
                raise ValueError(f"Proveniência local divergente: {name}")
            meta = checked_wheel(
                wheelhouse, record["built_wheel"], name, version, record["built_wheel_sha256"]
            )
            category = "locally_built_from_verified_source"
        else:
            candidates = package.get("wheels", [])
            compatible = []
            for wheel in candidates:
                try:
                    info = checked_wheel(
                        wheelhouse,
                        wheel["name"],
                        name,
                        version,
                        wheel.get("hashes", {}).get("sha256", ""),
                    )
                except (ValueError, KeyError):
                    continue
                compatible.append(info)
            if len(compatible) != 1:
                raise ValueError(f"Wheel do lock ausente ou incompatível: {name}")
            meta = compatible[0]
            category = "pypi_locked_wheel"
        entries.append({"name": name, "version": version, "category": category, **meta})

    if len(entries) != 149:
        raise ValueError(f"Contagem inesperada de pacotes: {len(entries)}")
    categories = {
        category: sum(entry["category"] == category for entry in entries)
        for category in {entry["category"] for entry in entries}
    }
    compatibility = {}
    for minor in (11, 12, 14):
        tags = set(cpython_tags((3, minor), platforms=["win_amd64"]))
        tags.update(compatible_tags((3, minor), interpreter=f"cp3{minor}", platforms=["win_amd64"]))
        missing = [
            entry["name"]
            for entry in entries
            if not tags.intersection(parse_wheel_filename(entry["wheel"])[3])
        ]
        compatibility[f"3.{minor}"] = {
            "compatible_wheels": len(entries) - len(missing),
            "missing_wheels": len(missing),
            "missing_packages": missing,
        }
    manifest = (
        "\n".join(
            [
                "# Windows/Python 3.14, full isolated trial, 149 packages with SHA-256.",
                "# 146 PyPI wheels, 1 official Vulkan wheel, 2 local pure-Python builds.",
                "# Local source-built binary reproducibility is not independently established.",
                *[
                    f"{entry['name']}=={entry['version']} --hash=sha256:{entry['sha256']}"
                    for entry in entries
                ],
            ]
        )
        + "\n"
    )
    receipt = {
        "status": "wheels_verified_for_isolated_trial",
        "python": platform.python_version(),
        "os": f"{sys.platform}/{platform.machine()}",
        "lock_sha256": hashlib.sha256(lock_bytes).hexdigest(),
        "package_count": len(entries),
        "categories": categories,
        "python_compatibility": compatibility,
        "vulkan_release_url": vendor["release_url"],
        "vulkan_asset_url": vendor["download_url"],
        "vulkan_sha256": vendor["sha256"],
        "production_release_approved": False,
        "cross_platform_compatibility_verified": False,
        "reproducible_source_builds_verified": False,
        "entries": entries,
    }
    return manifest, receipt


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--lab", type=Path, required=True)
    args = parser.parse_args()
    manifest, receipt = prepare(args.root, args.lab)
    bootstrap, bootstrap_receipt = prepare_pip_bootstrap(args.root, args.lab)
    receipt["installer_bootstrap"] = bootstrap_receipt
    for filename, content in (
        ("locked-149-wheels.txt", manifest),
        ("bootstrap-pip-hashed.txt", bootstrap),
        ("full-wheel-provenance.json", json.dumps(receipt, ensure_ascii=False, indent=2) + "\n"),
    ):
        target = args.lab / filename
        tmp = target.with_suffix(target.suffix + ".pending")
        if tmp.exists():
            raise ValueError("Arquivo temporário pré-existente; verifique o laboratório.")
        with tmp.open("w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        tmp.replace(target)
    print("FULL_WHEELHOUSE_VERIFIED", receipt["package_count"], receipt["categories"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
