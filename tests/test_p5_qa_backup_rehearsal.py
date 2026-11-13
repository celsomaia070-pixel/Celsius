"""QA-only disaster-recovery rehearsal must not touch a primary tree."""

import hashlib
import sqlite3
from pathlib import Path

import pytest

from scripts import ensaiar_reversao_p5 as rehearsal


def prepared(tmp_path: Path):
    root = tmp_path / "Celsius-comercial-20261106"
    source = root / ".tmp" / "implantacao-incremental" / "qa-example"
    source.mkdir(parents=True)
    (source / "data").mkdir()
    (source / "data" / "ficticio.json").write_text(
        '{"customer":"Cliente Ficticio","balance":17}', encoding="utf-8"
    )
    (source / "inventory.db.lock").write_text("volatile", encoding="utf-8")
    db_path = source / "data" / "base.sqlite3"
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE example (id INTEGER PRIMARY KEY, info TEXT)")
    con.execute("INSERT INTO example (info) VALUES ('Cliente Ficticio')")
    con.commit()
    return root, source, con


def test_qa_restore_in_new_location_verifies_sha_and_sqlite_wal(tmp_path):
    root, source, con = prepared(tmp_path)
    src_hash = hashlib.sha256((source / "data" / "ficticio.json").read_bytes()).hexdigest()
    try:
        report = rehearsal.rehearse(root, "qa-example")
    finally:
        con.close()
    assert report["status"] == "pass"
    assert report["production_rollback_tested"] is False
    assert report["sha256_backup_equals_restore"] is True
    assert report["sqlite_files_integrity_checked"] == 1
    assert report["volatile_files_excluded"] >= 1
    stage = Path(report["backup_directory"])
    with sqlite3.connect(stage / "restored" / "data" / "base.sqlite3") as restore:
        assert restore.execute("SELECT info FROM example").fetchone()[0] == "Cliente Ficticio"
        assert restore.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert (stage / "backup" / "data" / "ficticio.json").read_bytes() == (
        stage / "restored" / "data" / "ficticio.json"
    ).read_bytes()
    assert (stage / "backup" / "inventory.db.lock").exists() is False
    assert (stage / "restored" / "inventory.db.lock").exists() is False
    assert hashlib.sha256((source / "data" / "ficticio.json").read_bytes()).hexdigest() == src_hash
    assert (source / "inventory.db.lock").is_file()
    assert (stage / "verification.json").is_file()


@pytest.mark.parametrize(
    "profile", ["../prod", "piloto-001", "qa-../../", "qa-", "QA-real", "qa-valid/evil"]
)
def test_unsafe_profiles_fail_before_any_copy(tmp_path, profile):
    root, _, con = prepared(tmp_path)
    con.close()
    with pytest.raises(ValueError, match="Apenas perfis QA"):
        rehearsal.rehearse(root, profile)
    assert not (root / ".tmp" / "implantacao-incremental" / "p5-rehearsals").exists()


def test_nonexistent_qa_does_not_create_backup_folder(tmp_path):
    root, _, con = prepared(tmp_path)
    con.close()
    with pytest.raises(ValueError, match="não existe"):
        rehearsal.rehearse(root, "qa-unknown")
    assert not (root / ".tmp" / "implantacao-incremental" / "p5-rehearsals").exists()


def test_overlimit_does_not_start_partial_backup(tmp_path, monkeypatch):
    root, _, con = prepared(tmp_path)
    con.close()
    monkeypatch.setattr(rehearsal, "MAX_FILES", 1)
    with pytest.raises(ValueError, match="parcial proibida"):
        rehearsal.rehearse(root, "qa-example")
    assert not (root / ".tmp" / "implantacao-incremental" / "p5-rehearsals").exists()


def test_symlink_inside_source_fails_closed(tmp_path):
    root, source, con = prepared(tmp_path)
    con.close()
    try:
        (source / "data" / "outside").symlink_to(tmp_path, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink indisponível no ambiente de teste.")
    with pytest.raises(ValueError, match="link/junção"):
        rehearsal.rehearse(root, "qa-example")
    assert not (root / ".tmp" / "implantacao-incremental" / "p5-rehearsals").exists()
