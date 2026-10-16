"""Cancelamento em subprocesso real, isolado dos mocks globais da suíte."""

import pytest


@pytest.mark.integration
def test_native_voice_cancel_with_full_queue(run_native):
    run_native("kokoro.cancel_full_queue")
