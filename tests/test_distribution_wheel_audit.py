"""Reproducible, read-only wheelhouse audit with synthetic package records."""

import hashlib
from pathlib import Path

from scripts.audit_distribution_wheels import audit, hashed_wheel_requirements


def _synthetic_lock(path: Path, checksum: str):
    path.write_text(
        'lock-version = "1.0"\n'
        "[[packages]]\n"
        'name = "sample-package"\n'
        'version = "1.0.0"\n'
        "[[packages.wheels]]\n"
        'name = "sample_package-1.0.0-py3-none-any.whl"\n'
        'url = "https://files.pythonhosted.org/synthetic/sample.whl"\n'
        f'hashes = {{sha256 = "{checksum}"}}\n'
        "[[packages]]\n"
        'name = "source-package"\n'
        'version = "1.0.0"\n'
        "[packages.sdist]\n"
        'name = "source-package-1.0.0.tar.gz"\n'
        'url = "https://files.pythonhosted.org/synthetic/source.tar.gz"\n',
        encoding="utf-8",
    )


def test_wheel_audit_requires_hashes_and_blocks_sources(tmp_path):
    wheels = tmp_path / "wheelhouse"
    wheels.mkdir()
    file = wheels / "sample_package-1.0.0-py3-none-any.whl"
    file.write_bytes(b"synthetic wheel content")
    expected = hashlib.sha256(file.read_bytes()).hexdigest()
    lock = tmp_path / "pylock.toml"
    _synthetic_lock(lock, expected)
    report = audit(lock, wheels)
    assert report["package_count"] == 2
    assert report["counts"] == {
        "verified": 1,
        "source_only_or_no_compatible_wheel": 1,
    }
    assert report["ready_for_offline_installation"] is False
    assert report["packages"][1]["source_archive"] is True
    requirements = hashed_wheel_requirements(report)
    assert f"sample-package==1.0.0 --hash=sha256:{expected}" in requirements
    assert "source-package==1.0.0" not in requirements
    assert "Partial wheel-only" in requirements

    file.write_bytes(b"changed")
    invalid = audit(lock, wheels)
    assert invalid["counts"]["hash_mismatch"] == 1
    file.unlink()
    absent = audit(lock, wheels)
    assert absent["counts"]["missing_wheel"] == 1


def test_wheel_audit_rejects_incorrect_locked_hash(tmp_path):
    wheels = tmp_path / "wheelhouse"
    wheels.mkdir()
    file = wheels / "sample_package-1.0.0-py3-none-any.whl"
    file.write_bytes(b"unchanged")
    lock = tmp_path / "pylock.toml"
    _synthetic_lock(lock, "0" * 64)
    result = audit(lock, wheels)
    assert result["counts"]["hash_mismatch"] == 1
    assert result["ready_for_offline_installation"] is False
