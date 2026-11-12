"""Tests for the post-load warm-up on LlamaManager."""

import importlib.util
import sys
import threading
import time
from pathlib import Path

import pytest


def _load_real_llama_cpp():
    """Load the real core.llama_cpp module under an alias.

    The test session conftest pre-populates ``sys.modules["core.llama_cpp"]``
    and ``sys.modules["llama_cpp"]`` with MagicMock stubs, so importing the
    real class through the normal path is impossible. Loading the source file
    under a distinct name keeps the real ``LlamaManager`` available while the
    mocks stay untouched for the rest of the session.
    """
    saved = {}
    for name in ("llama_cpp", "core.llama_cpp"):
        if name in sys.modules:
            saved[name] = sys.modules[name]
            del sys.modules[name]
    try:
        path = Path(__file__).resolve().parent.parent / "core" / "llama_cpp.py"
        spec = importlib.util.spec_from_file_location("_llama_cpp_real", path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        return module
    finally:
        for name, value in saved.items():
            sys.modules[name] = value


_REAL = None


@pytest.mark.parametrize("thinking", [False, True])
def test_modern_template_options_go_to_handler_not_strict_llama_api(real_llama_cpp, thinking):
    from types import SimpleNamespace

    manager = real_llama_cpp.LlamaManager()
    manager._current_model_id = "qwen3.5-9b-q4km"
    manager._llm = SimpleNamespace(metadata={})
    captured = []
    manager._chat_handler = lambda **kwargs: captured.append(kwargs) or {"choices": []}
    assert manager.create_chat_completion(
        messages=[{"role": "user", "content": "Oi"}], allow_reasoning=thinking
    ) == {"choices": []}
    assert captured[0]["enable_thinking"] is thinking
    assert captured[0]["llama"] is manager._llm
    assert not manager._inference_lock.locked()


def test_modern_vision_adapter_has_instance_local_budget_and_preserves_history(
    real_llama_cpp, tmp_path, monkeypatch
):
    import copy
    from types import SimpleNamespace
    from core.model_releases import get_release

    path = tmp_path / "projector.gguf"
    path.write_bytes(b"fixture")
    binding = SimpleNamespace(
        mtmd_context_params_default=lambda: SimpleNamespace(image_min_tokens=0, image_max_tokens=0)
    )
    monkeypatch.setitem(sys.modules, "llama_cpp.mtmd_cpp", binding)
    monkeypatch.setattr(sys.modules["llama_cpp"], "mtmd_cpp", binding)
    seen = []
    monkeypatch.setattr(
        real_llama_cpp.MTMDChatHandler, "__call__", lambda self, **kwargs: seen.append(kwargs) or {}
    )
    handler = real_llama_cpp.MetadataMTMDChatHandler(
        release=get_release("gemma4-e4b-q4_0"), clip_model_path=str(path), verbose=False
    )
    from llama_cpp import mtmd_cpp

    original_default = mtmd_cpp.mtmd_context_params_default
    params = handler._mtmd_cpp.mtmd_context_params_default()
    assert params.image_min_tokens == params.image_max_tokens == 1120
    assert mtmd_cpp.mtmd_context_params_default is original_default
    messages = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": "Leia"},
                {"type": "image_url", "image_url": {"url": "data:fixture"}},
            ],
        },
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [
                {
                    "id": "test-call",
                    "function": {"name": "buscar", "arguments": '{"query":"prazo"}'},
                }
            ],
        },
    ]
    original = copy.deepcopy(messages)
    native = SimpleNamespace(n_batch=512, metadata={})
    handler(llama=native, messages=messages)
    assert seen[0]["messages"][0]["content"][0]["type"] == "image_url"
    assert seen[0]["messages"][1]["content"] == ""
    assert seen[0]["messages"][1]["tool_calls"][0]["function"]["arguments"] == {"query": "prazo"}
    assert seen[0]["enable_thinking"] is False
    assert messages == original
    native.n_batch = 1024
    with pytest.raises(ValueError, match="Lote visual"):
        handler(llama=native, messages=messages)


