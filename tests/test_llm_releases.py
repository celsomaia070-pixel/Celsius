"""Release gates protect the active runtime from unsafe model updates."""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.config import get_model_by_id
from core.model_catalog import DEFAULT_LLM_MODEL, get_model_spec
from core.model_releases import get_release, model_releases, read_releases, reasoning_stream_enabled
from core.model_router import get_model_profile, model_start_kwargs
from core.model_tool_protocols import adapt_tool_response, gemma_tool_calls, qwen_tool_calls
from core.operation_control import OperationCancelled


def test_default_is_9b_and_every_release_has_matching_artifacts_and_capabilities():
    assert DEFAULT_LLM_MODEL == "qwen3.5-9b-q4km"
    for release in model_releases():
        artifact, spec, profile = (
            get_model_by_id(release.id),
            get_model_spec(release.id),
            get_model_profile(release.id),
        )
        assert artifact.sha256 == release.sha256 and artifact.revision == release.revision
        assert artifact.mmproj_sha256 == release.mmproj_sha256
        assert profile.supports_vision and profile.supports_tools
        assert spec.has("vision") and spec.has("chat")


@pytest.mark.parametrize("requested,enabled", [(None, False), (False, False), (True, True)])
def test_new_reasoning_capability_does_not_hide_brief_answers(requested, enabled):
    assert reasoning_stream_enabled("qwen3.5-9b-q4km", requested, legacy_default=True) is enabled
    assert reasoning_stream_enabled(
        "deepseek-r1-distill-qwen-7b-q4km", requested, legacy_default=True
    )


@pytest.mark.parametrize(
    "field,value",
    [
        ("sha256", ""),
        ("mmproj_sha256", "a" * 63),
        ("revision", "main"),
        ("filename", "../model.gguf"),
        ("filename", r"C:\model.gguf"),
        ("adapter", "download-and-exec"),
        ("tool_protocol", "python"),
        ("max_batch", 1024),
        ("default_n_ctx", 10**9),
        ("image_tokens", 10000),
    ],
)
def test_rejects_unversioned_unsupported_or_unsafe_release(tmp_path, field, value):
    from core.json_persistence import atomic_write_json

    data = json.loads(Path("core/llm_releases.json").read_text(encoding="utf-8"))
    data["models"][0][field] = value
    path = tmp_path / "releases.json"
    atomic_write_json(path, data)
    with pytest.raises(ValueError):
        read_releases(path)


def test_explicit_batch_is_clamped_consistently_but_legacy_models_keep_their_settings():
    cfg = SimpleNamespace(model=SimpleNamespace(n_batch=2048, model_fields_set={"n_batch"}))
    assert model_start_kwargs("gemma4-e4b-q4_0", settings=cfg)["n_batch"] == 512
    assert model_start_kwargs("qwen3.5-9b-q4km", settings=cfg)["n_batch"] == 512
    assert model_start_kwargs("qwen3-8b-q4km", settings=cfg)["n_batch"] == 2048


def test_native_tool_protocol_preserves_nested_data_and_never_evaluates_strings():
    text = '<|tool_call>call:buscar{query:<|"|>São José: ",{}<|"|>,opcoes:{paginas:[1,2],ativo:true}}<tool_call|>'
    calls = gemma_tool_calls(text, {"buscar"})
    args = json.loads(calls[0]["function"]["arguments"])
    assert args == {"query": 'São José: ",{}', "opcoes": {"paginas": [1, 2], "ativo": True}}
    assert gemma_tool_calls("Apenas uma resposta.", {"buscar"}) == []


@pytest.mark.parametrize(
    "text",
    [
        "<|tool_call>call:excluir{x:1}<tool_call|>",
        "<|tool_call>call:buscar{x:1,x:2}<tool_call|>",
        '<|tool_call>call:buscar{x:__import__("os")}<tool_call|>',
        '<|tool_call>call:buscar{x:<|"|>incompleto}<tool_call|>',
        "<|tool_call>call:buscar{x:NaN}<tool_call|>",
    ],
)
def test_invalid_or_unoffered_native_calls_fail_closed(text):
    with pytest.raises(ValueError):
        gemma_tool_calls(text, {"buscar"})


def test_qwen_xml_typed_arguments_and_duplicate_key_rejection():
    text = "<tool_call><function=buscar><parameter=query>prazo</parameter><parameter=limite>3</parameter></function></tool_call>"
    assert json.loads(qwen_tool_calls(text, {"buscar"})[0]["function"]["arguments"]) == {
        "query": "prazo",
        "limite": 3,
    }
    with pytest.raises(ValueError):
        qwen_tool_calls(
            text.replace("</function>", "<parameter=limite>9</parameter></function>"), {"buscar"}
        )


def test_stream_tool_conversion_preserves_original_response_and_closes_native_iterator():
    tools = [{"type": "function", "function": {"name": "buscar"}}]
    closed = []

    def stream():
        try:
            for part in ["<|tool_call>call:bus", 'car{query:<|"|>prazo<|"|>}<tool_call|>']:
                yield {"choices": [{"index": 0, "delta": {"content": part}, "finish_reason": None}]}
        finally:
            closed.append(True)

    result = list(adapt_tool_response(stream(), tools, protocol="gemma4", stream=True))
    assert result[-1]["choices"][0]["finish_reason"] == "tool_calls"
    assert result[0]["choices"][0]["delta"]["tool_calls"][0]["function"]["name"] == "buscar"
    assert closed == [True]
    response = {"choices": [{"message": {"content": "Sem chamada"}, "finish_reason": "stop"}]}
    original = copy.deepcopy(response)
    assert adapt_tool_response(response, tools, protocol="gemma4", stream=False) == original
    assert response == original


def test_buffered_tool_stream_checks_cancellation_between_native_chunks():
    closed = []

    def stream():
        try:
            yield {"choices": [{"delta": {"content": "texto"}}]}
            pytest.fail("Cancellation must stop before another native token")
        finally:
            closed.append(True)

    response = adapt_tool_response(
        stream(), [], protocol="gemma4", stream=True, should_cancel=lambda: True
    )
    with pytest.raises(OperationCancelled):
        next(response)
    assert closed == [True]


def test_null_tool_history_content_is_normalized_without_changing_saved_messages():
    from core.model_messages import normalize_model_messages

    messages = [{"role": "assistant", "content": None, "tool_calls": []}]
    assert normalize_model_messages(messages)[0]["content"] == ""
    assert messages[0]["content"] is None
