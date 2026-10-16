"""Redação longa preserva contexto, evidência, orçamento e cancelamento."""

import pytest

from ai.response_continuation import complete_response_stream
from core.operation_control import OperationCancelled, OperationTimeoutError
from core.response_budget import agent_response_tokens, continuation_token_limit
from core.settings import Settings


class Model:
    def __init__(self, scripts):
        self.scripts = scripts
        self.calls = []
        self.closed = 0
        self.context = 4096
        self.prompt_size = 64

    def runtime_info(self):
        return {"effective_context": self.context}

    def prompt_token_count(self, *args, **kwargs):
        return self.prompt_size

    def create_chat_completion(self, **kwargs):
        spec = self.scripts[len(self.calls)]
        self.calls.append(kwargs)
        if isinstance(spec, BaseException):
            raise spec

        def stream():
            try:
                for content in spec[0]:
                    if isinstance(content, BaseException):
                        raise content
                    yield {
                        "choices": [
                            {
                                "delta": content
                                if isinstance(content, dict)
                                else {"content": content}
                            }
                        ]
                    }
                yield {"choices": [{"delta": {}, "finish_reason": spec[1]}]}
            finally:
                self.closed += 1

        return stream()


def options():
    return {
        "messages": [{"role": "user", "content": "ACESSE ESTOQUE e faça uma análise"}],
        "max_tokens": 256,
        "tools": [{"type": "function", "function": {"name": "listar_estoque"}}],
        "tool_choice": "auto",
        "stream": True,
    }


def consume(model, **kwargs):
    chunks = list(
        complete_response_stream(model, options(), total_tokens=768, num_ctx=4096, **kwargs)
    )
    return "".join(c["choices"][0]["delta"].get("content", "") for c in chunks), chunks[-1][
        "choices"
    ][0].get("finish_reason")


def test_continuation_joins_split_sentence_without_extra_newlines_or_tools():
    model = Model([(["Verifique se os valores estão "], "length"), (["corretos.\nFim."], "stop")])
    text, finish = consume(model)
    assert text == "Verifique se os valores estão corretos.\nFim." and finish == "stop"
    assert len(model.calls) == model.closed == 2
    assert "tools" not in model.calls[1] and "tool_choice" not in model.calls[1]
    assert model.calls[1]["allow_reasoning"] is False
    assert model.calls[1]["messages"][:-2] == options()["messages"]


@pytest.mark.parametrize(
    "content",
    [
        {"tool_calls": [{"function": {"name": "listar_estoque"}}]},
        {"content": "<tool_call> incompleta"},
        {"content": "<think>pensamento sem fim"},
    ],
)
def test_incomplete_tools_and_reasoning_are_never_automatically_replayed(content):
    model = Model([([content], "length")])
    _, finish = consume(model)
    assert finish == "length" and len(model.calls) == 1


def test_continuation_never_executes_new_tool_deltas():
    model = Model(
        [
            (["Parcial."], "length"),
            ([{"tool_calls": [{"function": {"name": "movimentar_estoque"}}]}], "tool_calls"),
        ]
    )
    text, finish = consume(model)
    assert text == "Parcial." and finish == "length"


def test_repetition_stops_without_publishing_duplicate_text():
    model = Model([(["Texto anterior."], "length"), (["Texto", " anterior."], "length")])
    text, finish = consume(model)
    assert text == "Texto anterior." and finish == "length"
    assert len(model.calls) == model.closed == 2


def test_three_segments_are_a_hard_bound():
    model = Model([(["A."], "length"), (["B."], "length"), (["C."], "length")])
    text, finish = consume(model)
    assert text == "A.B.C." and finish == "length" and len(model.calls) == 3


def test_insufficient_context_preserves_partial_answer_without_dropping_evidence():
    model = Model([(["Parcial."], "length")])
    model.context, model.prompt_size = 1024, 1000
    text, finish = consume(model)
    assert text == "Parcial." and finish == "length" and len(model.calls) == 1


