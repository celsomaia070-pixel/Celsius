"""Negated effects must not hide affirmative operations or request execution."""

import pytest

from core.message_intent import classify_intent


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Não cadastre nada, só explique o conceito de estoque.", "general"),
        ("Não quero que você rode código, só descreva a ideia.", "general"),
        ("Mostra o relatório já salvo, sem editar.", "tools"),
        ("Liste os documentos sem apagar arquivos.", "tools"),
        ("Não execute o script; apenas explique o algoritmo.", "general"),
        ("Não quero cadastrar clientes, somente descreva o conceito.", "general"),
        ("Não cadastre o cliente, mas atualize o estoque.", "task"),
        ("Não execute o script, só explique e crie um relatório.", "task"),
        ("Não execute o script, só explique. Cadastre o cliente.", "task"),
        ("Não execute o script, só explique. Monte uma apresentação.", "task"),
        ("Não só cadastre o cliente: também envie o relatório.", "task"),
        ("Mostre o relatório e edite a planilha.", "task"),
        ("Cadastre o cliente sem enviar mensagem.", "task"),
        ("TAREFA: mostre o relatório sem editar.", "task"),
    ],
)
def test_negation_routing(text, expected):
    assert classify_intent(text).kind == expected