def test_bad_projector_does_not_discard_a_healthy_loaded_model(
    real_llama_cpp, tmp_path, monkeypatch
):
    path = tmp_path / "model.gguf"
    path.write_bytes(b"fixture")
    manager = real_llama_cpp.LlamaManager()
    healthy = object()
    manager._llm, manager._started, manager._current_model_id = healthy, True, "previous"
    monkeypatch.setattr(manager, "_get_model_path", lambda *a: path)
    monkeypatch.setattr(manager, "_get_mmproj_path", lambda *a: path)
    monkeypatch.setattr("core.model_downloader.verify_registered_model", lambda *a: True)

    def bad(*args):
        raise ValueError("projetor corrompido")

    monkeypatch.setattr("core.model_downloader.verify_registered_mmproj", bad)
    with pytest.raises(ValueError, match="corrompido"):
        manager.start(model_id="gemma4-e4b-q4_0")
    assert manager._llm is healthy and manager.current_model_id == "previous"


def test_switch_closes_previous_native_context_even_while_other_references_exist(real_llama_cpp):
    from types import SimpleNamespace

    closed = []
    native = SimpleNamespace(close=lambda: closed.append(True))
    manager = real_llama_cpp.LlamaManager()
    manager._llm = native
    manager.stop()
    assert closed == [True]
    assert manager._llm is None


def test_failed_constructor_restores_previous_configuration(real_llama_cpp, monkeypatch):
    manager = real_llama_cpp.LlamaManager()
    previous = object()
    manager._llm = previous
    manager._started = True
    manager._current_model_id = "previous"
    manager._load_request = {"n_ctx": 4096}
    calls = []

    def load(**kwargs):
        calls.append(kwargs)
        if kwargs["model_id"] == "replacement":
            manager._stop_unlocked()
            raise RuntimeError("unsupported backend")
        manager._llm = object()
        manager._started = True
        manager._current_model_id = "previous"
        return True

    monkeypatch.setattr(manager, "_start_unlocked", load)
    with pytest.raises(RuntimeError, match="unsupported backend"):
        manager.start(model_id="replacement")
    assert calls[-1] == {"model_id": "previous", "n_ctx": 4096}
    assert manager._started and manager.current_model_id == "previous"


def test_context_diagnostics_use_native_microbatch_without_claiming_kv_location(
    real_llama_cpp, monkeypatch
):
    from types import SimpleNamespace

    class Context:
        pass

    class Parameters:
        type_k = 1
        type_v = 8

    backend = SimpleNamespace(
        llama_context_p_ctypes=Context,
        llama_context_params=Parameters,
        llama_n_ubatch=lambda context: 512,
    )
    monkeypatch.setitem(sys.modules, "llama_cpp", SimpleNamespace(llama_cpp=backend))
    native = SimpleNamespace(_ctx=SimpleNamespace(ctx=Context()), context_params=Parameters())
    assert real_llama_cpp._native_context_diagnostics(native) == {
        "effective_microbatch": 512,
        "requested_kv_type_k": 1,
        "requested_kv_type_v": 8,
    }
    assert real_llama_cpp._native_context_diagnostics(object()) == {}
    native._ctx.ctx = 123
    assert real_llama_cpp._native_context_diagnostics(native)["effective_microbatch"] == 512


