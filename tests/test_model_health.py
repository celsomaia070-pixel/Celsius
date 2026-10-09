"""Recuperação lenta/falha/cancelamento não podem prender a interface Qt."""

import threading
from types import SimpleNamespace
from unittest.mock import Mock

from PySide6.QtCore import QTimer

from core.model_health import ModelHealthMonitor


def make_monitor(monkeypatch, **runtime):
    monkeypatch.setattr(
        "core.model_router.model_start_kwargs",
        lambda _, **kw: {
            "n_ctx": 4096,
            "n_gpu_layers": 0,
            "n_batch": 128,
            "n_threads": 4,
        },
    )
    manager = Mock()
    manager.runtime_info.return_value = {"loaded": True, "model_id": "selected", **runtime}
    manager.is_healthy.return_value = False
    manager.start.return_value = True
    settings = SimpleNamespace(
        model=SimpleNamespace(
            llm_model="default", n_gpu_layers=0, num_ctx=1024, n_batch=128, n_threads=4
        )
    )
    return ModelHealthMonitor(manager, settings), manager


def finish(monitor):
    monitor._thread.join(timeout=2)
    assert not monitor._thread.is_alive()


def test_recovery_uses_selected_model_and_worker_thread(monkeypatch):
    monitor, manager = make_monitor(monkeypatch)
    threads = []
    manager.start.side_effect = lambda **_: threads.append(threading.get_ident()) or True
    monitor.tick()
    finish(monitor)
    assert threads == [monitor._thread.ident]
    assert threads[0] != threading.get_ident()
    manager.start.assert_called_once_with(
        model_id="selected", n_ctx=4096, n_gpu_layers=0, n_batch=128, n_threads=4
    )


def test_unloaded_model_is_not_warmed(monkeypatch):
    monitor, manager = make_monitor(monkeypatch, loaded=False)
    monitor.tick()
    finish(monitor)
    manager.is_healthy.assert_not_called()
    manager.start.assert_not_called()


def test_inference_busy_is_left_running(monkeypatch):
    monitor, manager = make_monitor(monkeypatch, inference_busy=True)
    monitor.tick()
    finish(monitor)
    manager.stop.assert_not_called()
    manager.start.assert_not_called()


def test_health_failure_does_not_prevent_future_checks(monkeypatch, caplog):
    monitor, manager = make_monitor(monkeypatch)
    manager.is_healthy.side_effect = [RuntimeError("probe failed"), True]
    monitor.tick()
    finish(monitor)
    monitor.tick()
    finish(monitor)
    assert manager.is_healthy.call_count == 2
    manager.start.assert_not_called()
    assert "Falha na verificação" in caplog.text


def test_close_prevents_worker_start(monkeypatch):
    monitor, manager = make_monitor(monkeypatch)
    monitor.close()
    monitor.tick()
    assert monitor._thread is None
    manager.runtime_info.assert_not_called()


def test_close_during_probe_does_not_reload(monkeypatch):
    monitor, manager = make_monitor(monkeypatch)
    entered, release = threading.Event(), threading.Event()

    def probe():
        entered.set()
        assert release.wait(2)
        return False

    manager.is_healthy.side_effect = probe
    monitor.tick()
    assert entered.wait(2)
    monitor.close()
    release.set()
    finish(monitor)
    manager.stop.assert_not_called()
    manager.start.assert_not_called()


def test_qt_heartbeat_and_single_worker_during_slow_probe(monkeypatch, qtbot):
    monitor, manager = make_monitor(monkeypatch)
    entered, release = threading.Event(), threading.Event()

    def probe():
        entered.set()
        assert release.wait(3)
        return True

    manager.is_healthy.side_effect = probe
    beats = []
    timer = QTimer()
    timer.timeout.connect(lambda: beats.append(1))
    timer.start(10)
    try:
        monitor.tick()
        qtbot.waitUntil(entered.is_set, timeout=1000)
        worker = monitor._thread
        for _ in range(5):
            monitor.tick()
        qtbot.waitUntil(lambda: len(beats) >= 3, timeout=1000)
        assert monitor._thread is worker
        assert manager.is_healthy.call_count == 1
    finally:
        monitor.close()
        release.set()
        timer.stop()
        finish(monitor)
