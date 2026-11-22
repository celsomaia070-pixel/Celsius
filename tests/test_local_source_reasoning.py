"""Regressions for the three reported local-source failures; no external operations."""

import json
import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.settings import Settings


MEMORY_QUESTION = "Acesse Memórias e verifique se o Celsius faz parte da incubadora do Tech Unimar."
DOCUMENT_QUESTION = "Acesse documentos e verifique quais documentos estão anexados nesse módulo."
EXAM_QUESTION = "Acesse documentos e gere uma prova segundo o PDF de matemática discreta."
EXAM_TEN_QUESTION = (
    "Acesse documentos e gere uma prova de 10 questões de nível universitário "
    "do PDF de Matemática Discreta."
)


@pytest.fixture
def settings(tmp_path, monkeypatch):
    import ai.engine as engine
    import ai.react as react

    config = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        memorias_file=tmp_path / "memorias.json",
        inventory_file=tmp_path / "inventory.json",
    )
    config.agent.explicit_module_access = True
    config.agent.reflection_enabled = False
    config.memory.auto_extract_facts = False
    config.model.num_ctx = 16384
    config.features.memory = True
    config.features.rag = True
    config.decision.enabled = False
    config.modules.set_enabled(["chat", "settings"])
    config.security.allowed_file_roots = [str(tmp_path)]
    monkeypatch.setattr("core.settings._settings", config)
    monkeypatch.setattr(engine, "get_settings", lambda: config)
    monkeypatch.setattr(react, "get_settings", lambda: config)
    return config


def forbidden(*args, **kwargs):
    pytest.fail("unnecessary model, embeddings, source or approval")


@pytest.mark.parametrize("source", [frozenset(), frozenset({"memory"}), frozenset({"knowledge"})])
@pytest.mark.parametrize(
    "question",
    [
        "o projeto Celsius faz parte da incubadora TecUnimar?",
        "Explique o vínculo do projeto Celsius com a incubadora TecUnimar",
    ],
)
def test_project_affiliation_is_routed_to_its_source(source, question):
    from core.message_intent import classify_intent

    intent = classify_intent(question, source_modules=source)
    assert intent.operational
    assert intent.needs_memory == ("knowledge" not in source)
    assert intent.needs_rag == ("knowledge" in source)


def coordinator(settings):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    return ChatCoordinator(settings=settings, event_hub=EventHub(), ensure_model_ready=forbidden)


def wait(chat, job):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = chat.get_job(job["id"])
        if state["status"] in {"completed", "failed", "cancelled"}:
            return state
        time.sleep(0.01)
    pytest.fail("local lookup did not finish")


@pytest.mark.parametrize("record", ["", "O Celsius faz parte da incubadora Tech Unimar."])
@pytest.mark.parametrize("agents", [[], ["executor", "documentos"]])
def test_memory_prefix_survives_routing_and_returns_evidence(settings, monkeypatch, record, agents):
    from core.json_persistence import atomic_write_json
    from core.memory import MemoryService

    atomic_write_json(settings.memorias_file, [])
    service = MemoryService(settings)
    if record:
        with monkeypatch.context() as seed:
            seed.setattr(
                MemoryService,
                "_model_instance",
                property(lambda _: SimpleNamespace(encode=lambda _texts: [[1.0, 0.0]])),
            )
            service.add(record)
        assert service.get_all_texts() == [record]
    monkeypatch.setattr("core.memory.get_memory_service", lambda: service)
    monkeypatch.setattr(MemoryService, "_model_instance", property(lambda self: forbidden()))
    monkeypatch.setattr("core.documents.get_document_library_service", forbidden)
    monkeypatch.setattr("core.inventory.get_inventory_service", forbidden)
    chat = coordinator(settings)
    try:
        job = wait(chat, chat.submit(message=MEMORY_QUESTION, work_agents=agents))
        assert job["status"] == "completed", job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert job["access_modules"] == ["memory"]
        if record:
            assert record in job["response"]
        else:
            assert "Não encontrei registro relevante" in job["response"]
            assert "não confirma nem descarta" in job["response"]
        assert "São Paulo" not in job["response"] and "Maranhão" not in job["response"]
        denied = chat.submit(
            message="Verifique minhas memórias", conversation_id=job["conversation_id"]
        )
        assert "Sem permissão" in denied["response"]
    finally:
        chat.shutdown()


