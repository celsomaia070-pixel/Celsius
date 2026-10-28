"""Regressoes da rota de resumo simples: nunca autoriza modulos da empresa."""

import pytest

from ai.engine import _simple_attached_summary
from core.message_intent import classify_intent


def _route(question, *, document=True, workers=False):
    prompt = {
        "documento": "### Anexo: manual.pdf\nPrazo: 3 dias uteis. Estoque: 12 unidades."
        if document
        else "",
        "documentos_anexados": [{"nome": "manual.pdf"}] if document else [],
        "work_agents": ["pesquisador", "executor"] if workers else [],
    }
    return _simple_attached_summary(
        prompt, question, classify_intent(question, has_attachment=document)
    )


def test_pdf_simple_summary_goes_to_direct_model():
    assert _route(
        "Leia o PDF anexado e resuma os dois dados principais (prazo e estoque). Nao invente."
    )
    assert _route("Sintetize os dados principais deste arquivo.")


def test_pdf_summary_does_not_intercept_enterprise_actions():
    for question in (
        "Resuma o PDF e consulte meu estoque.",
        "Resuma o PDF e liste o estoque atual.",
        "Resuma e compare com o estoque cadastrado.",
        "Resuma o anexo e registre uma saida no estoque.",
        "Resuma o documento e salve um relatorio.",
    ):
        assert not _route(question), question


def test_summary_needs_attachment_and_does_not_intercept_workers():
    assert not _route("Resuma o PDF anexado", document=False)
    assert not _route("Resuma o PDF anexado", workers=True)


@pytest.mark.parametrize(
    "question",
    [
        "Analise o PDF anexado em detalhes.",
        "Faça uma análise do documento anexado.",
        "Produza uma análise longa do PDF anexado, com 60 tópicos numerados e exemplos para cada tópico. Desenvolva detalhadamente cada tópico.",
    ],
)
def test_read_only_attached_analysis_does_not_require_agent_catalog(question):
    assert _route(question)


@pytest.mark.parametrize(
    "question",
    [
        "Analise meu estoque.",
        "Analise o PDF e consulte meu estoque.",
        "Analise o documento e compare com o cadastro de clientes.",
        "Analise o arquivo e salve um relatório.",
        "Analise o PDF e execute o código.",
        "TAREFA: Analise o PDF anexado.",
    ],
)
def test_attached_analysis_preserves_operational_route(question):
    assert not _route(question)
