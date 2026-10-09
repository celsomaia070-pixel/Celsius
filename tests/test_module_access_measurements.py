"""Measurement boundaries and cancellation tested without native model evaluation."""

import logging
from threading import Lock

import pytest

from core.inference_guard import LockedIterator
from core.operation_control import OperationCancelled
from core.turn_metrics import TurnMetrics, bind_metrics, current_metrics, phase, track_turn
from test_llama_warmup import real_llama_cpp as real_llama_cpp


def test_preparation_subphases_are_distinct_and_do_not_record_content(monkeypatch):
    clock = iter(range(8))
    monkeypatch.setattr("core.turn_metrics.perf_counter", lambda: next(clock))
    metrics = TurnMetrics()
    with bind_metrics(metrics), phase("model_prepare"):
        with phase("model_readiness"):
            pass
        with phase("model_routing"), phase("local_decision"):
            pass
    assert metrics.phases == {
        "model_readiness": 1000,
        "local_decision": 1000,
        "model_routing": 3000,
        "model_prepare": 7000,
    }
    assert set(metrics.public_dict()["phases_ms"]) == set(metrics.phases)


def test_stream_inference_time_includes_consumption_and_failure_without_retaining_content():
    metrics = TurnMetrics()
    lock = Lock()
    lock.acquire()

    def chunks():
        yield "PRIVATE_CONTENT"
        raise ValueError("PRIVATE_DOCUMENT_NAME")

    with bind_metrics(metrics):
        stream = LockedIterator(chunks(), lock, phase_name="model_inference")
        assert next(stream) == "PRIVATE_CONTENT"
        with pytest.raises(ValueError):
            next(stream)
    public = metrics.public_dict()
    assert public["phases_ms"]["model_inference"] >= 0
    assert "PRIVATE" not in str(public)
    assert lock.acquire(blocking=False)
    lock.release()


def test_cancelled_stream_releases_lock_and_restores_metrics_context():
    metrics = TurnMetrics()
    lock = Lock()
    lock.acquire()
    with bind_metrics(metrics):
        stream = LockedIterator(
            iter(["never returned"]), lock, should_cancel=lambda: True, phase_name="model_inference"
        )
        with pytest.raises(OperationCancelled):
            next(stream)
    assert current_metrics() is None
    assert lock.acquire(blocking=False)
    lock.release()
    assert "model_inference" not in metrics.phases


def test_unknown_phase_and_chat_contents_do_not_enter_metrics_log(caplog):
    @track_turn
    def respond(text):
        with phase("PRIVATE_DOCUMENT_NAME"), phase("routing"):
            return text

    with caplog.at_level(logging.INFO, logger="celsius.turns"):
        assert respond("PRIVATE_CHAT_CONTENT") == "PRIVATE_CHAT_CONTENT"
    assert "turn_metrics" in caplog.text
    assert "PRIVATE" not in caplog.text
    assert current_metrics() is None


def test_native_load_and_stream_use_separate_phases(real_llama_cpp, monkeypatch):
    manager = real_llama_cpp.LlamaManager()
    monkeypatch.setattr(manager, "_start_unlocked", lambda **kwargs: True)
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        assert manager.start(model_id="synthetic")
    assert {"model_load", "model_wait"} <= metrics.phases.keys()
    assert "model_inference" not in metrics.phases

    class NativeBoundary:
        def create_chat_completion(self, **kwargs):
            return iter([{"choices": [{"delta": {"content": "synthetic"}}]}])

    manager._llm = NativeBoundary()
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        stream = manager.create_chat_completion(messages=[], stream=True)
        list(stream)
    assert {"model_inference", "model_wait"} <= metrics.phases.keys()
    assert "model_load" not in metrics.phases
    assert not manager.is_inference_busy()
    manager._llm = None


@pytest.mark.parametrize("allow_reasoning", [True, False])
def test_brief_template_option_is_per_call_and_preserves_native_handler(
    real_llama_cpp, allow_reasoning
):
    manager = real_llama_cpp.LlamaManager()
    seen = []

    def handler(**kwargs):
        seen.append(kwargs)
        return iter([{"choices": [{"delta": {"content": "4"}}]}])

    class Native:
        metadata = {"tokenizer.chat_template": "enable_thinking"}
        chat_handler = None
        chat_format = "chat_template.default"
        _chat_handlers = {"chat_template.default": handler}

        def create_chat_completion(self, **kwargs):
            seen.append(kwargs)
            return iter([])

    native = Native()
    manager._llm = native
    stream = manager.create_chat_completion(
        messages=[], stream=True, allow_reasoning=allow_reasoning
    )
    list(stream)
    assert (seen[0].get("enable_thinking") is False) is (not allow_reasoning)
    assert "allow_reasoning" not in seen[0]
    assert native.chat_handler is None and native._chat_handlers["chat_template.default"] is handler
    assert not manager.is_inference_busy()
    manager._llm = None
