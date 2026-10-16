"""Attachment summary is not authorization to query actual business modules."""

from __future__ import annotations

from core.module_access import decide_module_access, parse_module_access, required_modules


def _decision(prompt, attached=True):
    return decide_module_access(
        parse_module_access(prompt),
        permitted_modules=("knowledge", "inventory", "agenda", "customers"),
        scope="fictional_account:conversation",
        attached_paths=("C:/fictional/consented.pdf",) if attached else (),
    )


def test_summarize_uploaded_pdf_with_inventory_numbers_needs_no_inventory():
    text = "Leia o PDF anexado e resuma os dois dados principais (prazo e estoque). Nao invente."
    assert _decision(text).denial == ""
    assert _decision(text).grant.attached_paths
    assert required_modules(text, has_attachment=True) == frozenset()
    assert "inventory" in required_modules(text, has_attachment=False)


def test_attached_file_can_describe_inventory_without_reading_business_stock():
    for text in (
        "Resuma o documento anexado sobre estoque e clientes.",
        "Analise o arquivo PDF anexado com o assunto estoque.",
        "Leia o PDF e sintetize a lista de materiais do estoque do documento.",
    ):
        assert _decision(text).denial == "", text


def test_attached_file_does_not_override_explicit_enterprise_inventory_request():
    for text in (
        "Resuma o PDF anexo e consulte meu estoque.",
        "Leia o PDF anexado e liste meu estoque cadastrado.",
        "Resuma o PDF e compare com estoque atual.",
    ):
        assert "ESTOQUE" in _decision(text).denial, text


def test_without_attachment_legacy_permission_denials_remain():
    prompt = "Resuma as informacoes de estoque"
    assert "ESTOQUE" in _decision(prompt, attached=False).denial


def test_explicit_access_still_required_if_user_requests_private_module():
    prompt = "acesse ESTOQUE e liste meu estoque"
    decision = _decision(prompt, attached=True)
    assert decision.request.requested_modules == frozenset({"inventory"})
    assert decision.denial == ""
