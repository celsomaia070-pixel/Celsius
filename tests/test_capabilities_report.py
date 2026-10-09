"""Capability reports must describe the product and never export business records."""

import time

import pytest

from core.capabilities import capabilities_report_format

QUESTION = "faça um relatorio completo de suas funcinalidade"


@pytest.mark.parametrize(
    "text,expected",
    [
        (QUESTION, "pdf"),
        ("TAREFA: " + QUESTION, "pdf"),
        ("Olá, gere um relatório de suas funcionalidades em Word!", "docx"),
        ("Faça um relatório do que você é capaz de realizar", "pdf"),
        ("Por favor, crie um relatório detalhado das capacidades do Celsius em PDF", "pdf"),
    ],
)
def test_exact_request_accents_typo_prefix_and_format(text, expected):
    assert capabilities_report_format(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "Gere um relatório do estoque",
        "Faça um relatório de suas funcionalidades e envie para João",
        "Faça um relatório de suas funcionalidades e consulte o estoque",
        "Explique como gerar um relatório de funcionalidades",
        "Gere um relatório PEI para o aluno",
        "Faça um relatório sobre as capacidades do meu funcionário",
    ],
)
def test_compound_or_different_subject_stays_in_normal_flow(text):
    assert capabilities_report_format(text) is None


@pytest.mark.parametrize(
    "text",
    [
        QUESTION,
        "Gere um relatório completo",
        "Crie um relatório da Lua",
        "Faça um relatório de suas funcionalidades e consulte o estoque",
    ],
)
def test_business_shortcut_requires_business_subject(monkeypatch, text):
    import ai.react as react

    monkeypatch.setattr(react, "executar_ferramenta", lambda *a, **k: pytest.fail("business tool"))
    assert react._try_direct_business_report(text) is None


@pytest.fixture
def capability_chat(tmp_path, monkeypatch):
    import ai.engine as engine
    import ai.react as react
    import ai.tools as tools
    import core.file_security as security
    import core.inventory as inventory
    import core.operations as operations
    import core.settings as config
    from core.agent_tasks import AgentTaskStore
    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.settings import Settings
    from core.web_api.events import EventHub

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.memory.auto_extract_facts = False
    for module in (config, engine, react, tools):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(security, "_allowed_roots", [tmp_path])
    for module, name in (
        (react, "get_multi_model_manager"),
        (react.tool_retrieval, "score_tools"),
        (inventory, "get_inventory_service"),
        (operations, "get_operations_service"),
    ):
        monkeypatch.setattr(module, name, lambda *a, **k: pytest.fail("unrelated data or model"))
    real_execute = tools.executar_ferramenta
    calls = []

    def execute(name, arguments, **kwargs):
        assert name == "gerar_documento_local"
        calls.append(name)
        return real_execute(name, arguments, **kwargs)

    monkeypatch.setattr(react, "executar_ferramenta", execute)
    monkeypatch.setattr(tools, "executar_ferramenta", execute)
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(tmp_path / "conversations"),
        ensure_model_ready=lambda _: pytest.fail("model preparation"),
    )
    monkeypatch.setattr(coordinator, "_load_memories", lambda *a: pytest.fail("memory"))
    try:
        yield coordinator, settings, AgentTaskStore(settings.data_dir / "agent_tasks.db"), calls
    finally:
        coordinator.shutdown()


def send(coordinator, message, **kwargs):
    job = coordinator.submit(message=message, source="whatsapp", **kwargs)
    deadline = time.monotonic() + 10
    while job["status"] not in {"completed", "failed", "cancelled"}:
        assert time.monotonic() < deadline
        time.sleep(0.01)
        job = coordinator.get_job(job["id"])
    assert job["status"] == "completed", job.get("error")
    assert job["timings"]["model_state"] == "not_used"
    return job


