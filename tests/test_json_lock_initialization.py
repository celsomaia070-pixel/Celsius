"""Inicialização do byte de lock protegida mesmo em arquivo vazio no Windows."""

import io
import os
import sys
from types import SimpleNamespace

import pytest

import core.json_persistence as persistence


@pytest.mark.parametrize("initialization_fails", [False, True])
def test_windows_initializes_empty_file_only_after_lock(
    tmp_path, monkeypatch, initialization_fails
):
    locked = False
    events = []

    class Handle(io.BytesIO):
        def write(self, data):
            assert locked, "Inicialização não pode concorrer com o dono do lock"
            events.append("write")
            if initialization_fails:
                raise PermissionError("Falha simulada no armazenamento")
            return super().write(data)

    def locking(_fd, action, size):
        nonlocal locked
        assert size == 1
        if action == 1:
            assert not locked
            locked = True
            events.append("lock")
        else:
            assert locked
            locked = False
            events.append("unlock")

    handle = Handle()
    monkeypatch.setattr(handle, "fileno", lambda: 42)
    monkeypatch.setattr(type(tmp_path), "open", lambda *_a, **_kw: handle)
    monkeypatch.setattr(persistence, "os", SimpleNamespace(name="nt", SEEK_END=os.SEEK_END))
    monkeypatch.setitem(
        sys.modules, "msvcrt", SimpleNamespace(LK_NBLCK=1, LK_UNLCK=2, locking=locking)
    )
    if initialization_fails:
        with (
            pytest.raises(PermissionError),
            persistence.locked_path(tmp_path / "sample.json"),
        ):
            pytest.fail("Não deve entrar na transação")
    else:
        with persistence.locked_path(tmp_path / "sample.json"):
            assert locked and handle.getvalue() == b"\0"
    assert events == ["lock", "write", "unlock"]
    assert not locked
