import asyncio
import contextlib
import gc
import logging
import os
import queue
import tempfile
import threading
from pathlib import Path

import pygame
from PySide6.QtCore import QThread, Signal

from core.settings import get_settings
from core.tts import (
    TTS_PLAYBACK_POLL_MS,
    TTSVoiceConfig,
    audio_mime_type,
    create_tts_provider,
    friendly_tts_error,
    naturalize_tts_text,
    normalize_tts_provider,
    soften_streaming_boundary,
    split_tts_fast_start,
)

logger = logging.getLogger(__name__)


class VozWorker(QThread):
    erro_tts = Signal(str)
    audio_ready = Signal(bytes, str)
    finished = Signal()

    def __init__(self, texto: str, *, force_enabled: bool = False, streaming: bool = False):
        super().__init__()
        app_settings = get_settings()
        settings = app_settings.voice
        self.texto = naturalize_tts_text(texto)
        self._provider = create_tts_provider(
            TTSVoiceConfig(
                voice=settings.voice,
                rate=settings.rate,
                pitch=settings.pitch,
                volume=settings.volume,
                provider=settings.provider,
                profile=settings.profile,
                base_dir=app_settings.base_dir,
                local_threads=settings.kokoro_threads,
            )
        )
        self._arquivo_voz: str | None = None
        self._should_stop = False
        self._voice_enabled = settings.enabled or force_enabled
        self._local_voice = normalize_tts_provider(settings.provider) == "kokoro-onnx"
        self._max_playback_ms = settings.max_playback_ms
        self._streaming = streaming
        self._stream_closed = threading.Event()
        self._input_queue: queue.Queue[tuple[str, bool] | None] = queue.Queue()
        if self._streaming and self.texto:
            self._input_queue.put((self.texto, False))

    def run(self) -> None:
        gc.disable()
        try:
            if (
                (not self.texto and not self._streaming)
                or self._should_stop
                or not self._voice_enabled
            ):
                return

            loop = None
            try:
                logger.debug("Iniciando TTS: %s caracteres", len(self.texto))

                if self._streaming:
                    self._generate_and_play_stream()
                else:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                    loop.run_until_complete(self._generate_and_play_segments())
                self.finished.emit()
            except Exception as e:
                logger.exception("Erro ao gerar TTS: %s", e)
                self._cleanup()
                if not self._should_stop:
                    self.erro_tts.emit(friendly_tts_error(e))
                self.finished.emit()
            finally:
                if loop and not loop.is_closed():
                    loop.close()
        finally:
            gc.enable()
            self._cleanup()

    async def _generate_and_play_segments(self) -> None:
        segments = self._speech_segments()
        if not segments:
            return
        generated_any = False
        for index, segment in enumerate(segments):
            if self._should_stop:
                break
            speech = soften_streaming_boundary(
                segment,
                continuation=index < len(segments) - 1,
            )
            audio = await self._provider.synthesize(speech)
            if self._should_stop:
                break
            generated_any = True
            self.audio_ready.emit(audio, audio_mime_type(audio))
            self._write_segment_audio(audio)
            self._reproduzir()
        if not generated_any and not self._should_stop:
            raise RuntimeError("O TTS nao retornou audio para esta resposta.")

    def _speech_segments(self) -> list[str]:
        return self._split_segments(self.texto)

    def _split_segments(self, text: str) -> list[str]:
        if self._local_voice:
            return split_tts_fast_start(text, first_limit=160, followup_limit=300)
        return split_tts_fast_start(text)

    def _generate_and_play_stream(self) -> None:
        audio_queue: queue.Queue[tuple[bytes, str] | Exception | None] = queue.Queue(maxsize=3)

        def put_audio(item):
            while not self._should_stop:
                try:
                    audio_queue.put(item, timeout=0.1)
                    return
                except queue.Full:
                    continue

        def synthesize_loop() -> None:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                while not self._should_stop:
                    item = self._input_queue.get()
                    if item is None:
                        break
                    text, continuation = item
                    segments = self._split_segments(text)
                    for index, segment in enumerate(segments):
                        if self._should_stop:
                            break
                        speech = soften_streaming_boundary(
                            segment,
                            continuation=continuation or index < len(segments) - 1,
                        )
                        audio = loop.run_until_complete(self._provider.synthesize(speech))
                        put_audio((audio, audio_mime_type(audio)))
            except Exception as exc:
                put_audio(exc)
            finally:
                put_audio(None)
                loop.close()

        synth_thread = threading.Thread(
            target=synthesize_loop,
            name="CelsiusTTSStream",
            daemon=True,
        )
        synth_thread.start()

        while not self._should_stop:
            try:
                item = audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue
            if item is None:
                break
            if isinstance(item, Exception):
                raise item
            audio, mime_type = item
            self.audio_ready.emit(audio, mime_type)
            self._write_segment_audio(audio)
            self._reproduzir()

        self._stream_closed.set()
        synth_thread.join(timeout=1)

    def _write_segment_audio(self, audio: bytes) -> None:
        self._cleanup()
        suffix = ".wav" if audio.startswith(b"RIFF") and b"WAVE" in audio[:16] else ".mp3"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
            self._arquivo_voz = temp.name
        Path(self._arquivo_voz).write_bytes(audio)

    def _reproduzir(self) -> None:
        if self._should_stop or not self._arquivo_voz or not os.path.exists(self._arquivo_voz):
            return

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(self._arquivo_voz)
            pygame.mixer.music.play()
            elapsed = 0
            while pygame.mixer.music.get_busy() and not self._should_stop:
                self.msleep(TTS_PLAYBACK_POLL_MS)
                elapsed += TTS_PLAYBACK_POLL_MS
                if elapsed > self._max_playback_ms:
                    logger.warning("Playback TTS excedeu o limite e sera interrompido")
                    break
            pygame.mixer.music.unload()
        except Exception as e:
            logger.exception("Erro ao reproduzir TTS: %s", e)
            if not self._should_stop:
                self.erro_tts.emit(str(e))
        finally:
            self._cleanup()

    def _cleanup(self) -> None:
        if self._arquivo_voz and os.path.exists(self._arquivo_voz):
            with contextlib.suppress(Exception):
                os.remove(self._arquivo_voz)
        self._arquivo_voz = None

    def stop(self) -> None:
        self._should_stop = True
        cancel = getattr(self._provider, "cancel", None)
        if cancel:
            cancel()
        if self._streaming:
            self._stream_closed.set()
            self._input_queue.put(None)
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
        self._cleanup()

    def enqueue_text(self, text: str, *, continuation: bool = True) -> None:
        cleaned = naturalize_tts_text(text)
        if not self._streaming or self._should_stop or self._stream_closed.is_set() or not cleaned:
            return
        self._input_queue.put((cleaned, continuation))

    def finish_stream(self) -> None:
        if not self._streaming or self._stream_closed.is_set():
            return
        self._stream_closed.set()
        self._input_queue.put(None)