@pytest.mark.parametrize(
    "message,agents",
    [(QUESTION, []), ("TAREFA: " + QUESTION, []), (QUESTION, ["executor", "documentos"])],
)
def test_real_pdf_contains_capabilities_without_reading_inventory(capability_chat, message, agents):
    from pypdf import PdfReader

    coordinator, settings, store, calls = capability_chat
    job = send(coordinator, message, work_agents=agents)
    assert len(job["attachments"]) == 1
    assert "Funcionalidades do Celsius" in job["response"]
    assert "Itens cadastrados" not in job["response"]
    assert "Relatorio executivo" not in job["response"]
    assert "gerado e disponível para download" in job["response"]
    assert calls == ["gerar_documento_local"]
    attachment = coordinator.outputs.get(job["attachments"][0]["id"])
    assert attachment.path.read_bytes().startswith(b"%PDF")
    text = "\n".join(page.extract_text() for page in PdfReader(attachment.path).pages)
    assert "Funcionalidades do Celsius" in text
    assert "Ferramentas registradas" in text
    assert "Itens cadastrados" not in text
    if message.startswith("TAREFA:"):
        task = store.list(job["conversation_id"])[0]
        assert task["status"] == "completed", task.get("error")
        assert task["verification"]["artifact_count"] == 1
        assert len(task["steps"]) == 1


def test_requested_word_file_is_real_docx(capability_chat):
    from docx import Document

    coordinator, *_ = capability_chat
    job = send(coordinator, "Gere um relatório de suas capacidades em Word")
    attachment = coordinator.outputs.get(job["attachments"][0]["id"])
    assert attachment.path.suffix == ".docx"
    assert "Funcionalidades do Celsius" in "\n".join(
        p.text for p in Document(attachment.path).paragraphs
    )


def test_selected_agent_permissions_are_preserved(capability_chat):
    coordinator, _, _, calls = capability_chat
    job = send(coordinator, QUESTION, work_agents=["estoque"])
    assert not job["attachments"]
    assert not calls
    assert "Funcionalidades do Celsius" in job["response"]
    assert "não está permitida" in job["response"]


def test_disabled_generation_reports_status_without_claiming_download(capability_chat):
    coordinator, settings, _, calls = capability_chat
    settings.features.report_generation = False
    job = send(coordinator, QUESTION)
    assert not job["attachments"] and not calls
    assert "geração de arquivo está desabilitada" in job["response"]
    assert "Relatórios — desabilitado" in job["response"]


def test_document_failure_does_not_claim_success(capability_chat, monkeypatch):
    import ai.tools as tools

    coordinator, *_ = capability_chat
    tool = tools.obter_ferramenta("gerar_documento_local")

    def fail(**kwargs):
        raise OSError("disco indisponivel")

    monkeypatch.setattr(tool, "funcao", fail)
    job = send(coordinator, QUESTION)
    assert "Não consegui gerar o arquivo" in job["response"]
    assert "gerado e disponível" not in job["response"]
    assert not job["attachments"]


def test_resuming_report_reuses_its_planned_step(capability_chat, monkeypatch):
    from ai.react import loop_react
    from ai.task_runtime import TaskPausedError, TaskSession

    _, settings, store, calls = capability_chat
    prompt = {"pergunta": QUESTION, "agent_mode": "documentos"}
    task = store.create("isolated-resume", prompt, mode="documentos")
    first = TaskSession(store, task, settings=settings)
    monkeypatch.setattr(first, "drain", lambda: first.pause("Pausa antes da geração."))
    with pytest.raises(TaskPausedError):
        loop_react(prompt, task_session=first)
    assert len(task["steps"]) == 1 and not calls
    saved = store.get(task["id"], task["scope"])
    response, _ = loop_react(prompt, task_session=TaskSession(store, saved, settings=settings))
    assert "gerado e disponível" in response
    assert len(saved["steps"]) == 1
    assert saved["status"] == "completed"
    assert calls == ["gerar_documento_local"]


def test_cancelled_report_does_not_create_a_file(capability_chat):
    from ai.react import loop_react
    from ai.task_runtime import TaskPausedError, TaskSession

    _, settings, store, calls = capability_chat
    prompt = {"pergunta": QUESTION, "agent_mode": "documentos"}
    task = store.create("isolated-cancel", prompt, mode="documentos")
    session = TaskSession(store, task, should_cancel=lambda: True, settings=settings)
    with pytest.raises(TaskPausedError):
        loop_react(prompt, task_session=session, should_cancel=lambda: True)
    assert task["status"] == "cancelled"
    assert not calls and not task["steps"]
