"""Consultas autorizadas conservam o módulo após retirar o prefixo acesse."""

import time
from types import SimpleNamespace

import pytest

from ai.tool_result import ToolErrorCode, ToolResult
from core.message_intent import classify_intent
from core.module_access import decide_module_access, parse_module_access
from core.module_access_context import bind_module_access
from core.settings import Settings
from core.turn_routing import plan_turn, resolve_turn_mode


def decision(text):
    return decide_module_access(
        parse_module_access(text), permitted_modules=["knowledge"], scope="fictional:chat"
    )


@pytest.fixture
def document_settings(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.agent.reflection_enabled = False
    settings.memory.auto_extract_facts = False
    settings.features.memory = False
    settings.features.rag = True
    settings.decision.enabled = False
    settings.modules.set_enabled(["chat", "settings"])
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr("ai.engine.get_settings", lambda: settings)
    monkeypatch.setattr("ai.react.get_settings", lambda: settings)
    return settings


@pytest.mark.parametrize(
    "question",
    [
        "ACESSE DOCUMENTOS: liste todos os alunos registrados",
        "Acesse, documentos e liste todos os alunos registrados!",
        "Acesse documentos: quais alunos estão cadastrados?",
        "Acesse documentos: explique o conteúdo sobre matemática discreta.",
    ],
)
def test_scoped_question_never_becomes_general(question, document_settings):
    access = decision(question)
    plan = plan_turn(access.request.command, access=access)
    assert not access.denial
    assert plan.intent.operational
    assert plan.intent.needs_rag or plan.tool == "listar_alunos_documentos"
    assert not plan.general_answer
    assert resolve_turn_mode(plan) == "documentos"
    assert resolve_turn_mode(plan, requested="pesquisador") == "pesquisador"


def test_source_hint_alone_never_grants_access():
    plan = plan_turn(
        "liste todos os alunos registrados",
        intent_sources=["knowledge"],
        allow_unscoped_reads=False,
    )
    assert plan.intent.needs_rag
    assert not plan.authorized_sources
    assert not plan.skips_model("documentos")
    assert not classify_intent("liste todos os alunos registrados").needs_rag


@pytest.mark.parametrize("text", ["quem é voce?", "olá me diga as suas capacidades", "Olá!"])
def test_greetings_keep_fast_path_even_with_module_context(text, document_settings):
    access = decision("Acesse documentos: " + text)
    plan = plan_turn(access.request.command, access=access)
    assert plan.path == "quick" and plan.skips_model("assistente")
    assert not plan.intent.needs_rag


@pytest.mark.parametrize("catalog_failure", [False, True])
def test_authorized_student_query_reads_documents_before_model(
    document_settings, monkeypatch, catalog_failure
):
    import ai.engine as engine
    import ai.react as react

    events = []
    chunks = []

    def forbidden(*_a, **_k):
        pytest.fail("Não deve consultar embeddings de ferramentas, web ou outro módulo")

    monkeypatch.setattr(react.tool_retrieval, "score_tools", forbidden)
    monkeypatch.setattr(engine, "executar_comando", forbidden)

    def search(question):
        assert question == "Analise os documentos e explique quais alunos estão registrados"
        events.append("rag")
        return ["[Fonte: alunos_ficticios.pdf, trecho 0]\nAlunos: Ana Teste e Beto Teste."]

    def execute(tool, arguments, **kwargs):
        assert tool == "listar_documentos_rag" and arguments == {}
        events.append("catalog")
        if catalog_failure:
            return ToolResult.failure(
                tool, ToolErrorCode.EXECUTION, "Falha ao ler o catálogo local."
            )
        return ToolResult.success(tool, "Documentos indexados (1): alunos_ficticios.pdf")

    monkeypatch.setattr("ai.rag.buscar_contexto", search)
    monkeypatch.setattr(react, "executar_ferramenta", execute)

    class Model:
        def create_chat_completion(self, **kwargs):
            events.append("model")
            text = "\n".join(str(m.get("content", "")) for m in kwargs["messages"])
            assert "Ana Teste" in text and "Beto Teste" in text
            assert "verifique a cobertura" in text
            assert {t["function"]["name"] for t in kwargs["tools"]} == {
                "listar_documentos_rag",
                "ler_arquivo",
                "processar_arquivo",
            }
            assert any(m.get("role") == "tool" for m in kwargs["messages"])
            yield {
                "choices": [
                    {
                        "delta": {
                            "content": "No documento alunos_ficticios.pdf: Ana Teste e Beto Teste."
                        }
                    }
                ]
            }

    manager = SimpleNamespace(
        route_and_invoke=lambda *_a, **_k: ("fake-local-model", Model()),
        get_last_decision=lambda: None,
        get_current_complexity=lambda: "simple",
    )
    monkeypatch.setattr(react, "get_multi_model_manager", lambda: manager)
    access = decision(
        "ACESSE DOCUMENTOS: Analise os documentos e explique quais alunos estão registrados"
    )
    with bind_module_access(access):
        result = engine.gerar_resposta({"pergunta": access.request.command}, fn_chunk=chunks.append)
    if catalog_failure:
        assert events == ["rag", "catalog"]
        assert result == "Falha ao ler o catálogo local."
        assert "".join(chunks) == result
        return
    assert events == ["rag", "catalog", "model"]
    assert "Ana Teste" in result and "Beto Teste" in result
    assert "não tenho acesso" not in result.lower()
    assert "".join(chunks) == result


def test_web_coordinator_preserves_document_intent_after_stripping_prefix(document_settings):
    from core.chat_service import ChatCoordinator
    from core.module_access_context import current_access
    from core.web_api.events import EventHub

    received = []

    def responder(prompt, **kwargs):
        assert prompt["pergunta"] == "liste todos os alunos registrados"
        assert prompt["agent_mode"] == "documentos"
        assert current_access().grant.modules == {"knowledge"}
        received.append(prompt)
        return "Resultado fictício consultado somente em Documentos."

    chat = ChatCoordinator(
        settings=document_settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda *_a, **_k: None,
    )
    try:
        job = chat.submit(message="ACESSE DOCUMENTOS: liste todos os alunos registrados")
        deadline = time.monotonic() + 3
        while job["status"] not in {"completed", "failed"} and time.monotonic() < deadline:
            time.sleep(0.01)
            job = chat.get_job(job["id"])
        assert job["status"] == "completed", job
        assert job["intent"] == "tools" and job["agent_mode"] == "documentos"
        assert job["access_modules"] == ["knowledge"]
        assert len(received) == 1
    finally:
        chat.shutdown()
