"""Work autonomy levels; never override module access, Jev, or dangerous actions."""

from __future__ import annotations

from typing import Any

from core.tool_policy import Risk, assess_tool

MODES = frozenset({"ask", "approve_for_me", "full_access"})
_AUTO_SAFE = frozenset({"preencher_documento", "preencher_documento_com_fontes"})
_AUTO_FULL = _AUTO_SAFE | frozenset(
    {
        "cadastrar_cliente",
        "cadastrar_fornecedor",
        "cadastrar_produto_servico",
        "cadastrar_orcamento",
        "criar_compromisso_agenda",
        "indexar_documento",
        "adicionar_item_estoque",
    }
)


def allowed_auto_approval(mode: str, name: str, arguments: dict[str, Any]) -> bool:
    """Only explicit, known reversible writes; the file tool refuses overwrites.

    Source access and path verification are enforced BEFORE this function is
    called. Elevated modes cannot bypass those checks or external review.
    """
    if mode not in MODES:
        return False
    if mode == "ask":
        return False
    allowed = _AUTO_SAFE if mode == "approve_for_me" else _AUTO_FULL
    if name not in allowed:
        return False
    assessment = assess_tool(name, arguments)
    if not assessment.policy_known or assessment.risk is not Risk.WRITE:
        return False
    if name == "preencher_documento_com_fontes" and arguments.get("somente_analisar") is True:
        return False
    return True
