"""Template conversion must leave OpenAI checkpoints and tool execution unchanged."""

import copy
import json

import pytest

from core.model_messages import normalize_model_messages, template_requires_argument_mapping


@pytest.mark.parametrize(
    "template",
    [
        "{% for name,value in tool_call.arguments|items %}",
        "{% for name,value in tool_call.function.arguments | items %}",
        "{% for name,value in function['arguments'].items() %}",
        '{% for name,value in function["arguments"] | items %}',
    ],
)
def test_detects_argument_object_iteration(template):
    assert template_requires_argument_mapping(template)


@pytest.mark.parametrize(
    "template",
    ["", "{{ tool_call.arguments }}", "{{ tool_call.arguments|tojson }}", "{{ parameters|items }}"],
)
def test_templates_without_argument_iteration_remain_unchanged(template):
    assert not template_requires_argument_mapping(template)


@pytest.mark.parametrize(
    "arguments",
    [
        "{}",
        '{"caminho":"Matemática.pdf","linhas":500,"opcoes":{"paginas":[1,2]}}',
        {"query": "lógica"},
    ],
)
def test_converts_saved_arguments_without_mutating_history(arguments):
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
                    "function": {
                        "name": "listar_documentos_rag",
                        "arguments": arguments,
                    },
                }
            ],
        },
        {"role": "tool", "tool_call_id": "initial_document_catalog", "content": "Fonte"},
    ]
    original = copy.deepcopy(messages)
    result = normalize_model_messages(messages, tool_arguments_as_mapping=True)
    expected = json.loads(arguments) if isinstance(arguments, str) else arguments
    assert result[2]["tool_calls"][0]["function"]["arguments"] == expected
    assert result[2]["tool_calls"][0]["id"] == result[3]["tool_call_id"]
    assert normalize_model_messages(result, tool_arguments_as_mapping=True) == result
    result[2]["tool_calls"][0]["function"]["arguments"]["extra"] = True
    assert messages == original
    assert normalize_model_messages(messages)[2]["tool_calls"] == original[2]["tool_calls"]


@pytest.mark.parametrize(
    "arguments", ["not json", "", "null", "[]", "true", "3", '"text"', [], None]
)
def test_invalid_arguments_are_rejected_without_replacing_them_with_empty_object(arguments):
    message = {
        "role": "assistant",
        "tool_calls": [{"function": {"name": "ler_arquivo", "arguments": arguments}}],
    }
    with pytest.raises(ValueError, match="Argumentos de ferramenta no histórico"):
        normalize_model_messages([message], tool_arguments_as_mapping=True)
    assert message["tool_calls"][0]["function"]["arguments"] == arguments
