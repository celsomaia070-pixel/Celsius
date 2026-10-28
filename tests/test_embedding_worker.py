"""Native load/encode can stop without abandoned workers or another caller's result."""

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import psutil
import pytest

from core.embedding_worker import IsolatedSentenceTransformer
from core.operation_control import OperationCancelled, OperationTimeoutError, bind_control


class FakeNative:
    device = "cpu"
    prompts = {"query": "fixture-query"}
    max_seq_length = 512

    def __init__(self, marker):
        self.marker = Path(marker)

    def get_sentence_embedding_dimension(self):
        return 3

    def encode(self, texts, **kwargs):
        if texts == ["BLOCK"]:
            self.marker.write_text(str(os.getpid()), encoding="utf-8")
            time.sleep(30)
        if texts == ["FAIL"]:
            raise ValueError("synthetic failure")
        return np.array([[float(text), 0.5, 1.0] for text in texts], dtype=np.float32)


def fake_factory(name, _threads):
    return FakeNative(name)


def slow_factory(name, _threads):
    Path(name).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(30)
    return FakeNative(name)


def wait_marker(path):
    end = time.monotonic() + 15
    while not path.exists():
        assert time.monotonic() < end, "Owned worker never reached the native boundary"
        time.sleep(0.01)
    return int(path.read_text(encoding="utf-8"))


def test_cancel_inside_constructor_stops_owned_process(tmp_path):
    marker, stop = tmp_path / "load.txt", threading.Event()

    def load():
        with bind_control(stop.is_set):
            return IsolatedSentenceTransformer(str(marker), factory=slow_factory)

    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(load)
        pid = wait_marker(marker)
        started = time.monotonic()
        stop.set()
        with pytest.raises(OperationCancelled):
            pending.result(timeout=2)
    assert time.monotonic() - started < 2
    assert not psutil.pid_exists(pid)


def test_encode_stop_preserves_other_caller_and_restarts_same_proxy(tmp_path):
    marker, stop = tmp_path / "encode.txt", threading.Event()
    model = IsolatedSentenceTransformer(str(marker), factory=fake_factory)

    def first():
        with bind_control(stop.is_set):
            return model.encode(["BLOCK"])

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            a = executor.submit(first)
            pid = wait_marker(marker)
            b = executor.submit(model.encode, ["3"])
            stop.set()
            with pytest.raises(OperationCancelled):
                a.result(timeout=2)
            np.testing.assert_array_equal(b.result(timeout=15), [[3.0, 0.5, 1.0]])
        assert not psutil.pid_exists(pid)
        assert model.worker_pid != pid
        assert model.device == "cpu" and model.model_class == "FakeNative"
        assert model.prompts == {"query": "fixture-query"}
        assert model.get_sentence_embedding_dimension() == 3
    finally:
        model.close()


def test_deadline_kills_encoder_during_native_work(tmp_path):
    marker = tmp_path / "deadline.txt"
    model = IsolatedSentenceTransformer(str(marker), factory=fake_factory)
    pid = model.worker_pid
    try:
        with bind_control(None, time.monotonic() + 0.2), pytest.raises(OperationTimeoutError):
            model.encode(["BLOCK"])
        assert not psutil.pid_exists(pid)
        assert model.worker_pid is None
    finally:
        model.close()


def test_worker_error_is_sanitized_and_next_request_is_usable(tmp_path):
    model = IsolatedSentenceTransformer(str(tmp_path / "error"), factory=fake_factory)
    try:
        with pytest.raises(RuntimeError, match="ValueError") as caught:
            model.encode(["FAIL"])
        assert "synthetic failure" not in str(caught.value)
        np.testing.assert_array_equal(model.encode(["2"]), [[2.0, 0.5, 1.0]])
    finally:
        pid = model.worker_pid
        model.close()
    assert not psutil.pid_exists(pid)
    with pytest.raises(RuntimeError, match="closed"):
        model.encode(["1"])


def test_cancelled_start_does_not_spawn_or_touch_any_model(tmp_path):
    marker = tmp_path / "never.txt"
    with bind_control(lambda: True), pytest.raises(OperationCancelled):
        IsolatedSentenceTransformer(str(marker), factory=slow_factory)
    assert not marker.exists()


def test_close_during_encoding_does_not_leave_native_work_running(tmp_path):
    marker = tmp_path / "close.txt"
    model = IsolatedSentenceTransformer(str(marker), factory=fake_factory)
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(model.encode, ["BLOCK"])
        pid = wait_marker(marker)
        model.close()
        with pytest.raises((RuntimeError, OSError, EOFError)):
            pending.result(timeout=2)
    assert not psutil.pid_exists(pid)
