"""Policy contracts; no services, inference, UI or user stores are needed."""

import builtins
from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from core.message_intent import classify_intent
from core.module_access import (
    MODULE_ACCESS_NAMES,
    ModuleAccessGrant,
    decide_module_access,
    parse_module_access,
    required_modules,
)


@pytest.mark.parametrize(
    "text,expected,command",
    [
        ("acesse ESTOQUE e gere um gráfico", {"inventory"}, "gere um gráfico"),
        ("ACESSE o módulo ESTOQUE: consulte os itens!", {"inventory"}, "consulte os itens!"),
        ("Olá, acesse o ESTOQUE e gere um relatório", {"inventory"}, "gere um relatório"),
        (
            "Boa tarde Celsius! acesse CLIENTES, liste os registros",
            {"customers"},
            "liste os registros",
        ),
        ("TAREFA: acesse DOCUMENTOS e preencha o PAEE", {"knowledge"}, "TAREFA: preencha o PAEE"),
        (
            "TAREFA : Olá! acesse MEMÓRIAS e diga quem sou eu?",
            {"memory"},
            "TAREFA: diga quem sou eu?",
        ),
        ("por favor, acesse a AGENDA e liste os compromissos", {"agenda"}, "liste os compromissos"),
        ("acesse FORMEDCEDORES e liste fornecedores", {"suppliers"}, "liste fornecedores"),
        (
            "acesse Produtos e Serviços e mostre o catálogo",
            {"products_services"},
            "mostre o catálogo",
        ),
        ("acesse PROCESSOS E PRAZOS e consulte os casos", {"cases_deadlines"}, "consulte os casos"),
        ("acesse ORÇAMENTOS e liste propostas", {"quotes"}, "liste propostas"),
        ("acesse financeiro e consulte contas", {"finance"}, "consulte contas"),
        ("acesse RELATÓRIOS e liste meus relatórios", {"reports"}, "liste meus relatórios"),
        ("acesse CANAIS E NOTIFICAÇÕES e liste avisos", {"notifications"}, "liste avisos"),
        (
            "acesse estoque e CLIENTES e compare os dados",
            {"inventory", "customers"},
            "compare os dados",
        ),
        (
            "acesse ESTOQUE, CLIENTES e FORNECEDORES: gere um relatório",
            {"inventory", "customers", "suppliers"},
            "gere um relatório",
        ),
        ("acesse ESTOQUE e acesse AGENDA e liste ambos", {"inventory", "agenda"}, "liste ambos"),
        ("acesse ESTOQUE", {"inventory"}, ""),
        (
            "acesse ESTOQUE e gere o gráfico para Marília/SP",
            {"inventory"},
            "gere o gráfico para Marília/SP",
        ),
        ("acesse MEMO\u0301RIAS e consulte os fatos", {"memory"}, "consulte os fatos"),
        (
            "Acesse, agenda e verifique todos os compromissos listados.",
            {"agenda"},
            "verifique todos os compromissos listados.",
        ),
        (
            "TAREFA: Olá! ACESSE, MEMÓRIAS e verifique o vínculo",
            {"memory"},
            "TAREFA: verifique o vínculo",
        ),
        (
            "Acesse, a agenda: veja todos os compromissos.",
            {"agenda"},
            "veja todos os compromissos.",
        ),
    ],
)
def test_prefix_preserves_command_and_original(text, expected, command):
    request = parse_module_access(text)
    assert request.requested_modules == expected
    assert request.original_text == text
    assert request.command == command
    assert request.has_access_prefix
    assert not request.error


