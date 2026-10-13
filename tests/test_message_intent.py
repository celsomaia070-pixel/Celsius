"""Contratos de roteamento usados pelo desktop, web e WhatsApp."""

import pytest

from core.message_intent import classify_intent, normalize_text
from core.quick_response import quick_response


@pytest.fixture
def actual_agents(monkeypatch):
    # A suíte simula `ai.agents` no geral; aqui usa o classificador real e barato.
    import importlib.util
    import sys
    from pathlib import Path

    spec = importlib.util.spec_from_file_location(
        "intent_agents_test", Path(__file__).parents[1] / "ai/agents.py"
    )
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "text",
    [
        "quem é voce?",
        "quem é voce e o que voce pode realizar?",
        "QUEM É VOCÊ?!",
        "  TAREFA : Quem e voce? ",
        "olá me diga as suas capacidades",
        "Olá, quais são suas capacidades?",
        "TAREFA: OLÁ! ME DIGA AS SUAS CAPACIDADES...",
        "Oi, o que você sabe fazer?",
        "TAREFA: Boa tarde",
        "Olá Celsius, tudo bem?",
    ],
)
def test_meta_requests_are_cheap_even_from_old_clients(text):
    assert classify_intent(text).kind == "conversation"
    assert quick_response(text)


@pytest.mark.parametrize(
    "text,kind",
    [
        ("Olá, consulte meu estoque", "tools"),
        ("olá consulte meu estoque!", "tools"),
        ("Boa tarde, quais documentos eu tenho?", "tools"),
        ("Pesquise a previsão do tempo em Marília SP", "tools"),
        ("Olá, quais são suas capacidades e consulte meu estoque", "tools"),
        ("TAREFA: Olá, consulte meu estoque", "task"),
        ("Gere um relatório de estoque", "task"),
        ("Olá, preencha meu documento Word", "task"),
        ("Quem é você e gere um relatório", "task"),
        ("Explique energia solar", "general"),
        ("Defina memória RAM.", "general"),
        ("Conceitue memória virtual", "general"),
        ("O que é um estoque?", "general"),
        ("Olá, como funciona um PDF?", "general"),
        ("TAREFA: Explique energia solar", "task"),
        ("AUTORIZAR ABC123", "control"),
        ("CANCELAR TAREFA abcdef123456", "control"),
        ("RETOMAR abcdef123456", "control"),
    ],
)
def test_complete_request_decides_routing(text, kind):
    assert classify_intent(text).kind == kind
    assert quick_response(text) is None


def test_attachment_never_disappears_behind_a_greeting():
    assert classify_intent("Olá", has_attachment=True).operational
    assert quick_response("Olá", has_attachment=True) is None


def test_normalization_is_accent_and_punctuation_independent():
    assert normalize_text("Olá! Previsão: MARÍLIA/SP?") == "ola previsao marilia sp"


def test_context_is_only_requested_when_relevant():
    general = classify_intent("Explique energia solar")
    assert not general.needs_memory and not general.needs_rag
    local = classify_intent("Resuma os documentos indexados do meu aluno")
    assert not local.needs_memory and local.needs_rag
    assert not classify_intent("Resuma este documento", has_attachment=True).needs_rag
    assert not classify_intent("Consulte meu estoque").needs_memory
    assert classify_intent("Quem sou eu?").needs_memory


@pytest.mark.parametrize(
    "text",
    [
        "O que já está armazenado aqui?",
        "Me mostra o que tem guardado no sistema",
        "Tem alguma coisa arquivada que eu possa ver?",
        "Quando é o meu próximo compromisso?",
        "Me ajuda a montar um código que resolva X",
        "Quero ver o panorama das vendas",
        "O que você sabe sobre o que já conversamos?",
        "Preciso do material guardado no computador",
    ],
)
def test_local_paraphrases_reach_tools_instead_of_general_chat(text):
    assert classify_intent(text).operational


@pytest.mark.parametrize(
    "text",
    [
        "escreva uma função python que inverte uma string",
        "me ajude a refatorar este código",
        "quantos parafusos temos?",
        "quais informações o sistema tem sobre esta máquina?",
        "descubra informações atuais sobre o mercado de energia solar",
        "liste as pastas do diretório de trabalho",
        "qual o saldo do item 123?",
        "qual o IP desta máquina?",
        "tente consultar o webhook que sempre falha",
        "o que eu disse sobre João?",
    ],
)
def test_missing_operational_requests_are_not_general_chat(text):
    assert classify_intent(text).operational


