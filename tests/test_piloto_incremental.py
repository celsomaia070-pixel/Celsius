"""Checks for a persistent, synthetic-only local pilot profile."""

from pathlib import Path

import pytest

from scripts.iniciar_piloto_incremental import main, profile_path


def test_explicit_module_access_switch_is_restricted_to_qa_profiles():
    with pytest.raises(SystemExit) as exc:
        main(["--profile", "piloto-001", "--qa-explicit-access", "--smoke"])
    assert exc.value.code == 2


@pytest.mark.parametrize(
    "name",
    ("", "..", "../data", "C:/data", "a", "x" * 33, "piloto.001", "PILOTO", "piloto/02"),
)
def test_pilot_rejects_unsafe_profile_names(tmp_path: Path, name: str):
    with pytest.raises(ValueError, match="Perfil"):
        profile_path(name, root=tmp_path)
    assert not (tmp_path / "data").exists()


def test_pilot_profile_is_persistent_but_never_uses_project_data(tmp_path: Path):
    original_data = tmp_path / "data"
    original_data.mkdir()
    sentinel = original_data / "preserve.json"
    sentinel.write_text('{"real": true}', encoding="utf-8")

    pilot = profile_path("piloto-001", root=tmp_path)
    marker = pilot / "persist.txt"
    marker.write_text("agendamento ficticio", encoding="utf-8")

    assert profile_path("piloto-001", root=tmp_path) == pilot
    assert marker.read_text(encoding="utf-8") == "agendamento ficticio"
    assert sentinel.read_text(encoding="utf-8") == '{"real": true}'
    assert pilot.parent == tmp_path / ".tmp" / "implantacao-incremental"


def test_pilot_rejects_linked_profile(tmp_path: Path):
    base = tmp_path / ".tmp" / "implantacao-incremental"
    base.mkdir(parents=True)
    outside = tmp_path / "data"
    outside.mkdir()
    link = base / "piloto-001"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Cannot create directory symlinks here")
    with pytest.raises(ValueError, match="link|juncao"):
        profile_path("piloto-001", root=tmp_path)


def test_pilot_rejects_symlinked_temp_root(tmp_path: Path):
    outside = tmp_path / "outside"
    outside.mkdir()
    temp_link = tmp_path / ".tmp"
    try:
        temp_link.symlink_to(outside, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Cannot create directory symlinks here")
    with pytest.raises(ValueError, match="Pasta temporaria"):
        profile_path("piloto-001", root=tmp_path)
    assert not (outside / "implantacao-incremental").exists()