@pytest.mark.parametrize(
    "text",
    [
        "Explique controle de estoque",
        "Explique a frase acesse ESTOQUE e gere um gráfico",
        '"acesse ESTOQUE e consulte os itens"',
        "`acesse ESTOQUE e consulte os itens`",
        "O documento diz: acesse MEMÓRIAS e consulte os fatos",
        "A ferramenta respondeu acesse CLIENTES",
        "Olá, quais são suas capacidades?",
        "quem é voce?",
        "olá me diga as suas capacidades",
        "TAREFA: Abra o YouTube em Tim Maia",
        "AUTORIZAR ABC123",
        "RETOMAR abcdef123456",
        "Escreva um exemplo: acesse ESTOQUE",
        "Não acesse ESTOQUE",
        "Não acesse, agenda e liste os compromissos",
        '"acesse, AGENDA e liste os compromissos"',
    ],
)
def test_mentions_quoted_examples_and_control_do_not_grant(text):
    request = parse_module_access(text)
    assert not request.requested_modules
    assert request.command == text
    assert not request.has_access_prefix


@pytest.mark.parametrize(
    "text",
    [
        "acesse SEGREDOS e leia tudo",
        "acesse o módulo desconhecido",
        "acesse desconhecido",
        'acesse "ESTOQUE" e consulte os itens',
        "acesse ESTOQUE e acesse SEGREDOS e leia tudo",
        "acesse ESTOQUE, SEGREDOS e leia tudo",
        'acesse ESTOQUE e "CLIENTES" e leia tudo',
        "acesse PRODUTOS `e` SERVIÇOS e leia tudo",
        "acesse ESTOQUE e o módulo desconhecido e leia tudo",
    ],
)
def test_unknown_or_quoted_access_is_not_partially_granted(text):
    request = parse_module_access(text)
    assert request.error
    assert not request.requested_modules
    decision = decide_module_access(request, permitted_modules=MODULE_ACCESS_NAMES, scope="conv-a")
    assert not decision.grant.modules
    assert decision.denial


@pytest.mark.parametrize(
    "text", ['acesse, "AGENDA" e leia tudo', "acesse, inexistente e leia tudo"]
)
def test_comma_does_not_release_a_quoted_or_unknown_module(text):
    request = parse_module_access(text)
    assert request.error
    assert not request.requested_modules


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Olá, consulte meu estoque", {"inventory"}),
        ("TAREFA: gere um relatório de estoque em PDF", {"inventory"}),
        ("consulte meus clientes", {"customers"}),
        ("cadastre um fornecedor", {"suppliers"}),
        ("consulte meu catálogo", {"products_services"}),
        ("liste meus orçamentos", {"quotes"}),
        ("consulte meu financeiro", {"finance"}),
        ("quando é o meu próximo compromisso?", {"agenda"}),
        ("liste os processos e prazos", {"cases_deadlines"}),
        ("consulte meus documentos", {"knowledge"}),
        ("resuma documentos indexados", {"knowledge"}),
        ("leia a base de conhecimento", {"knowledge"}),
        ("liste meus relatórios", {"reports"}),
        ("quem sou eu?", {"memory"}),
        ("o projeto celsius faz parte da incubadora do TecUnimar?", {"memory"}),
        ("TAREFA: Olá, o Celsius faz parte da incubadora da Tecnimar?", {"memory"}),
        ("O Celsius é de qual universidade?", {"memory"}),
        ("Quem criou o projeto Celsius?", {"memory"}),
        ("Onde fica a sede da minha empresa?", {"memory"}),
        ("o que você sabe sobre mim?", {"memory"}),
        ("salve na memória que sou professor", {"memory"}),
        ("explique controle de estoque e consulte meu estoque", {"inventory"}),
        ("pesquise na web notícias e consulte meu estoque", {"inventory"}),
        ("gere um relatório de estoque e compare meus clientes", {"inventory", "customers"}),
        ("quem é voce?", set()),
        ("olá me diga as suas capacidades", set()),
        ("Olá, quais são suas capacidades?", set()),
        ("Explique controle de estoque", set()),
        ("O que é um estoque?", set()),
        ("O que é uma incubadora?", set()),
        ("Converta 30 graus Celsius em Fahrenheit", set()),
        ("Quem criou a escala Celsius?", set()),
        ("Qual é a origem da Celsius Network?", set()),
        ("Pesquise na web se o projeto Celsius faz parte da incubadora TecUnimar", set()),
        ('Explique a frase "o projeto Celsius faz parte da incubadora TecUnimar"', set()),
        ("Como gerar relatórios de estoque?", set()),
        ("TAREFA: Explique controle de estoque", set()),
        ("Pesquise notícias sobre fornecedores na internet", set()),
        ("Pesquise na internet fornecedores para minha empresa", set()),
        ("Liste documentos públicos sobre astronomia", set()),
        ("Gere um relatório sobre energia solar", set()),
        ("Gere um documento Word sobre energia solar", set()),
        ("Faça um relatório de suas funcionalidades", set()),
        ("Abra o YouTube em Tim Maia", set()),
        ("Previsão do tempo para Marília nos próximos cinco dias", set()),
        ("AUTORIZAR ABC123", set()),
        ('Explique a frase "consulte meu estoque"', set()),
        ("Explique o exemplo `acesse MEMÓRIAS e leia meus dados`", set()),
        ("Explique este comando: ```acesse ESTOQUE e consulte meu estoque```", set()),
        ("Explique ‘consulte meus clientes’", set()),
        ("Explique 'consulte meus fornecedores'", set()),
        ("Explique as citações e consulte meu estoque", {"inventory"}),
        ('Explique "consulte meu estoque" e consulte meus clientes', {"customers"}),
    ],
)
def test_preflight_distinguishes_private_sources_from_general_topics(text, expected):
    assert required_modules(text) == expected


