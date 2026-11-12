"""Read-only diagnostics for CI process shutdown.

This plugin never changes exit status, skips tests, or modifies coverage.
Run only with pytest -p tools.ci_exit_diagnostics in GitHub Actions.
"""

from __future__ import annotations

import atexit
import sys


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


@atexit.register
def _shutdown_marker() -> None:
    _emit("interpreter atexit reached")
