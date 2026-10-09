"""Tests for the lightweight executable bootstrap."""

import json

from main import _enable_faulthandler, _safe_print, _write_self_test_report


def test_writes_self_test_report(tmp_path):
    report_path = tmp_path / "logs" / "self-test.json"

    result_path = _write_self_test_report(
        {"ok": False, "step": "importing example"},
        report_path=report_path,
    )

    assert result_path == report_path
    assert json.loads(report_path.read_text(encoding="utf-8")) == {
        "ok": False,
        "step": "importing example",
    }


def test_safe_print_accepts_windowed_runtime_without_stdout(monkeypatch):
    monkeypatch.setattr("sys.stdout", None)

    _safe_print("sem console")


def test_faulthandler_accepts_windowed_runtime_without_stderr(monkeypatch):
    calls = []
    monkeypatch.setattr("sys.stderr", None)
    monkeypatch.setattr("faulthandler.is_enabled", lambda: False)
    monkeypatch.setattr("faulthandler.enable", lambda **kwargs: calls.append(kwargs))

    _enable_faulthandler()

    assert calls == []


def test_health_timer_leaves_cold_model_unloaded_and_closes(monkeypatch, qtbot):
    from unittest.mock import Mock

    from PySide6.QtCore import QObject, Signal

    from main import _start_health_check

    class Application(QObject):
        aboutToQuit = Signal()  # noqa: N815 - nome público do sinal Qt

    manager = Mock()
    manager.runtime_info.return_value = {"loaded": False}
    import importlib

    llama = importlib.import_module("core.llama_cpp")
    monkeypatch.setattr(llama, "get_llama_manager", lambda: manager)
    application = Application()
    timer = _start_health_check(application, "unused", object())
    try:
        timer.timeout.emit()
        qtbot.waitUntil(lambda: manager.runtime_info.called, timeout=1000)
        application.aboutToQuit.emit()
        timer.monitor._thread.join(timeout=1)
        assert not timer.monitor._thread.is_alive()
        assert timer.monitor._closed.is_set()
        manager.is_healthy.assert_not_called()
        manager.start.assert_not_called()
    finally:
        timer.stop()
        timer.monitor.close()