@pytest.mark.parametrize("error", [RuntimeError("offline"), OperationTimeoutError()])
def test_failure_on_continuation_closes_prior_stream_and_preserves_progress(error):
    model = Model([(["Parcial."], "length"), error])
    if isinstance(error, OperationTimeoutError):
        with pytest.raises(OperationTimeoutError):
            consume(model)
    else:
        text, finish = consume(model)
        assert text == "Parcial." and finish == "length"
    assert model.closed == 1


def test_cancellation_between_segments_does_not_start_another_model_call():
    model = Model([(["Parcial."], "length")])
    kwargs = options()
    kwargs["should_cancel"] = lambda: model.closed > 0
    with pytest.raises(OperationCancelled):
        list(complete_response_stream(model, kwargs, total_tokens=768, num_ctx=4096))
    assert len(model.calls) == model.closed == 1


def test_empty_continuation_cannot_mark_the_partial_answer_complete():
    model = Model([(["Parcial."], "length"), ([], "stop")])
    text, finish = consume(model)
    assert text == "Parcial." and finish == "length" and model.closed == 2


def test_failure_while_streaming_continuation_keeps_partial_text_without_retry():
    model = Model([(["Parcial."], "length"), ([" Mais.", RuntimeError("synthetic")], "stop")])
    text, finish = consume(model)
    assert text == "Parcial. Mais." and finish == "length" and model.closed == 2


def test_total_ceiling_also_caps_the_initial_call():
    model = Model([(["Fim."], "stop")])
    list(complete_response_stream(model, options(), total_tokens=128, num_ctx=4096))
    assert model.calls[0]["max_tokens"] == 128


def test_inventory_analysis_gets_detailed_budget_but_simple_reads_do_not(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path)
    assert (
        agent_response_tokens(
            "ACESSE ESTOQUE, confira meu estoque, identifique os produtos que estão acabando e prepare uma sugestão de compra com base nas vendas dos últimos 30 dias",
            cfg,
        )
        == 3072
    )
    assert agent_response_tokens("Acesse estoque e liste os itens", cfg) == 1536
    assert continuation_token_limit(cfg, 3072) == 8192
    cfg.agent.chat_max_tokens = 512
    assert agent_response_tokens("Faça uma análise do estoque", cfg) == 512
    assert continuation_token_limit(cfg, 512) == 512


def test_react_wiring_finishes_prose_without_repeating_the_tool(monkeypatch, tmp_path):
    from types import SimpleNamespace

    from ai import react
    from ai.tools import REGISTRO_FERRAMENTAS

    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    cfg.agent.reflection_enabled = False
    cfg.agent.explicit_module_access = False
    model = Model(
        [
            (
                [
                    {
                        "tool_calls": [
                            {
                                "index": 0,
                                "id": "call_1",
                                "function": {"name": "informacoes_sistema", "arguments": "{}"},
                            }
                        ]
                    }
                ],
                "tool_calls",
            ),
            (["Análise concluída: os parâmetros estão "], "length"),
            (["corretos."], "stop"),
        ]
    )
    manager = SimpleNamespace(
        route_and_invoke=lambda *a, **kw: ("generic-local", model),
        get_last_decision=lambda: None,
        get_current_complexity=lambda: "complex",
    )
    monkeypatch.setattr(react, "get_settings", lambda: cfg)
    monkeypatch.setattr(react, "get_multi_model_manager", lambda: manager)
    monkeypatch.setattr(react, "_agenda_prompt_context", lambda: "")
    monkeypatch.setattr(
        react,
        "_filtrar_ferramentas",
        lambda *a, **kw: [t for t in REGISTRO_FERRAMENTAS if t.nome == "informacoes_sistema"],
    )
    actions = []
    monkeypatch.setattr(
        react,
        "executar_ferramenta",
        lambda name, args, **kw: actions.append(name) or "Parâmetros corretos.",
    )
    result, _ = react.loop_react(
        {"pergunta": "Analise detalhadamente o sistema", "memorias_ativas": False}
    )
    assert "os parâmetros estão corretos." in result
    assert "incompleta" not in result
    assert actions == ["informacoes_sistema"] and len(model.calls) == 3
