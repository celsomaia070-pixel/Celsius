"""Perguntas gerais usam uma chamada e preservam continuidade e interrupção."""

from types import SimpleNamespace
from importlib import import_module

import pytest

from core.operation_control import OperationCancelled, OperationTimeoutError
from core.settings import Settings
from core.turn_metrics import TurnMetrics, bind_metrics
from core.turn_routing import plan_turn


@pytest.fixture
def general(tmp_path, monkeypatch):
    import ai.engine as engine
    import ai.general_response as response

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr(response, "get_settings", lambda: settings)
    monkeypatch.setattr(engine, "get_settings", lambda: settings)
    calls, closed = [], []
    state = {"pieces": ["Resposta do modelo."], "brief": True, "finish": "stop"}

    class Model:
        def runtime_info(self):
            return {"effective_context": state.get("context")}

        def prompt_token_count(self, messages, **kw):
            counter = state.get("counter")
            return counter(messages) if counter else None

        def supports_brief_template(self):
            return state["brief"]

        def create_chat_completion(self, **kwargs):
            calls.append(kwargs)
            try:
                for text in state["pieces"]:
                    if isinstance(text, BaseException):
                        raise text
                    yield {
                        "choices": [
                            {"delta": text if isinstance(text, dict) else {"content": text}}
                        ]
                    }
                yield {"choices": [{"delta": {}, "finish_reason": state["finish"]}]}
            finally:
                closed.append(True)

    manager = SimpleNamespace(
        route_and_invoke=lambda *a, **kw: ("generic-local", Model()),
        get_last_decision=lambda: None,
    )
    monkeypatch.setattr(response, "get_multi_model_manager", lambda: manager)

    def forbidden(*a, **kw):
        pytest.fail("Pergunta geral entrou em agentes, ferramentas ou fontes privadas")

    for target in (
        "ai.engine.loop_react",
        "ai.engine.executar_comando",
        "ai.task_runtime.handle_task_command",
        "core.memory.buscar_memorias",
        "ai.rag.buscar_contexto",
        "ai.agents.classificar_tarefa",
        "ai.react._filtrar_ferramentas",
        "core.embeddings.try_get_sentence_transformer",
        "ai.tools.executar_ferramenta",
    ):
        module, name = target.rsplit(".", 1)
        monkeypatch.setattr(import_module(module), name, forbidden)
    return engine, response, settings, state, calls, closed


def test_full_document_summary_cannot_complete_from_partial_preview(general):
    _, response, _, _, _, _ = general
    metrics = TurnMetrics()
    document = "PDF: 120 paginas\nPaginas amostradas: 1, 60, 120\nTrechos fictícios."
    with bind_metrics(metrics):
        result = response.answer_general(
            {
                "pergunta": "Resuma o PDF completo",
                "_read_only_document_excerpt": document,
            }
        )
    assert metrics.response_state == "incomplete"
    assert "resumo integral solicitado não foi concluído" in result


def test_detailed_answer_reserves_output_and_reports_numeric_budget(general):
    engine, _, _, state, calls, _ = general
    state.update(context=4096, counter=lambda messages: 1100)
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        engine.gerar_resposta({"pergunta": "Explique detalhadamente byte"})
    assert calls[0]["max_tokens"] == 2932
    assert metrics.response_budget["count_source"] == "native_template"
    assert metrics.response_budget["context_tokens"] == 4096
    assert metrics.response_budget["requested_output_tokens"] == 3072
    assert "byte" not in str(metrics.public_dict())


def test_old_history_yields_space_to_recent_correction_and_output(general):
    engine, _, _, state, calls, _ = general
    state.update(context=4096, counter=lambda messages: 300 * len(messages))
    history = [
        {"role": role, "content": f"{i}: " + ("Corrigindo: oito bits." if i == 8 else "exemplo")}
        for i in range(10)
        for role in ["user" if i % 2 == 0 else "assistant"]
    ]
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        engine.gerar_resposta({"pergunta": "Explique isso em detalhes", "historico": history})
    assert any("Corrigindo: oito bits." in m["content"] for m in calls[0]["messages"])
    assert metrics.response_budget["history_messages_removed"] > 0
    assert calls[0]["messages"][-1]["role"] == "user"


