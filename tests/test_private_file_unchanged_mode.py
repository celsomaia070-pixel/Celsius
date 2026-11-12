"""Keep POSIX security permissions private without invalidating SQLite ctime."""

from pathlib import Path
from types import SimpleNamespace

import core.file_security as file_security


def _simulate_posix(monkeypatch, target, *, mode):
    monkeypatch.setattr(file_security, "os", SimpleNamespace(name="posix"))
    original_stat = Path.stat

    def stat_with_posix_mode(self, *args, **kwargs):
        if self == target:
            return SimpleNamespace(st_mode=0o100000 | mode)
        return original_stat(self, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", stat_with_posix_mode)


def test_private_posix_file_is_not_chmodded_twice(tmp_path, monkeypatch):
    path = tmp_path / "private-ledger.sqlite3"
    path.write_bytes(b"synthetic")
    _simulate_posix(monkeypatch, path, mode=0o600)
    calls = []
    monkeypatch.setattr(Path, "chmod", lambda self, mode: calls.append((self, mode)))
    assert file_security.restrict_private_file(path) is True
    assert calls == []


def test_broad_posix_permissions_are_still_restricted(tmp_path, monkeypatch):
    path = tmp_path / "private-ledger.sqlite3"
    path.write_bytes(b"synthetic")
    _simulate_posix(monkeypatch, path, mode=0o644)
    calls = []
    monkeypatch.setattr(Path, "chmod", lambda self, mode: calls.append((self, mode)))
    assert file_security.restrict_private_file(path) is True
    assert calls == [(path, 0o600)]
