"""Explicit Work autonomy cannot bypass policy or scope."""

import pytest

from core.web_api.chat import ChatMessageRequest
from core.work_approvals import MODES, allowed_auto_approval


@pytest.mark.parametrize("mode", sorted(MODES))
def test_work_approval_mode_contract(mode):
    obj = ChatMessageRequest(message="Preencha o PAEE", work_mode=True, work_approval_mode=mode)
    assert obj.work_approval_mode == mode


def test_unknown_mode_is_not_accepted():
    with pytest.raises(ValueError):
        ChatMessageRequest(
            message="Preencha", work_mode=True, work_approval_mode="allow_everything"
        )


@pytest.mark.parametrize(
    "tool,args",
    [
        ("excluir_arquivo", {"caminho": "a.docx"}),
        ("excluir_documento", {}),
        ("remover_documento", {}),
        ("executar_codigo", {}),
        ("saida_estoque", {}),
        ("entrada_estoque", {}),
        ("enviar_whatsapp", {}),
        ("abrir_no_navegador", {"url": "https://example.com"}),
        ("criar_editar_arquivo", {"modo": "sobrescrever"}),
        ("realizar_pagamento", {}),
        ("ferramenta_desconhecida", {}),
    ],
)
def test_no_mode_automatically_approves_sensitive_or_unknown_actions(tool, args):
    for mode in MODES:
        assert not allowed_auto_approval(mode, tool, args)


@pytest.mark.parametrize(
    "tool,args",
    [
        ("preencher_documento", {"caminho_modelo": "modelo.docx", "campos": {"Nome": "Ana"}}),
        (
            "preencher_documento_com_fontes",
            {"caminho_modelo": "modelo.docx", "caminhos_fontes": ["pei.docx"]},
        ),
    ],
)
def test_approve_for_me_allows_only_copy_creation(tool, args):
    assert allowed_auto_approval("approve_for_me", tool, args)
    assert allowed_auto_approval("full_access", tool, args)
    assert not allowed_auto_approval("ask", tool, args)


@pytest.mark.parametrize(
    "tool",
    [
        "cadastrar_cliente",
        "cadastrar_fornecedor",
        "cadastrar_produto_servico",
        "cadastrar_orcamento",
        "criar_compromisso_agenda",
    ],
)
def test_full_access_adds_reversible_registrations_only(tool):
    assert allowed_auto_approval("full_access", tool, {})
    assert not allowed_auto_approval("approve_for_me", tool, {})


def test_preview_is_already_read_only_not_auto_authorized():
    assert not allowed_auto_approval(
        "full_access", "preencher_documento_com_fontes", {"somente_analisar": True}
    )