def test_load_configuration_reload_and_cpu_override(real_llama_cpp, tmp_path, monkeypatch):
    loads = []
    path = tmp_path / "synthetic.gguf"
    path.write_bytes(b"synthetic")
    settings = type("Settings", (), {"llm_model": "synthetic"})()
    monkeypatch.setattr(real_llama_cpp, "get_settings", lambda: settings)
    monkeypatch.setattr("core.model_downloader.verify_registered_model", lambda *a: True)
    monkeypatch.setattr(real_llama_cpp, "get_model_by_id", lambda *a: None)
    monkeypatch.setattr(real_llama_cpp, "_gpu_offload_supported", lambda: True)

    class Native:
        def __init__(self, **kwargs):
            loads.append(kwargs)
            self.context = kwargs["n_ctx"]
            self.n_batch = kwargs["n_batch"]

        def n_ctx(self):
            return self.context

    monkeypatch.setattr(real_llama_cpp, "Llama", Native)
    manager = real_llama_cpp.LlamaManager()
    monkeypatch.setattr(manager, "_get_model_path", lambda *a: path)
    monkeypatch.setattr(manager, "_get_mmproj_path", lambda *a: None)
    monkeypatch.setattr(manager, "_warm_up_async", lambda *a: None)
    opts = {
        "model_id": "synthetic",
        "n_gpu_layers": 0,
        "n_ctx": 4096,
        "n_batch": 256,
        "offload_kqv": False,
        "flash_attn": False,
    }
    assert manager.start(**opts)
    assert manager.start(**opts) and len(loads) == 1
    assert manager.configuration_matches(**opts)
    assert loads[0]["n_gpu_layers"] == 0 and not loads[0]["offload_kqv"]
    assert not loads[0]["flash_attn"]
    assert manager.runtime_info()["effective_context"] == 4096
    assert manager.runtime_info()["offloaded_layers"] is None
    assert manager.start(**{**opts, "n_ctx": 8192}) and len(loads) == 2
    assert manager.runtime_info()["effective_context"] == 8192
    monkeypatch.setattr(manager, "_get_model_path", lambda *a: tmp_path / "missing.gguf")
    with pytest.raises(FileNotFoundError):
        manager.start(model_id="missing")
    assert manager.runtime_info()["loaded"]
    assert manager.current_model_id == "synthetic"
    assert manager.runtime_info()["effective_context"] == 8192
    manager.stop()
    assert manager.runtime_info()["configured_gpu_layers"] is None
    assert "effective_context" not in manager.runtime_info()


def test_prompt_count_includes_rendered_template_without_completion(real_llama_cpp, monkeypatch):
    from types import SimpleNamespace

    calls = []
    native = SimpleNamespace(
        chat_handler=None,
        chat_format="chat_template.default",
        metadata={"tokenizer.chat_template": "template"},
        token_bos=lambda: 1,
        token_eos=lambda: 2,
        _model=SimpleNamespace(token_get_text=lambda i: str(i)),
        tokenize=lambda text, **kw: calls.append((text, kw)) or [1, 2, 3],
    )
    formatter_calls = []

    class Formatter:
        def __init__(self, **kwargs):
            formatter_calls.append(kwargs)

        def __call__(self, **kwargs):
            formatter_calls.append(kwargs)
            return SimpleNamespace(prompt="template rendered", added_special=True)

    import importlib

    monkeypatch.setattr(
        importlib.import_module("llama_cpp.llama_chat_format"), "Jinja2ChatFormatter", Formatter
    )
    manager = real_llama_cpp.LlamaManager()
    manager._llm = native
    monkeypatch.setattr(manager, "supports_brief_template", lambda: True)
    assert (
        manager.prompt_token_count([{"role": "user", "content": "test"}], allow_reasoning=False)
        == 3
    )
    assert formatter_calls[1]["enable_thinking"] is False
    assert calls == [(b"template rendered", {"add_bos": False, "special": True})]
    assert not manager._inference_lock.locked()
    tools = [{"type": "function", "function": {"name": "ler_arquivo"}}]
    assert manager.prompt_token_count([{"role": "user", "content": "outro"}], tools=tools) == 3
    assert len([call for call in formatter_calls if "template" in call]) == 1
    assert formatter_calls[-1]["tools"] == tools
    native.metadata["tokenizer.chat_template"] = "alterado"
    assert manager.prompt_token_count([]) == 3
    assert len([call for call in formatter_calls if "template" in call]) == 2
    manager._stop_unlocked()
    assert manager._prompt_formatter is None and manager._prompt_formatter_key is None
    manager._llm = native
    native.chat_handler = object()
    assert manager.prompt_token_count([]) is None


def test_token_count_failure_releases_lock(real_llama_cpp):
    from types import SimpleNamespace

    native = SimpleNamespace(
        chat_handler=None,
        chat_format="chat_template.default",
        metadata={"tokenizer.chat_template": "{{ raise_exception('bad') }}"},
        token_bos=lambda: -1,
        token_eos=lambda: -1,
    )
    manager = real_llama_cpp.LlamaManager()
    manager._llm = native
    with pytest.raises(ValueError, match="bad"):
        manager.prompt_token_count([{"role": "user", "content": "test"}])
    assert not manager._inference_lock.locked()


@pytest.fixture
def real_llama_cpp():
    global _REAL
    if _REAL is None:
        _REAL = _load_real_llama_cpp()
    return _REAL


