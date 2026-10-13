from tools.sync_requirements import render_files

from tools import lock_requirements


def test_generated_requirement_files_match_pyproject():
    for path, expected in render_files().items():
        assert path.read_text(encoding="utf-8") == expected


def test_lock_accepts_windows_checkout_but_rejects_changed_dependencies(tmp_path, monkeypatch):
    source = tmp_path / "requirements.in"
    lock = tmp_path / "pylock.toml"
    monkeypatch.setattr(lock_requirements, "INPUT", source)
    monkeypatch.setattr(lock_requirements, "LOCK", lock)
    source.write_bytes(b"# requirements\nnumpy>=2.0\n")
    digest = lock_requirements.input_digest()
    lock.write_text(lock_requirements.HASH_PREFIX + digest + "\n", encoding="utf-8")
    source.write_bytes(b"# requirements\r\nnumpy>=2.0\r\n")
    assert lock_requirements.check_lock() == 0
    source.write_bytes(b"# requirements\r\nnumpy>=3.0\r\n")
    assert lock_requirements.check_lock() == 1