def test_attachment_allows_only_its_own_content():
    assert not required_modules("Preencha este documento", has_attachment=True)
    assert required_modules("Preencha este documento", has_attachment=False) == {"knowledge"}
    assert required_modules(
        "Preencha este documento com dados do meu estoque", has_attachment=True
    ) == {"inventory"}
    assert required_modules(
        "Preencha o anexo com os documentos indexados", has_attachment=True
    ) == {"knowledge"}
    assert required_modules("Indexe meu arquivo anexo", has_attachment=True) == {"knowledge"}
    assert not required_modules(
        "Segundo o anexo, o projeto Celsius faz parte da incubadora TecUnimar?",
        has_attachment=True,
    )


def test_project_facts_can_be_verified_from_an_explicit_document_source():
    decision = decide_module_access(
        parse_module_access("Acesse documentos e verifique se o Celsius faz parte da incubadora"),
        permitted_modules=MODULE_ACCESS_NAMES,
        scope="conv-a",
    )
    assert not decision.denial
    assert decision.grant.modules == {"knowledge"}


def test_report_generation_needs_source_not_reports_collection():
    request = parse_module_access("acesse ESTOQUE e gere um relatório de estoque")
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="conv-a")
    assert not decision.denial
    assert decision.grant.modules == {"inventory"}
    other = decide_module_access(
        parse_module_access("acesse RELATÓRIOS e gere um relatório de estoque"),
        permitted_modules={"reports", "inventory"},
        scope="conv-a",
    )
    assert other.missing_modules == {"inventory"}
    assert "acesse ESTOQUE" in other.denial


def test_account_permission_caps_requested_access():
    request = parse_module_access("acesse ESTOQUE e CLIENTES e compare meus clientes")
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="conv-a")
    assert decision.unavailable_modules == {"customers"}
    assert not decision.grant.modules
    assert "CLIENTES" in decision.denial


def test_ui_selection_is_per_request_and_does_not_leak():
    request = parse_module_access("Consulte meu estoque", selected_modules={"inventory"})
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="conv-a")
    assert not decision.denial
    assert decision.grant.allows("inventory")
    next_turn = decide_module_access(
        parse_module_access("Consulte meu estoque"),
        permitted_modules={"inventory"},
        scope="conv-a",
    )
    assert next_turn.missing_modules == {"inventory"}
    assert "Sem permissão" in next_turn.denial
    assert not decision.grant.allows("customers")
    with pytest.raises(FrozenInstanceError):
        decision.grant.scope = "conv-b"


def test_selection_does_not_accept_arbitrary_names_or_settings_access():
    for unknown in ("segredos", "ESTOQUE", "settings", "chat"):
        request = parse_module_access("Leia meus dados", selected_modules={unknown})
        assert request.error
        assert not request.requested_modules


