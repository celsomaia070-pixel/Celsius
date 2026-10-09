"""Tests for mobile voice audio helpers."""

import io
import sys
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest

import core.mobile_voice as mobile_voice
from core.mobile_voice import decode_wav_to_float32
from core.operation_control import OperationCancelled, OperationTimeoutError, bind_control


def _wav_bytes(samples: np.ndarray, sample_rate: int = 16000) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2")
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm.tobytes())
    return buffer.getvalue()


class TestMobileVoice:
    def test_decodes_wav_to_float32(self):
        audio = _wav_bytes(np.array([0.0, 0.5, -0.5], dtype=np.float32))

        samples, sample_rate = decode_wav_to_float32(audio)

        assert sample_rate == 16000
        assert samples.dtype == np.float32
        assert samples[0] == 0.0
        assert samples[1] > 0.49
        assert samples[2] < -0.49


@pytest.fixture
def voice_model(monkeypatch):
    calls = []
    monkeypatch.setattr(mobile_voice, "_mobile_whisper_model", None)
    monkeypatch.setattr(mobile_voice, "_mobile_whisper_name", None)
    monkeypatch.setattr(mobile_voice, "_mobile_whisper_lock", threading.Lock())
    monkeypatch.setattr(mobile_voice, "_local_model_path", lambda name: name)

    def factory(name, **kwargs):
        calls.append((name, kwargs))
        return SimpleNamespace(
            transcribe=lambda *_a, **_kw: (
                iter([SimpleNamespace(text=" Celsius, quem é você? ")]),
                None,
            )
        )

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=factory))
    return calls


def _spoken_audio():
    return _wav_bytes(np.full(8000, 0.2, dtype=np.float32))


def test_voice_loads_offline_and_reuses_only_matching_model(voice_model):
    for name in ("small", "small", "base"):
        assert mobile_voice.transcribe_mobile_wav(_spoken_audio(), model_name=name) == (
            "Celsius, quem é você?"
        )
    assert [name for name, _ in voice_model] == ["small", "base"]
    assert all(
        options == {"device": "cpu", "compute_type": "int8", "local_files_only": True}
        for _, options in voice_model
    )


def test_missing_local_model_has_safe_error_and_releases_lock(monkeypatch, voice_model):
    def missing(*_args, **kwargs):
        assert kwargs["local_files_only"] is True
        raise FileNotFoundError("private cache path and token")

    monkeypatch.setattr(sys.modules["faster_whisper"], "WhisperModel", missing)
    with pytest.raises(RuntimeError, match="nenhum modelo será baixado") as caught:
        mobile_voice.transcribe_mobile_wav(_spoken_audio())
    assert "private" not in str(caught.value)
    assert mobile_voice._mobile_whisper_model is None
    assert not mobile_voice._mobile_whisper_lock.locked()


def test_failed_model_switch_preserves_previous_cache(monkeypatch, voice_model):
    mobile_voice.transcribe_mobile_wav(_spoken_audio())
    previous = mobile_voice._mobile_whisper_model
    monkeypatch.setattr(
        sys.modules["faster_whisper"], "WhisperModel", lambda *_a, **_kw: pytest.fail("load")
    )
    with pytest.raises(pytest.fail.Exception):
        mobile_voice.transcribe_mobile_wav(_spoken_audio(), model_name="base")
    assert mobile_voice._mobile_whisper_model is previous
    assert mobile_voice._mobile_whisper_name == "small"
    assert not mobile_voice._mobile_whisper_lock.locked()


@pytest.mark.parametrize("silent", [True, False])
def test_invalid_audio_never_loads_model(silent, voice_model):
    samples = np.zeros(8000, dtype=np.float32) if silent else np.full(1000, 0.2, dtype=np.float32)
    with pytest.raises(ValueError, match="silencioso|curto"):
        mobile_voice.transcribe_mobile_wav(_wav_bytes(samples))
    assert not voice_model


def test_audio_duration_rejected_before_model(voice_model):
    with pytest.raises(ValueError, match="até 30 segundos"):
        mobile_voice.transcribe_mobile_wav(_wav_bytes(np.full(16000 * 31, 0.2, dtype=np.float32)))
    assert not voice_model


@pytest.mark.parametrize("channels, rate", [(3, 16000), (1, 4000)])
def test_unsupported_wav_shape_rejected(channels, rate):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * channels * 1000)
    with pytest.raises(ValueError, match="Formato WAV"):
        decode_wav_to_float32(buffer.getvalue())


def test_stereo_audio_decodes_and_resamples(voice_model):
    buffer = io.BytesIO()
    pcm = np.full(48000, 10000, dtype="<i2")
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(48000)
        wav.writeframes(pcm.tobytes())
    decoded, rate = decode_wav_to_float32(buffer.getvalue())
    assert len(decoded) == 24000 and rate == 48000
    assert mobile_voice.transcribe_mobile_wav(buffer.getvalue())


