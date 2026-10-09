"""UI viva durante início lento, decisão de download e encerramento de recursos."""

import threading
from types import SimpleNamespace

from PySide6.QtCore import Qt, QTimer

from core.operation_control import check_control
from ui.startup_status import StartupStatus
from workers.startup_worker import StartupController


class Context:
    def __init__(self, settings, status, confirm_download):
        self.status = status
        self.confirm_download = confirm_download
        self.failure_message = "Falha de teste"
        self.entered = threading.Event()
        self.release = threading.Event()
        self.calls = 0
        self.cleanups = 0
        self.start_ids = []

    def start(self):
        self.calls += 1
        self.start_ids.append(threading.get_ident())
        self.status("Carregando modelo…")
        self.entered.set()
        while not self.release.wait(0.01):
            check_control()
        return True

    def shutdown(self):
        self.cleanups += 1


def controller():
    return StartupController(object(), context_factory=Context)


def test_slow_start_keeps_qt_alive_and_runs_once(qtbot):
    startup = controller()
    view = StartupStatus()
    qtbot.addWidget(view)
    startup.state_changed.connect(view.set_state)
    view.show()
    beats = []
    timer = QTimer()
    timer.timeout.connect(lambda: beats.append(1))
    timer.start(10)
    try:
        assert startup.start()
        qtbot.waitUntil(startup.context.entered.is_set)
        assert not startup.start()
        qtbot.waitUntil(lambda: len(beats) >= 3)
        assert view.state == "preparing"
        assert startup.context.start_ids == [startup._thread.ident]
        assert startup._thread.ident != threading.get_ident()
        startup.context.release.set()
        qtbot.waitUntil(lambda: view.state == "ready")
        assert view.button.isHidden()
    finally:
        timer.stop()
        startup.close()
        assert startup.wait(2)
    assert startup.context.cleanups == 1


def test_cancel_preserves_window_and_allows_retry(qtbot):
    startup = controller()
    startup.start()
    qtbot.waitUntil(startup.context.entered.is_set)
    startup.cancel()
    qtbot.waitUntil(lambda: startup.state == "cancelled")
    assert startup.wait(2)
    assert startup.context.cleanups == 1
    startup.context.release.set()
    assert startup.start()
    qtbot.waitUntil(lambda: startup.state == "ready")
    startup.close()
    assert startup.wait(2)
    assert startup.context.cleanups == 2


def test_failure_returns_retry_state_and_cleanup(qtbot):
    startup = controller()
    startup.context.start = lambda: False
    startup.start()
    qtbot.waitUntil(lambda: startup.state == "failed")
    assert startup.wait(2)
    assert startup.context.cleanups == 1
    startup.close()
    assert startup.wait(2)
    assert startup.context.cleanups == 1


def test_close_during_load_cancels_without_duplicate_cleanup(qtbot):
    startup = controller()
    startup.start()
    qtbot.waitUntil(startup.context.entered.is_set)
    startup.close()
    startup.close()
    assert startup.wait(2)
    assert startup.context.cleanups == 1
    assert not startup.start()


def test_download_decision_is_delivered_on_qt_thread(qtbot):
    startup = controller()
    answers = []
    main_id = threading.get_ident()

    def decide(model):
        answers.append((threading.get_ident(), model.size_gb))
        startup.confirm_download(False)

    startup.download_requested.connect(decide, Qt.ConnectionType.QueuedConnection)
    startup.context.start = lambda: startup.context.confirm_download(
        None, SimpleNamespace(size_gb=1)
    )
    startup.start()
    qtbot.waitUntil(lambda: startup.state == "failed")
    startup.close()
    assert startup.wait(2)
    assert answers == [(main_id, 1)]


def test_close_while_waiting_for_download_has_no_orphan_worker(qtbot):
    startup = controller()
    requested = []
    startup.download_requested.connect(lambda _: requested.append(True))
    startup.context.start = lambda: startup.context.confirm_download(None, None)
    startup.start()
    qtbot.waitUntil(lambda: bool(requested))
    startup.close()
    assert startup.wait(2)
    assert startup.context.cleanups == 1


def test_widget_cancel_and_retry_are_distinct(qtbot):
    view = StartupStatus()
    qtbot.addWidget(view)
    with qtbot.waitSignal(view.cancel_requested):
        view.button.click()
    assert not view.button.isEnabled()
    view.set_state("cancelled", "Cancelado")
    with qtbot.waitSignal(view.retry_requested):
        view.button.click()
