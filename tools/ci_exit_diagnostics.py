"""Read-only diagnostics for CI process shutdown.

This plugin never changes exit status, skips tests, or modifies coverage.
Run only with pytest -p tools.ci_exit_diagnostics in GitHub Actions.
"""

from __future__ import annotations

import atexit
import sys
import threading


def _emit(message: str) -> None:
    sys.stderr.write(f"[celsius-ci-exit] {message}\n")
    sys.stderr.flush()


def pytest_sessionfinish(session, exitstatus) -> None:
    _emit(
        f"sessionfinish exitstatus={exitstatus} "
        f"testsfailed={session.testsfailed} testscollected={session.testscollected}"
    )


def pytest_unconfigure(config) -> None:
    _emit("unconfigure hook reached")
    # Register a second marker late. Python runs atexit callbacks in reverse
    # order, so this distinguishes a crash before atexit from one in a native
    # library callback registered earlier in interpreter startup.
    atexit.register(_late_shutdown_marker)
    active = [thread.name for thread in threading.enumerate() if thread.is_alive()]
    _emit(f"unconfigure live_threads={active!r}")


def _late_shutdown_marker() -> None:
    _emit("late atexit reached")


@atexit.register
def _shutdown_marker() -> None:
    _emit("early atexit reached")