def test_cancel_before_voice_work_never_loads_model(voice_model):
    with bind_control(lambda: True), pytest.raises(OperationCancelled):
        mobile_voice.transcribe_mobile_wav(_spoken_audio())
    assert not voice_model


def test_cancel_waiting_voice_preserves_foreign_lock(monkeypatch, voice_model):
    cancel, decoding = threading.Event(), threading.Event()
    decode = mobile_voice.decode_wav_to_float32

    def decoded(audio):
        result = decode(audio)
        decoding.set()
        return result

    monkeypatch.setattr(mobile_voice, "decode_wav_to_float32", decoded)
    mobile_voice._mobile_whisper_lock.acquire()

    def run():
        with bind_control(cancel.is_set):
            mobile_voice.transcribe_mobile_wav(_spoken_audio())

    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(run)
            assert decoding.wait(2)
            cancel.set()
            with pytest.raises(OperationCancelled):
                future.result(timeout=2)
        assert mobile_voice._mobile_whisper_lock.locked()
        assert not voice_model
    finally:
        mobile_voice._mobile_whisper_lock.release()
    assert mobile_voice.transcribe_mobile_wav(_spoken_audio())


def test_voice_lock_wait_is_bounded(monkeypatch, voice_model):
    monkeypatch.setattr(mobile_voice, "MODEL_WAIT_SECONDS", 0)
    with pytest.raises(OperationTimeoutError):
        mobile_voice.transcribe_mobile_wav(_spoken_audio())
    assert not mobile_voice._mobile_whisper_lock.locked()
    assert not voice_model


@pytest.mark.parametrize("failure", ["cancel", "runtime"])
def test_lazy_segment_failure_releases_lock(monkeypatch, voice_model, failure):
    mobile_voice.transcribe_mobile_wav(_spoken_audio())

    def segments():
        yield SimpleNamespace(text="parcial")
        if failure == "cancel":
            raise OperationCancelled()
        raise RuntimeError("inference failed")

    monkeypatch.setattr(
        mobile_voice._mobile_whisper_model, "transcribe", lambda *_a, **_kw: (segments(), None)
    )
    exception = OperationCancelled if failure == "cancel" else RuntimeError
    with pytest.raises(exception):
        mobile_voice.transcribe_mobile_wav(_spoken_audio())
    assert not mobile_voice._mobile_whisper_lock.locked()


def test_concurrent_voice_initializes_once_and_serializes_segments(monkeypatch, voice_model):
    entered, release = threading.Event(), threading.Event()
    active = []
    factory = sys.modules["faster_whisper"].WhisperModel

    def model(*args, **kwargs):
        instance = factory(*args, **kwargs)

        def segments():
            assert not active
            active.append(True)
            entered.set()
            try:
                assert release.wait(2)
                yield SimpleNamespace(text="Celsius")
            finally:
                active.pop()

        instance.transcribe = lambda *_a, **_kw: (segments(), None)
        return instance

    monkeypatch.setattr(sys.modules["faster_whisper"], "WhisperModel", model)
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(mobile_voice.transcribe_mobile_wav, _spoken_audio())
        assert entered.wait(2)
        second = pool.submit(mobile_voice.transcribe_mobile_wav, _spoken_audio())
        release.set()
        assert first.result(timeout=2) == second.result(timeout=2) == "Celsius"
    assert len(voice_model) == 1 and not active
    assert not mobile_voice._mobile_whisper_lock.locked()


@pytest.mark.parametrize("tokenizer_present", [True, False])
def test_cache_resolver_never_fetches_missing_tokenizer(tmp_path, monkeypatch, tokenizer_present):
    cache = tmp_path / "cache"
    model = cache / "snapshot"
    model.mkdir(parents=True)
    (model / "model.bin").write_bytes(b"synthetic")
    if tokenizer_present:
        (model / "tokenizer.json").write_text("{}")
    downloads = []

    def local_download(name, **kwargs):
        downloads.append((name, kwargs))
        return str(model)

    monkeypatch.setitem(
        sys.modules, "faster_whisper.utils", SimpleNamespace(download_model=local_download)
    )
    monkeypatch.setattr("huggingface_hub.constants.HF_HUB_CACHE", str(cache))
    if tokenizer_present:
        assert mobile_voice._local_model_path("small") == str(model)
    else:
        with pytest.raises(FileNotFoundError, match="incompleto"):
            mobile_voice._local_model_path("small")
    assert downloads == [("small", {"local_files_only": True})]


def test_cache_resolver_refuses_path_outside_managed_cache(tmp_path, monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "faster_whisper.utils",
        SimpleNamespace(download_model=lambda *_a, **_kw: str(tmp_path / "outside")),
    )
    monkeypatch.setattr("huggingface_hub.constants.HF_HUB_CACHE", str(tmp_path / "cache"))
    with pytest.raises(PermissionError):
        mobile_voice._local_model_path("small")