def test_no_inference_when_current_request_does_not_fit(general):
    engine, _, _, state, calls, _ = general
    state.update(context=1024, counter=lambda messages: 1000)
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        result = engine.gerar_resposta({"pergunta": "Explique isso em detalhes"})
    assert "Contexto muito longo" in result and not calls
    assert metrics.response_state == "incomplete"


@pytest.mark.parametrize(
    "question",
    [
        "Por que o céu é azul?",
        "Olá, explique energia solar!",
        "Como funciona um estoque?",
        "Explique detalhadamente a diferença entre bit e byte.",
        "Defina memória RAM.",
    ],
)
def test_general_uses_one_call_without_tools_or_private_sources(general, question):
    engine, _, _, _, calls, closed = general
    metrics = TurnMetrics()
    chunks = []
    with bind_metrics(metrics):
        result = engine.gerar_resposta({"pergunta": question}, fn_chunk=chunks.append)
    assert result == "Resposta do modelo." == "".join(chunks)
    assert len(calls) == len(closed) == 1
    assert "tools" not in calls[0]
    if question.startswith("Defina"):
        assert calls[0]["allow_reasoning"] is False
    else:
        assert "allow_reasoning" not in calls[0]
    assert "response_prepare" in metrics.phases
    assert "tool_selection" not in metrics.phases


def test_general_keeps_followup_and_user_correction(general):
    engine, _, _, _, calls, _ = general
    history = [
        {"role": "user", "content": "Explique byte."},
        {"role": "assistant", "content": "Um byte possui 16 bits."},
        {"role": "user", "content": "Corrigindo: um byte possui oito bits."},
        {"role": "assistant", "content": "Sim, oito bits."},
    ]
    engine.gerar_resposta({"pergunta": "E qual deles é maior?", "historico": history})
    messages = calls[0]["messages"]
    assert messages[0]["role"] == "system"
    assert all(m["role"] != "system" for m in messages[1:])
    assert any(m["content"] == "Corrigindo: um byte possui oito bits." for m in messages)
    assert "Continuidade da conversa" in messages[0]["content"]
    assert messages[-1]["content"].count("E qual deles é maior?") == 1


def test_brief_is_per_turn_not_default(general):
    engine, _, _, _, calls, _ = general
    engine.gerar_resposta({"pergunta": "Em uma frase, o que é um byte?"})
    assert calls[0]["allow_reasoning"] is False
    engine.gerar_resposta({"pergunta": "Explique a representação binária passo a passo."})
    assert "allow_reasoning" not in calls[1]


def test_simple_definition_skips_prolonged_reasoning_without_fixed_response(general):
    engine, _, _, _, calls, _ = general
    assert engine.gerar_resposta({"pergunta": "O que é um byte?"}) == "Resposta do modelo."
    assert calls[0]["allow_reasoning"] is False
    engine.gerar_resposta({"pergunta": "Compare bit e byte e demonstre as conversões."})
    assert "allow_reasoning" not in calls[1]


@pytest.mark.parametrize(
    "question",
    [
        "TAREFA: Explique energia solar",
        "Acesse agenda e liste todos os compromissos",
        "Acesse documentos e gere uma prova",
        "Pesquise notícias de IA",
        "Gere um PDF de estoque",
    ],
)
def test_operational_requests_do_not_become_general(question):
    assert not plan_turn(question).general_answer


def test_cancel_before_and_during_generation_closes_stream(general):
    engine, _, _, state, calls, closed = general
    with pytest.raises(OperationCancelled):
        engine.gerar_resposta({"pergunta": "Explique energia solar"}, should_cancel=lambda: True)
    assert not calls
    state["pieces"] = ["Primeiro trecho. ", "Segundo trecho."]
    cancel = []
    with pytest.raises(OperationCancelled):
        engine.gerar_resposta(
            {"pergunta": "Explique energia solar"},
            fn_chunk=lambda chunk: cancel.append(chunk),
            should_cancel=lambda: bool(cancel),
        )
    assert cancel == ["Primeiro trecho. "] and closed == [True]


def test_timeout_is_not_downgraded_to_success(general):
    engine, _, _, state, _, closed = general
    state["pieces"] = [OperationTimeoutError("Prazo encerrado")]
    with pytest.raises(OperationTimeoutError):
        engine.gerar_resposta({"pergunta": "Explique energia solar"})
    assert closed == [True]


