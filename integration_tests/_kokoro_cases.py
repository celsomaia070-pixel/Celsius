"""Regressão da fila real do worker, sem dispositivo físico de áudio."""

import threading
import time
from unittest.mock import patch


def cancel_full_queue():
    from PySide6.QtCore import QCoreApplication

    import workers.tts_worker as production
    from integration_tests._tts_cases import _wave

    app = QCoreApplication.instance() or QCoreApplication([])
    full = threading.Event()

    class Provider:
        calls = 0

        async def synthesize(self, _text):
            self.calls += 1
            if self.calls >= 5:
                full.set()
            return _wave()

    def hold_playback(worker):
        while not worker._should_stop:
            time.sleep(0.01)

    with (
        patch.object(production, "create_tts_provider", return_value=Provider()),
        patch.object(production.VozWorker, "_reproduzir", hold_playback),
        patch.object(production.VozWorker, "_write_segment_audio", lambda *_a: None),
    ):
        worker = production.VozWorker("", streaming=True, force_enabled=True)
        for _ in range(10):
            worker.enqueue_text("Trecho fictício para preencher a fila de voz.")
        worker.finish_stream()
        worker.start()
        try:
            assert full.wait(3), "A fila não chegou ao limite esperado"
            worker.stop()
            assert worker.wait(3000), "O cancelamento deixou o worker bloqueado"
            app.processEvents()
            assert not any(
                t.name == "CelsiusTTSStream" and t.is_alive() for t in threading.enumerate()
            )
        finally:
            worker.stop()
            worker.wait(3000)