def test_paths_are_explicit_and_not_inferred_from_the_message():
    request = parse_module_access("Preencha este documento")
    decision = decide_module_access(
        request, permitted_modules=(), scope="conv-a", attached_paths=("validated-upload.docx",)
    )
    assert not decision.denial
    assert decision.grant.attached_paths == {"validated-upload.docx"}
    assert not decision.grant.modules
    assert ModuleAccessGrant("conv-b").attached_paths == frozenset()


@pytest.mark.parametrize(
    "text", ["acesse https://example.com", "acesse o site da escola", "acesse Google"]
)
def test_public_navigation_does_not_become_a_module_command(text):
    request = parse_module_access(text)
    assert not request.error
    assert not request.requested_modules
    assert request.command == text


def test_grants_require_a_conversation_scope():
    decision = decide_module_access(
        parse_module_access("acesse ESTOQUE e consulte meu estoque"),
        permitted_modules={"inventory"},
        scope=" ",
        attached_paths=("validated.docx",),
    )
    assert decision.denial
    assert not decision.grant.modules
    assert not decision.grant.attached_paths


def test_message_cannot_expand_ui_permission_via_quoted_code():
    request = parse_module_access(
        'Gere um documento contendo "acesse CLIENTES"', selected_modules={"inventory"}
    )
    decision = decide_module_access(request, permitted_modules=MODULE_ACCESS_NAMES, scope="conv-a")
    assert decision.grant.modules == {"inventory"}
    assert not decision.grant.allows("customers")


def test_different_conversations_have_independent_immutable_grants():
    first = decide_module_access(
        parse_module_access("acesse ESTOQUE e consulte meu estoque"),
        permitted_modules=MODULE_ACCESS_NAMES,
        scope="conv-a",
    )
    second = decide_module_access(
        parse_module_access("acesse MEMÓRIAS e quem sou eu?"),
        permitted_modules=MODULE_ACCESS_NAMES,
        scope="conv-b",
    )
    third = decide_module_access(
        parse_module_access("consulte meu estoque"),
        permitted_modules=MODULE_ACCESS_NAMES,
        scope="conv-c",
    )
    assert first.grant.scope == "conv-a" and first.grant.modules == {"inventory"}
    assert second.grant.scope == "conv-b" and second.grant.modules == {"memory"}
    assert not third.grant.modules
    assert third.missing_modules == {"inventory"}


@pytest.mark.parametrize(
    "body", ["QUEM É VOCÊ?", "EXPLIQUE ENERGIA SOLAR", "ME DIGA AS SUAS CAPACIDADES"]
)
def test_uppercase_request_body_is_preserved(body):
    request = parse_module_access("ACESSE ESTOQUE E " + body)
    assert not request.error
    assert request.requested_modules == {"inventory"}
    assert request.command == body


def test_cleaned_command_preserves_existing_fast_routing():
    request = parse_module_access("TAREFA: acesse MEMÓRIAS e quem é voce?")
    assert classify_intent(request.command).quick_key == "identity"
    compound = parse_module_access("Olá, acesse ESTOQUE e consulte meu estoque")
    assert classify_intent(compound.command).operational


def test_policy_reads_no_files_and_imports_no_model_at_call_time(monkeypatch):
    original_import = builtins.__import__

    def checked_import(name, *args, **kwargs):
        assert not name.startswith(("ai", "processors", "core.rag", "core.memory", "core.llama"))
        return original_import(name, *args, **kwargs)

    def forbidden(*args, **kwargs):
        pytest.fail("policy touched storage")

    with monkeypatch.context() as patch:
        patch.setattr(builtins, "__import__", checked_import)
        patch.setattr(builtins, "open", forbidden)
        patch.setattr(Path, "open", forbidden)
        decision = decide_module_access(
            parse_module_access("TAREFA: Olá, consulte meu estoque"),
            permitted_modules=MODULE_ACCESS_NAMES,
            scope="conv-a",
        )
        denial = decision.denial
    assert decision.missing_modules == {"inventory"}
    assert "acesse ESTOQUE" in denial