class _FakeLLM:
    def __init__(self):
        self.completions = []

    def create_chat_completion(self, messages=None, max_tokens=1, temperature=0.0, **_kwargs):
        self.completions.append(
            {"messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        )
        return {"choices": [{"message": {"content": "ok"}}]}


def _make_manager(
    real_llama_cpp, *, started=True, llm=None, warm_up_on_load=True, monkeypatch=None
):
    manager = real_llama_cpp.LlamaManager.__new__(real_llama_cpp.LlamaManager)
    manager._started = started
    manager._llm = llm
    manager._inference_lock = threading.Lock()

    settings_fake = type("Model", (), {"warm_up_on_load": warm_up_on_load})()
    settings_container = type("Settings", (), {"model": settings_fake})()
    if monkeypatch is not None:
        monkeypatch.setattr(real_llama_cpp, "get_settings", lambda: settings_container)
    return manager


def test_warm_up_runs_short_completion_in_background(real_llama_cpp, monkeypatch):
    llm = _FakeLLM()
    manager = _make_manager(real_llama_cpp, llm=llm, monkeypatch=monkeypatch)
    manager._warm_up_async("qwen-heretic-q4km")

    deadline = time.time() + 5
    while not llm.completions and time.time() < deadline:
        time.sleep(0.01)

    assert llm.completions
    call = llm.completions[0]
    assert call["max_tokens"] == 1
    assert call["temperature"] == 0.0
    assert "Celsius" in call["messages"][0]["content"]


def test_warm_up_skipped_when_disabled(real_llama_cpp, monkeypatch):
    llm = _FakeLLM()
    manager = _make_manager(real_llama_cpp, llm=llm, warm_up_on_load=False, monkeypatch=monkeypatch)
    manager._warm_up_async("qwen-heretic-q4km")
    time.sleep(0.05)

    assert llm.completions == []


def test_warm_up_skipped_when_model_unloaded(real_llama_cpp, monkeypatch):
    manager = _make_manager(real_llama_cpp, started=True, llm=None, monkeypatch=monkeypatch)
    manager._warm_up_async("qwen-heretic-q4km")  # must not raise
    time.sleep(0.05)
    assert True


def test_warm_up_does_not_raise_on_failure(real_llama_cpp, monkeypatch):
    class _BoomLLM:
        def create_chat_completion(self, **_kwargs):
            raise RuntimeError("simulated warm-up failure")

    manager = _make_manager(real_llama_cpp, llm=_BoomLLM(), monkeypatch=monkeypatch)
    manager._warm_up_async("qwen-heretic-q4km")  # must not raise
    time.sleep(0.05)
    assert True


@pytest.mark.parametrize("streaming", [False, True])
def test_native_adapter_accepts_internal_context_and_releases_lock(real_llama_cpp, streaming):
    calls = []

    class NativeModel:
        def create_chat_completion(self, **kwargs):
            messages = kwargs["messages"]
            assert [i for i, message in enumerate(messages) if message["role"] == "system"] == [0]
            calls.append(messages)
            response = {"choices": [{"message": {"content": "ok"}}]}
            return iter([response]) if kwargs["stream"] else response

    manager = _make_manager(real_llama_cpp, llm=NativeModel())
    manager._current_model_id = "test-model"
    messages = [
        {"role": "system", "content": "Regras"},
        {"role": "system", "content": "Memória de trabalho"},
        {"role": "user", "content": "Liste documentos"},
        {"role": "system", "content": "Contexto tardio"},
    ]
    response = manager.create_chat_completion(messages=messages, stream=streaming)
    if streaming:
        assert len(list(response)) == 1
    else:
        assert response["choices"][0]["message"]["content"] == "ok"
    assert "Memória de trabalho" in calls[0][0]["content"]
    assert "Contexto tardio" not in calls[0][0]["content"]
    assert messages[1]["role"] == "system"
    assert manager._inference_lock.acquire(blocking=False)
    manager._inference_lock.release()


@pytest.mark.parametrize("streaming", [False, True])
@pytest.mark.parametrize("template_mode", ["mapping", "json", "custom_handler"])
def test_native_adapter_converts_saved_tool_calls_for_mapping_templates_only(
    real_llama_cpp, streaming, template_mode
):
    import json

    captured = []
    arguments = '{"caminho":"Matemática.pdf","linhas":500}'

    class NativeModel:
        metadata = {
            "tokenizer.chat_template": "{{ tool_call.arguments|items }}"
            if template_mode != "json"
            else "{{ tool_call.arguments|tojson }}"
        }
        chat_format = "chat_template.default"
        chat_handler = object() if template_mode == "custom_handler" else None

        def create_chat_completion(self, **kwargs):
            value = kwargs["messages"][2]["tool_calls"][0]["function"]["arguments"]
            captured.append(value)
            response = {"choices": [{"message": {"content": "ok"}}]}
            return iter([response]) if streaming else response

    native = NativeModel()
    manager = _make_manager(real_llama_cpp, llm=native)
    manager._current_model_id = "test-model"
    messages = [
        {"role": "system", "content": "Regras"},
        {"role": "user", "content": "Acesse documentos"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {
                    "id": "initial_document_catalog",
                    "type": "function",
                    "function": {"name": "ler_arquivo", "arguments": arguments},
                }
            ],
        },
        {"role": "tool", "tool_call_id": "initial_document_catalog", "content": "Fonte"},
    ]
    result = manager.create_chat_completion(messages=messages, stream=streaming)
    if streaming:
        list(result)
    assert captured == [json.loads(arguments) if template_mode == "mapping" else arguments]
    assert messages[2]["tool_calls"][0]["function"]["arguments"] == arguments
    assert manager._inference_lock.acquire(blocking=False)
    manager._inference_lock.release()


def test_invalid_saved_arguments_release_native_lock(real_llama_cpp):
    native = _FakeLLM()
    native.metadata = {"tokenizer.chat_template": "{{ tool_call.arguments|items }}"}
    native.chat_format = "chat_template.default"
    native.chat_handler = None
    manager = _make_manager(real_llama_cpp, llm=native)
    manager._current_model_id = "test-model"
    messages = [
        {
            "role": "assistant",
            "tool_calls": [
                {
                    "function": {"name": "ler_arquivo", "arguments": "[]"},
                }
            ],
        }
    ]
    with pytest.raises(ValueError, match="objeto JSON"):
        manager.create_chat_completion(messages=messages)
    assert not native.completions
    assert manager._inference_lock.acquire(blocking=False)
    manager._inference_lock.release()


def test_ml13_reports_loading_and_clears_state_after_success(real_llama_cpp, monkeypatch):
    from core.model_availability import passive_model_status

    entered, release = threading.Event(), threading.Event()
    manager = real_llama_cpp.LlamaManager()
    native = object()
    failures = []

    def fake_load(**_kwargs):
        entered.set()
        assert release.wait(3)
        manager._llm = native
        manager._started = True
        manager._current_model_id = "synthetic"
        return True

    monkeypatch.setattr(manager, "_start_unlocked", fake_load)

    def worker():
        try:
            manager.start(model_id="synthetic")
        except BaseException as exc:
            failures.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    try:
        assert entered.wait(2)
        state = passive_model_status(manager, requested_model_id="synthetic")
        assert state["state"] == "loading"
        assert state["busy"] is True
    finally:
        release.set()
        thread.join(3)
    assert not thread.is_alive()
    assert not failures
    assert manager.runtime_info()["loading"] is False
    assert manager.runtime_info()["loaded"] is True
    manager.stop()


def test_ml13_cancel_during_native_load_does_not_leave_model_resident(real_llama_cpp, monkeypatch):
    from core.model_availability import passive_model_status
    from core.operation_control import OperationCancelled

    entered, release, cancelled = threading.Event(), threading.Event(), threading.Event()
    manager = real_llama_cpp.LlamaManager()
    caught = []

    def fake_load(**_kwargs):
        entered.set()
        assert release.wait(3)
        manager._llm = object()
        manager._started = True
        manager._current_model_id = "synthetic"
        return True

    monkeypatch.setattr(manager, "_start_unlocked", fake_load)

    def worker():
        try:
            manager.start(model_id="synthetic", should_cancel=cancelled.is_set)
        except BaseException as exc:
            caught.append(exc)

    thread = threading.Thread(target=worker)
    thread.start()
    try:
        assert entered.wait(2)
        cancelled.set()
    finally:
        release.set()
        thread.join(3)
    assert not thread.is_alive()
    assert len(caught) == 1 and isinstance(caught[0], OperationCancelled)
    assert manager._llm is None
    assert manager.runtime_info()["loading"] is False
    assert manager.runtime_info()["last_load_error_type"] == "OperationCancelled"
    assert not manager._inference_lock.locked()
    assert (
        passive_model_status(manager, requested_model_id="synthetic")["state"] == "failed_to_load"
    )


def test_ml13_cancel_while_waiting_does_not_enter_native_loader(real_llama_cpp, monkeypatch):
    from core.operation_control import OperationCancelled

    manager = real_llama_cpp.LlamaManager()
    cancelled = threading.Event()
    called = []
    caught = []

    def forbidden_load(**_kwargs):
        called.append(True)
        return True

    monkeypatch.setattr(manager, "_start_unlocked", forbidden_load)
    manager._inference_lock.acquire()
    thread = threading.Thread(target=lambda: _start_and_capture(manager, cancelled, caught))
    thread.start()
    try:
        time.sleep(0.08)
        cancelled.set()
        thread.join(2)
    finally:
        manager._inference_lock.release()
    assert not thread.is_alive()
    assert len(caught) == 1 and isinstance(caught[0], OperationCancelled)
    assert not called
    assert manager.runtime_info()["loading"] is False


def _start_and_capture(manager, cancelled, caught):
    try:
        manager.start(model_id="synthetic", should_cancel=cancelled.is_set)
    except BaseException as exc:
        caught.append(exc)


def test_ml13_failed_load_preserves_previous_native_and_releases_lock(real_llama_cpp, monkeypatch):
    from core.model_availability import passive_model_status

    manager = real_llama_cpp.LlamaManager()
    native = object()
    manager._llm = native
    manager._started = True
    manager._current_model_id = "previous"

    def failing_load(**_kwargs):
        raise FileNotFoundError("private/path/not-exposed")

    monkeypatch.setattr(manager, "_start_unlocked", failing_load)
    with pytest.raises(FileNotFoundError):
        manager.start(model_id="new-model")
    assert manager._llm is native
    assert manager._current_model_id == "previous"
    assert manager.runtime_info()["loading"] is False
    assert not manager._inference_lock.locked()
    state = passive_model_status(manager, requested_model_id="new-model")
    assert state["state"] == "different_model_loaded"
    assert "private" not in str(state)
    manager.stop()


def test_ml13_expired_deadline_does_not_start_native_loader(real_llama_cpp, monkeypatch):
    from core.operation_control import OperationTimeoutError

    manager = real_llama_cpp.LlamaManager()
    called = []
    monkeypatch.setattr(manager, "_start_unlocked", lambda **_: called.append(True))
    with pytest.raises(OperationTimeoutError):
        manager.start(model_id="synthetic", deadline=time.monotonic() - 1)
    assert not called
    assert not manager._inference_lock.locked()
    assert manager.runtime_info()["loading"] is False


def test_ml13_partial_native_failure_is_released(real_llama_cpp, monkeypatch):
    manager = real_llama_cpp.LlamaManager()

    def fail_after_allocation(**_kwargs):
        manager._llm = object()
        manager._started = False
        raise RuntimeError("simulated post-constructor diagnostics")

    monkeypatch.setattr(manager, "_start_unlocked", fail_after_allocation)
    with pytest.raises(RuntimeError):
        manager.start(model_id="synthetic")
    assert manager._llm is None
    assert manager.runtime_info()["loading"] is False
    assert manager.runtime_info()["last_load_error_type"] == "RuntimeError"
    assert not manager._inference_lock.locked()


def test_llama_cache_guard_rejects_any_attached_cache_and_releases_backend(real_llama_cpp):
    """Diskcache remains vulnerable upstream; fail closed before inference."""
    from types import SimpleNamespace

    closed = []
    safe = SimpleNamespace(cache=None, close=lambda: closed.append("safe"))
    real_llama_cpp._reject_llama_cache(safe)
    real_llama_cpp._reject_llama_cache(SimpleNamespace())
    assert closed == []

    unsafe = SimpleNamespace(cache=object(), close=lambda: closed.append("unsafe"))
    with pytest.raises(RuntimeError, match="Cache de inferencia"):
        real_llama_cpp._reject_llama_cache(unsafe)
    assert closed == ["unsafe"]


def test_llama_cache_guard_fails_closed_even_if_native_close_fails(real_llama_cpp):
    from types import SimpleNamespace

    def cannot_close():
        raise OSError("synthetic close failure")

    unsafe = SimpleNamespace(cache=object(), close=cannot_close)
    with pytest.raises(RuntimeError, match="Cache de inferencia"):
        real_llama_cpp._reject_llama_cache(unsafe)


def test_llama_manager_refuses_preconfigured_cache_before_serving_prompts(
    real_llama_cpp, monkeypatch, tmp_path
):
    """A runtime guard complements static blocking of set_cache calls."""
    path = tmp_path / "synthetic.gguf"
    path.write_bytes(b"test data only")
    settings = type("Settings", (), {"llm_model": "synthetic"})()
    monkeypatch.setattr(real_llama_cpp, "get_settings", lambda: settings)
    monkeypatch.setattr("core.model_downloader.verify_registered_model", lambda *a: True)
    monkeypatch.setattr(real_llama_cpp, "get_model_by_id", lambda *a: None)
    monkeypatch.setattr(real_llama_cpp, "_gpu_offload_supported", lambda: False)
    closed = []

    class Native:
        def __init__(self, **kwargs):
            self.cache = object()

        def close(self):
            closed.append(True)

    monkeypatch.setattr(real_llama_cpp, "Llama", Native)
    manager = real_llama_cpp.LlamaManager()
    monkeypatch.setattr(manager, "_get_model_path", lambda *a: path)
    monkeypatch.setattr(manager, "_get_mmproj_path", lambda *a: None)
    with pytest.raises(RuntimeError, match="Cache de inferencia"):
        manager.start(model_id="synthetic", n_gpu_layers=0)
    assert closed == [True]
    assert manager._llm is None
    assert not manager._started


@pytest.mark.parametrize("endpoint", ("chat", "completion", "token_count"))
@pytest.mark.parametrize("close_fails", (False, True))
def test_cache_attached_after_load_is_rejected_before_inference(
    real_llama_cpp, endpoint, close_fails
):
    """Reject cache changes made after the successful native-load gate."""
    from types import SimpleNamespace

    called = []
    closed = []

    def close():
        closed.append(True)
        if close_fails:
            raise OSError("synthetic native-close failure")

    native = SimpleNamespace(
        cache=None,
        close=close,
        create_chat_completion=lambda **kwargs: called.append("chat"),
        create_completion=lambda **kwargs: called.append("completion"),
        chat_handler=None,
        chat_format="chat_template.default",
        metadata={},
    )
    manager = real_llama_cpp.LlamaManager()
    manager._llm = native
    manager._started = True
    manager._current_model_id = "synthetic"
    # Simulate a component attaching a forbidden cache after load.
    native.cache = object()

    with pytest.raises(RuntimeError, match="Cache de inferencia"):
        if endpoint == "chat":
            manager.create_chat_completion(messages=[{"role": "user", "content": "fixture"}])
        elif endpoint == "completion":
            manager.create_completion(prompt="fixture")
        else:
            manager.prompt_token_count([{"role": "user", "content": "fixture"}])

    assert called == []
    assert closed == [True]
    assert manager._llm is None
    assert not manager._started
    assert manager._current_model_id is None
    assert manager._chat_handler is None
    assert not manager._inference_lock.locked()
    manager.stop()
    assert closed == [True]  # No second close after rejection.


def test_warmup_refuses_cache_attached_after_load(real_llama_cpp, monkeypatch):
    """The background warm-up must not bypass the request-time guard."""
    from types import SimpleNamespace

    closed = threading.Event()
    called = []
    native = SimpleNamespace(
        cache=object(),
        close=closed.set,
        create_chat_completion=lambda **kwargs: called.append(True),
    )
    monkeypatch.setattr(
        real_llama_cpp,
        "get_settings",
        lambda: SimpleNamespace(model=SimpleNamespace(warm_up_on_load=True)),
    )
    manager = real_llama_cpp.LlamaManager()
    manager._llm = native
    manager._started = True
    manager._current_model_id = "synthetic"
    manager._warm_up_async("synthetic")
    assert closed.wait(3), "the warm-up guard was not reached"
    assert called == []
    assert manager._llm is None
    assert not manager._started
    assert not manager._inference_lock.locked()