def test_unowned_legacy_fact_cannot_be_used_as_current_account_evidence(settings, monkeypatch):
    from core.json_persistence import atomic_write_json
    from core.memory import MemoryService

    text = "O Celsius faz parte da incubadora Tech Unimar."
    atomic_write_json(settings.memorias_file, [{"texto": text}])
    service = MemoryService(settings)
    monkeypatch.setattr("core.memory.get_memory_service", lambda: service)
    monkeypatch.setattr(MemoryService, "_model_instance", property(lambda _: forbidden()))
    chat = coordinator(settings)
    try:
        job = wait(chat, chat.submit(message=MEMORY_QUESTION))
        assert job["status"] == "completed"
        assert text not in job["response"]
        assert "Não encontrei registro relevante" in job["response"]
        assert job["timings"]["model_state"] == "not_used"
    finally:
        chat.shutdown()


@pytest.fixture
def library(settings, monkeypatch):
    from core.business_records import BusinessRecordService
    from core.documents import DocumentLibraryService
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    records = BusinessRecordService(data_file=settings.data_dir / "records.json")
    catalog = SimpleNamespace(document_summaries=lambda: [], search_context=forbidden)
    service = DocumentLibraryService(settings=settings, record_service=records, rag_service=catalog)
    source = service.storage_dir / "83774cce7f8b4f469b606b0a4b68efaa.pdf"
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})}
    )
    stream = DecodedStreamObject()
    stream.set_data(
        b"BT /F1 12 Tf 72 740 Td (Matematica discreta: proposicoes e tabelas verdade.) Tj "
        b"0 -20 Td (A conjuncao P e Q e verdadeira somente quando ambas sao verdadeiras.) Tj ET"
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    writer.write(source)
    records.save_record(
        "knowledge",
        "Matemática discreta",
        {
            "nome_arquivo": "matematica_discreta.pdf",
            "arquivo_local": source.name,
            "status": "Indexado",
            "quantidade_trechos": "1",
        },
    )
    monkeypatch.setattr("core.documents.get_document_library_service", lambda: service)
    yield service, source
    service.shutdown()


@pytest.mark.parametrize("agents", [[], ["executor", "documentos"]])
def test_document_catalog_requires_no_model_or_semantic_search(
    settings, monkeypatch, library, agents
):
    monkeypatch.setattr("core.memory.get_memory_service", forbidden)
    monkeypatch.setattr("core.inventory.get_inventory_service", forbidden)
    monkeypatch.setattr("ai.rag.buscar_contexto", forbidden)
    chat = coordinator(settings)
    try:
        job = wait(chat, chat.submit(message=DOCUMENT_QUESTION, work_agents=agents))
        assert job["status"] == "completed", job["response"]
        assert "Matemática discreta" in job["response"]
        assert job["access_modules"] == ["knowledge"]
        assert job["timings"]["model_state"] == "not_used"
        assert "document_catalog" in job["timings"]["phases_ms"]
        assert "AUTORIZAR" not in job["response"]
    finally:
        chat.shutdown()


def test_document_creation_has_read_and_output_tools_without_semantic_selection(
    settings, monkeypatch
):
    import ai.react as react
    from core.module_access_context import bind_module_access, preflight_access

    access = preflight_access(EXAM_QUESTION, settings=settings, scope="test:conversation")
    monkeypatch.setattr(react, "_expandir_ferramentas_por_semantica", forbidden)
    with bind_module_access(access):
        names = {tool.nome for tool in react._filtrar_ferramentas(access.request.command)}
    assert {"listar_documentos_rag", "processar_arquivo", "gerar_documento_local"} <= names
    assert not {"listar_estoque", "gerar_relatorio_local", "buscar_memoria"} & names


def test_document_access_preserves_compound_web_request(settings, monkeypatch):
    import ai.react as react
    from core.module_access_context import bind_module_access, preflight_access

    access = preflight_access(
        "Acesse documentos e compare o PDF com informações atuais na web.",
        settings=settings,
        scope="test:conversation",
    )
    monkeypatch.setattr(
        react,
        "_expandir_ferramentas_por_semantica",
        lambda *a, **k: {"pesquisar_web", "listar_documentos_rag"},
    )
    with bind_module_access(access):
        names = {tool.nome for tool in react._filtrar_ferramentas(access.request.command)}
    assert {"pesquisar_web", "listar_documentos_rag"} <= names


@pytest.mark.parametrize(
    "text",
    [
        "verifique quais documentos estão anexados nesse módulo.",
        "TAREFA: LISTE TODOS OS MEUS DOCUMENTOS!",
        "Olá, mostre os documentos na biblioteca.",
    ],
)
def test_catalog_phrasing_without_accents_or_punctuation_filters(text):
    from core.direct_actions import document_list_arguments

    assert document_list_arguments(text) == {}


@pytest.mark.parametrize(
    "text",
    [
        "Liste documentos e remova os antigos",
        "Verifique quais documentos estão anexados e gere uma prova",
        "Liste os documentos sobre matemática discreta",
    ],
)
def test_catalog_shortcut_preserves_filters_and_compound_requests(text):
    from core.direct_actions import document_list_arguments

    assert document_list_arguments(text) is None


def test_internal_system_context_is_compatible_and_does_not_promote_late_messages():
    from core.model_messages import normalize_model_messages

    messages = [
        {"role": "system", "content": "Regras"},
        {"role": "system", "content": "Memória de trabalho"},
        {"role": "user", "content": "Pergunta"},
        {"role": "system", "content": "Dados tardios"},
        {"role": "assistant", "content": "", "tool_calls": [{"id": "read"}]},
        {"role": "tool", "tool_call_id": "read", "content": "Fonte"},
    ]
    result = normalize_model_messages(messages)
    assert [m["role"] for m in result] == ["system", "user", "user", "assistant", "tool"]
    assert "Regras" in result[0]["content"] and "Memória de trabalho" in result[0]["content"]
    assert "Dados tardios" not in result[0]["content"]
    assert messages[1]["role"] == "system"
    assert normalize_model_messages(result) == result
    assert result[-2]["tool_calls"] == [{"id": "read"}]


@pytest.mark.parametrize("misplaced", [False, True])
@pytest.mark.parametrize("read_tool", ["ler_arquivo", "processar_arquivo"])
def test_exam_task_reads_pdf_and_returns_verified_docx(
    settings, monkeypatch, library, misplaced, read_tool
):
    import ai.engine as engine
    import ai.react as react
    from core.agent_tasks import AgentTaskStore
    from core.module_access_context import bind_module_access, preflight_access
    from docx import Document

    _, source = library
    monkeypatch.setattr(
        "ai.rag.buscar_contexto", lambda *a, **k: ["Proposições e tabelas verdade."]
    )
    monkeypatch.setattr(react, "_expandir_ferramentas_por_semantica", forbidden)
    monkeypatch.setattr("core.inventory.get_inventory_service", forbidden)
    monkeypatch.setattr("core.memory.get_memory_service", forbidden)
    captures = []

    class ScriptedModel:
        def create_chat_completion(self, **kwargs):
            messages = kwargs["messages"]
            assert [i for i, m in enumerate(messages) if m["role"] == "system"] == [0]
            captures.append(json.loads(json.dumps(messages)))
            n = len(captures)
            tools = {t["function"]["name"] for t in kwargs.get("tools", [])}
            workspace = re.search(r"area da tarefa: ([^\n]+)", messages[0]["content"])[1].split(
                ". Arquivos de origem", 1
            )[0]
            if n == 1:
                assert "matematica_discreta.pdf" in str(messages)
                assert str(source).replace("\\", "\\\\") in json.dumps(messages)
                candidate = Path(workspace) / "matematica_discreta.pdf" if misplaced else source
                tool, args = read_tool, {"caminho": str(candidate)}
                if read_tool == "ler_arquivo":
                    args["linhas"] = 500
            elif n == 2:
                assert "conjuncao" in str(messages).casefold()
                tool, args = (
                    "gerar_documento_local",
                    {
                        "titulo": "Prova de matemática discreta",
                        "conteudo": "\n\n".join(
                            f"Questão {i}: Construa a tabela verdade da conjunção P e Q."
                            for i in range(1, 11)
                        ),
                        "formato": "docx",
                        "caminho_saida": str(Path(workspace) / "prova.docx"),
                    },
                )
            else:
                yield {
                    "choices": [{"delta": {"content": "Prova gerada com base no PDF consultado."}}]
                }
                return
            assert tool in tools
            yield {
                "choices": [
                    {
                        "delta": {
                            "tool_calls": [
                                {
                                    "index": 0,
                                    "id": f"read-{n}",
                                    "function": {
                                        "name": tool,
                                        "arguments": json.dumps(args, ensure_ascii=False),
                                    },
                                }
                            ]
                        }
                    }
                ]
            }

    manager = SimpleNamespace(
        route_and_invoke=lambda *a, **k: ("test-model", ScriptedModel()),
        get_last_decision=lambda: None,
        get_current_complexity=lambda: "complexa",
    )
    monkeypatch.setattr(react, "get_multi_model_manager", lambda: manager)
    task_question = "TAREFA: " + EXAM_TEN_QUESTION
    access = preflight_access(task_question, settings=settings, scope="owner:chat")
    with bind_module_access(access):
        reply = engine.gerar_resposta(
            {"pergunta": task_question, "approval_scope": "chat", "agent_mode": "executor"}
        )
    task = AgentTaskStore(settings.data_dir / "agent_tasks.db").list("owner:chat")[0]
    assert task["status"] == "completed", reply
    assert [step["status"] for step in task["steps"]] == ["succeeded"] * 3
    assert {s["tool"] for s in task["steps"]} == {
        "listar_documentos_rag",
        read_tool,
        "gerar_documento_local",
    }
    path = Path(task["workspace"]) / "prova.docx"
    assert path.is_file()
    content = " ".join(p.text for p in Document(path).paragraphs)
    assert "tabela verdade" in content
    assert len(re.findall(r"Questão \d+:", content)) == 10
    step = next(s for s in task["steps"] if s["tool"] == read_tool)
    assert step["arguments"]["caminho"] == str(source)
    if misplaced:
        assert step["requested_arguments"]["caminho"] == str(
            Path(task["workspace"]) / "matematica_discreta.pdf"
        )
    assert "estoque" not in reply.casefold()


@pytest.mark.parametrize("scenario", ["other_task", "existing_file", "no_access", "write_tool"])
def test_missing_input_resolution_does_not_widen_access(settings, monkeypatch, tmp_path, scenario):
    from ai.task_runtime import TaskSession
    from core.module_access_context import bind_module_access, preflight_access
    from core.file_security import validate_agent_path

    workspace = settings.data_dir / "agent_workspaces" / "own-task"
    workspace.mkdir(parents=True)
    target = workspace / "matematica_discreta.pdf"
    if scenario == "other_task":
        target = workspace.parent / "another-task" / target.name
    if scenario == "existing_file":
        target.write_bytes(b"existing result")
    access = preflight_access(
        "Olá" if scenario == "no_access" else EXAM_TEN_QUESTION,
        settings=settings,
        scope="test:conversation",
    )
    step = {
        "status": "planned",
        "allowed": True,
        "tool": "criar_editar_arquivo" if scenario == "write_tool" else "ler_arquivo",
        "arguments": {"caminho": str(target)},
    }
    session = TaskSession.__new__(TaskSession)
    session.task, session.settings = {"workspace": str(workspace)}, settings
    session.check = forbidden
    session.save = forbidden
    monkeypatch.setattr("core.documents.get_document_library_service", forbidden)
    with bind_module_access(access):
        session._resolve_document_input(step)
        assert step["arguments"]["caminho"] == str(target)
        assert "requested_arguments" not in step
        if scenario in {"other_task", "existing_file", "no_access"}:
            with pytest.raises(PermissionError):
                validate_agent_path(target, settings=settings)


def test_ambiguous_library_filename_does_not_pick_an_arbitrary_pdf(settings, library):
    from core.documents import DocumentLibraryError
    from core.module_access_context import bind_module_access, preflight_access

    service, source = library
    duplicate = service.storage_dir / "another.pdf"
    duplicate.write_bytes(source.read_bytes())
    service.record_service.save_record(
        "knowledge",
        "Outra matemática discreta",
        {"nome_arquivo": "matematica_discreta.pdf", "arquivo_local": duplicate.name},
    )
    access = preflight_access(EXAM_TEN_QUESTION, settings=settings, scope="test:conversation")
    with (
        bind_module_access(access),
        pytest.raises(DocumentLibraryError, match="mais de um documento"),
    ):
        service.resolve_filename("matematica_discreta.pdf")


def test_unknown_catalog_filename_does_not_resolve(settings, library):
    from core.module_access_context import bind_module_access, preflight_access

    service, _ = library
    access = preflight_access(EXAM_TEN_QUESTION, settings=settings, scope="test:conversation")
    with bind_module_access(access):
        assert service.resolve_filename("inventado.pdf") is None