@pytest.mark.parametrize(
    "pieces",
    [
        ["<thi", "nk>raciocínio privado", "</think>", "Resposta pública."],
        ["<think>raciocínio sem fechamento"],
        ["Texto público. <tool", "_call>", "segredo"],
        ["Texto público. <TOOL", "_CALL>", "segredo"],
        ["Texto público. <|im_", "start|>", "segredo"],
        [{"tool_calls": [{"function": {"name": "listar_estoque", "arguments": "{}"}}]}],
    ],
)
def test_internal_text_or_calls_never_execute_or_leak(general, pieces):
    engine, _, _, state, _, closed = general
    state["pieces"] = pieces
    chunks = []
    result = engine.gerar_resposta({"pergunta": "Explique energia solar"}, fn_chunk=chunks.append)
    visible = "".join(chunks)
    assert visible.strip() == result and closed == [True]
    assert all(secret not in visible for secret in ("raciocínio", "segredo", "<tool", "<|im_"))
    assert result


def test_no_progress_and_length_are_reported(general):
    engine, _, _, state, calls, closed = general
    state["pieces"] = ["x"] * 80
    assert "repetição sem progresso" in engine.gerar_resposta(
        {"pergunta": "Explique energia solar"}
    )
    state["pieces"], state["finish"] = ["Resposta parcial."], "length"
    assert "incompleta" in engine.gerar_resposta({"pergunta": "Explique energia solar"})
    assert len(calls) == len(closed) == 3


def test_general_answer_continues_only_when_truncated_without_loading_tools(general):
    engine, _, _, state, calls, closed = general

    class Segments:
        def __iter__(self):
            state["finish"] = "length" if len(calls) == 1 else "stop"
            return iter(["Explicação " if len(calls) == 1 else "concluída."])

    state["pieces"] = Segments()
    result = engine.gerar_resposta({"pergunta": "Explique energia solar"})
    assert result == "Explicação concluída."
    assert len(calls) == len(closed) == 2
    assert all("tools" not in call for call in calls)


def test_failure_closes_stream_and_next_request_works(general):
    engine, _, _, state, calls, closed = general
    state["pieces"] = ["Parcial. ", RuntimeError("Falha de geração")]
    assert "Falha de geração" in engine.gerar_resposta({"pergunta": "Explique energia solar"})
    state["pieces"] = ["Nova resposta."]
    assert engine.gerar_resposta({"pergunta": "Explique energia solar"}) == "Nova resposta."
    assert len(calls) == len(closed) == 2


def test_read_only_worker_never_falls_back_to_model(general):
    engine, _, _, _, calls, _ = general
    with pytest.raises(PermissionError, match="consulta local"):
        engine.gerar_resposta({"pergunta": "Explique energia solar", "_local_read_only": True})
    assert not calls


@pytest.mark.parametrize(
    "pieces,finish,expected",
    [
        (["Resposta."], "stop", "complete"),
        (["Parcial."], "length", "incomplete"),
        (["Parcial."], None, "incomplete"),
        (["x"] * 80, "stop", "incomplete"),
        ([RuntimeError("Falha")], "stop", "error"),
        (["<think>privado"], "stop", "no_visible_answer"),
    ],
)
def test_response_outcome_is_structured_and_contains_no_content(general, pieces, finish, expected):
    engine, _, _, state, _, _ = general
    state.update(pieces=pieces, finish=finish)
    metrics = TurnMetrics()
    with bind_metrics(metrics):
        engine.gerar_resposta({"pergunta": "Explique energia solar"})
    assert metrics.public_dict()["response_state"] == expected
    assert "privado" not in str(metrics.public_dict())


@pytest.mark.parametrize("mode", ["natural", "tecnico", "relatorio"])
@pytest.mark.parametrize("detail", ["conciso", "equilibrado", "detalhado"])
def test_compact_preferences_keep_mode_depth_and_uncertainty(general, mode, detail):
    engine, _, settings, _, calls, _ = general
    settings.response.mode, settings.response.detail_level = mode, detail
    engine.gerar_resposta({"pergunta": "Explique a representação binária."})
    text = calls[0]["messages"][-1]["content"]
    compact = settings.response.prompt_context(compact=True)
    assert compact in text and mode in compact and detail in compact
    assert "incertezas" in compact and "histórico" in compact and "exemplos" in compact
    assert len(compact) < len(settings.response.prompt_context()) / 2
    assert "allow_reasoning" not in calls[0]
