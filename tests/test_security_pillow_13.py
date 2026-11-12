"""Guard the security-related Pillow and Python compatibility contract."""

from pathlib import Path
import tomllib

from packaging.specifiers import SpecifierSet

ROOT = Path(__file__).resolve().parents[1]


def test_pillow_patch_floor_and_python_minimum_are_coherent():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["requires-python"] == ">=3.11"
    supported = SpecifierSet(project["project"]["requires-python"])
    assert "3.10" not in supported
    assert "3.11" in supported
    for name in ("documents", "all"):
        assert "Pillow>=13.0,<14.0" in project["project"]["optional-dependencies"][name]

    lock = tomllib.loads((ROOT / "pylock.toml").read_text(encoding="utf-8"))
    pillow = [p for p in lock["packages"] if p["name"] == "pillow"]
    assert len(pillow) == 1
    assert pillow[0]["version"] == "13.0.0"
    assert pillow[0]["wheels"]
    assert all(len(w["hashes"]["sha256"]) == 64 for w in pillow[0]["wheels"])


def test_ci_and_windows_installer_do_not_advertise_unsupported_python():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert 'python-version: ["3.11", "3.12", "3.14"]' in ci
    assert 'python-version: ["3.10"' not in ci

    setup = (ROOT / "scripts/setup-windows.ps1").read_text(encoding="utf-8")
    assert "sys.version_info < (3,11)" in setup
    assert "sys.version_info < (3,10)" not in setup


def test_pytest_asyncio_versions_are_compatible_with_ci_pytest():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for group in ("dev", "test"):
        declared = project["project"]["optional-dependencies"][group]
        assert "pytest>=9.0.3,<10.0" in declared
        assert "pytest-asyncio>=1.5,<2.0" in declared
        assert "pytest-asyncio>=0.23,<1.0" not in declared
    config = project["tool"]["pytest"]["ini_options"]
    assert config["asyncio_mode"] == "auto"
    assert config["asyncio_default_fixture_loop_scope"] == "function"