@pytest.mark.parametrize(
    "text,brief",
    [
        ("Explique em duas frases por que o céu é azul", True),
        ("Quanto é 2 + 2? Responda somente com o resultado", True),
        ("Responda apenas o número: 2 + 2", True),
        ("Demonstre passo a passo e responda brevemente", False),
        ("Responda em uma frase curta: o que é um bit na computação?", True),
        ("TAREFA: Responda em 1 frase: o que é um bit?", False),
        ("Explique numa frase o que é uma variável.", True),
        ("O que é uma variável? Responda em apenas uma frase.", True),
        ("Em uma frase, demonstre passo a passo o teorema.", False),
        ("Acesse estoque e gere um relatório em uma frase.", False),
        ("Analise profundamente em duas frases", False),
        ("Gere um relatório breve do estoque", False),
        ("Explique a teoria da relatividade", False),
    ],
)
def test_brief_policy_preserves_deliberate_and_operational_requests(text, brief):
    from core.message_intent import prefers_brief_answer

    assert prefers_brief_answer(text) is brief


def test_clear_inventory_lookup_does_not_need_semantic_retrieval(monkeypatch):
    import ai.react as react

    monkeypatch.setattr(
        react.tool_retrieval, "score_tools", lambda *a: pytest.fail("unnecessary embedding")
    )
    assert "listar_estoque" in {
        tool.nome for tool in react._filtrar_ferramentas("Olá, consulte meu estoque")
    }


@pytest.mark.parametrize(
    "text,tool",
    [
        ("liste os clientes", "listar_clientes"),
        ("quais fornecedores estão cadastrados?", "listar_fornecedores"),
        ("quais compromissos tenho esta semana?", "listar_agenda"),
    ],
)
def test_clear_business_lookup_avoids_semantic_retrieval(monkeypatch, text, tool):
    import ai.react as react

    monkeypatch.setattr(react.tool_retrieval, "score_tools", lambda *a: pytest.fail("embedding"))
    assert tool in {t.nome for t in react._filtrar_ferramentas(text)}


def test_filters_share_compound_request_decision(monkeypatch):
    import ai.tool_retrieval as retrieval
    from core.agent_modes import is_conversational_greeting

    monkeypatch.setattr(retrieval, "get_embedding_model", lambda: pytest.fail("embedding"))
    for text in ("quem é voce?", "olá me diga as suas capacidades", "Explique energia solar"):
        assert retrieval.score_tools(text) == {}
    for text in ("Olá, consulte meu estoque", "TAREFA: Boa tarde, gere um relatório"):
        assert not is_conversational_greeting(text)
        assert not retrieval._is_conversational(text)


def test_general_selection_and_classification_never_load_embeddings(monkeypatch, actual_agents):
    agents = actual_agents
    import ai.react as react
    import core.agent_modes as modes

    monkeypatch.setattr(agents, "_compute_agent_embeddings", lambda: pytest.fail("semantic"))
    monkeypatch.setattr(modes, "classify_mode", lambda *a: pytest.fail("semantic"))
    monkeypatch.setattr(react.tool_retrieval, "score_tools", lambda *a: pytest.fail("retrieval"))
    assert react._filtrar_ferramentas("O que é um estoque?") == []
    assert agents.classificar_tarefa("Explique energia solar") is None
    assert modes.resolve_mode("quem é voce?") == "assistente"


def test_bare_price_reference_does_not_start_a_public_search(monkeypatch):
    import ai.react as react

    monkeypatch.setattr(react.tool_retrieval, "score_tools", lambda *a: pytest.fail("retrieval"))
    assert react._filtrar_ferramentas("e o preço dele?") == []


def test_known_mode_does_not_load_another_semantic_specialist(monkeypatch, actual_agents):
    agents = actual_agents

    monkeypatch.setattr(agents, "_compute_agent_embeddings", lambda: pytest.fail("semantic"))
    assert agents.classificar_tarefa("Consulte meu estoque", semantic=False) is None


@pytest.mark.parametrize(
    "text",
    [
        "Leia os documentos e monte uma apresentação.",
        "Consulte o estoque e monte um relatório de vendas.",
        "Monte uma planilha com os resultados.",
        "Por favor monte um documento de exemplo.",
    ],
)
def test_compound_artifact_creation_uses_task_intent_without_granting_access(text):
    intent = classify_intent(text)
    assert intent.kind == "task"
    assert not intent.quick_key


@pytest.mark.parametrize(
    "text",
    [
        "Explique como montar uma apresentação.",
        "Como montar uma planilha de orçamento?",
        "O que é um relatório comercial?",
        "Monte Everest fica em qual país?",
    ],
)
def test_artifact_topic_or_explanation_does_not_mean_write(text):
    assert classify_intent(text).kind != "task"
