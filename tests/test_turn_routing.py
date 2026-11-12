"""Shared plans and transport regressions; private records and model outputs are synthetic."""

import time
from unittest.mock import Mock

import pytest

from core.module_access import decide_module_access, parse_module_access
from core.turn_routing import plan_turn, resolve_turn_mode


CASES = [
    (
        "AGENDA",
        "Olá! Poderia me mostrar todos os meus compromissos marcados?",
        "listar_agenda",
        {"todos": True},
    ),
    ("AGENDA", "Pode me mostrar a agenda nos próximos 30 dias?", "listar_agenda", {"dias": 30}),
    ("AGENDA", "Quais compromissos eu tenho?", "listar_agenda", {"dias": 14}),
    ("DOCUMENTOS", "Pode me mostrar quais documentos eu tenho?", "listar_documentos_rag", {}),
    ("DOCUMENTOS", "Quais são os meus documentos cadastrados?", "listar_documentos_rag", {}),
    ("CLIENTES", "Poderia me mostrar meus clientes?", "listar_clientes", {"limite": 200}),
    ("FORNECEDORES", "Quais fornecedores eu tenho?", "listar_fornecedores", {"limite": 200}),
    (
        "PRODUTOS E SERVIÇOS",
        "Liste meus produtos e serviços",
        "listar_produtos_servicos",
        {"limite": 200},
    ),
    ("ORÇAMENTOS", "Mostre meus orçamentos cadastrados", "listar_orcamentos", {"limite": 200}),
    (
        "PROCESSOS E PRAZOS",
        "Liste todos os processos e prazos",
        "listar_processos_prazos",
        {"limite": 200},
    ),
    ("AGENDA", "Liste tudo", "listar_agenda", {"todos": True}),
    ("DOCUMENTOS", "Mostre todos", "listar_documentos_rag", {}),
    ("ESTOQUE", "Liste itens abaixo do mínimo", "itens_estoque_baixo", {"estrito": True}),
    (
        "ESTOQUE",
        "Quais peças estão abaixo do estoque mínimo?",
        "itens_estoque_baixo",
        {"estrito": True},
    ),
    ("ESTOQUE", "Mostre itens que precisam de reposição", "itens_estoque_baixo", {}),
    (
        "CLIENTES",
        'Busque clientes por "Marília"',
        "listar_clientes",
        {"filtro": "Marília", "limite": 200},
    ),
    (
        "CLIENTES",
        'Busque por "São Paulo"',
        "listar_clientes",
        {"filtro": "São Paulo", "limite": 200},
    ),
    (
        "FORNECEDORES",
        'Liste fornecedores contendo "Aço & Cia"',
        "listar_fornecedores",
        {"filtro": "Aço & Cia", "limite": 200},
    ),
    (
        "FORNECEDORES",
        'Mostre fornecedores com o texto "Comércio e serviços"',
        "listar_fornecedores",
        {"filtro": "Comércio e serviços", "limite": 200},
    ),
    ("CLIENTES", "Liste clientes na página 2", "listar_clientes", {"limite": 50, "inicio": 50}),
    (
        "FORNECEDORES",
        "Mostre fornecedores página 3",
        "listar_fornecedores",
        {"limite": 50, "inicio": 100},
    ),
    (
        "CLIENTES",
        'Liste clientes com status "Ativo"',
        "listar_clientes",
        {"status": "Ativo", "limite": 200},
    ),
    (
        "CLIENTES",
        'Mostre clientes tipo "Empresa" na página 2',
        "listar_clientes",
        {"tipo": "Empresa", "limite": 50, "inicio": 50},
    ),
    (
        "FORNECEDORES",
        'Liste fornecedores categoria "Aço" página 1',
        "listar_fornecedores",
        {"categoria": "Aço", "limite": 50, "inicio": 0},
    ),
    (
        "CLIENTES",
        'Busque clientes por "Marília" na página 2',
        "listar_clientes",
        {"filtro": "Marília", "limite": 50, "inicio": 50},
    ),
    (
        "CLIENTES",
        'Mostre clientes por segmento "Serviços"',
        "listar_clientes",
        {"segmento": "Serviços", "limite": 200},
    ),
    ("AGENDA", "Mostre os compromissos amanhã", "listar_agenda", {"periodo": "amanha"}),
    ("AGENDA", "Quais compromissos eu tenho hoje?", "listar_agenda", {"periodo": "hoje"}),
    ("AGENDA", "Liste a agenda esta semana", "listar_agenda", {"periodo": "esta_semana"}),
    ("AGENDA", "Liste compromissos deste mês", "listar_agenda", {"periodo": "este_mes"}),
    (
        "AGENDA",
        "Mostre todos os compromissos de 09/10/2026 até 16/10/2026",
        "listar_agenda",
        {"data_inicio": "2026-10-09", "data_fim": "2026-10-16", "todos": True},
    ),
]


def forbidden(*args, **kwargs):
    pytest.fail("unexpected model, embeddings, RAG, memory or executor")


def access_for(module, command, *, prefix=""):
    request = parse_module_access(f"{prefix}Acesse, {module} e {command}")
    access = decide_module_access(
        request, permitted_modules=request.requested_modules, scope="test"
    )
    assert not access.denial
    return access


@pytest.mark.parametrize("module,command,tool,args", CASES)
@pytest.mark.parametrize("prefix", ["", "TAREFA: "])
def test_exact_read_plan_disables_unnecessary_preparation(module, command, tool, args, prefix):
    access = access_for(module, command, prefix=prefix)
    plan = plan_turn(access.request.command, access=access)
    assert plan.path == "read"
    assert plan.tool == tool and plan.arguments == args
    assert plan.intent.kind == "tools"
    assert not plan.intent.needs_memory and not plan.intent.needs_rag
    assert plan.authorized_sources == access.grant.modules
    assert plan.skips_model(resolve_turn_mode(plan))
    plan.arguments["injected"] = True
    assert "injected" not in plan.arguments


@pytest.mark.parametrize(
    "module,command",
    [
        ("AGENDA", "Mostre os compromissos com Diego"),
        ("AGENDA", "Mostre todos os compromissos e cancele os antigos"),
        ("DOCUMENTOS", "Liste documentos e gere uma prova"),
        ("DOCUMENTOS", "Mostre documentos sobre matemática"),
        ("ESTOQUE", "Liste o estoque e gere um gráfico"),
        ("ESTOQUE", "Liste o estoque e dê baixa de 10 peças"),
        ("CLIENTES", "Mostre os clientes de Marília"),
        ("CLIENTES", "Liste clientes e envie a lista para João"),
        ("AGENDA", 'Explique o comando "liste meus compromissos"'),
        ("ESTOQUE", "Liste itens abaixo do mínimo e gere um PDF"),
        ("ESTOQUE", "Liste itens abaixo do mínimo e dê baixa de 3 peças"),
        ("CLIENTES", 'Busque clientes por "Marília" e envie para João'),
        ("CLIENTES", 'Liste clientes contendo ""'),
        ("CLIENTES", "Liste clientes ativos de Marília"),
        ("FORNECEDORES", "Liste fornecedores de eletrônicos"),
        ("CLIENTES", 'Liste clientes categoria "Aço"'),
        ("FORNECEDORES", 'Liste fornecedores segmento "Serviços"'),
        ("CLIENTES", 'Liste clientes status "Ativo" e envie uma mensagem'),
        ("CLIENTES", "Liste clientes página 0"),
        ("CLIENTES", "Liste clientes página 10000"),
        ("CLIENTES", "Liste clientes página 2 e gere um relatório"),
        ("AGENDA", "Mostre os compromissos amanhã e cancele o primeiro"),
        ("AGENDA", "Mostre os compromissos amanhã hoje"),
        ("AGENDA", "Liste a agenda de 31/02/2026 até 03/03/2026"),
        ("AGENDA", "Liste a agenda de 16/10/2026 até 09/10/2026"),
        ("AGENDA", "Liste compromissos nos próximos 14 dias amanhã"),
    ],
)
def test_filters_compounds_and_quotes_keep_the_complete_request(module, command):
    access = access_for(module, command)
    plan = plan_turn(access.request.command, access=access)
    assert plan.path == "model" and not plan.tool
    assert plan.intent.text == access.request.command


def test_source_hint_is_not_a_grant_and_ambiguous_everything_is_not_a_list():
    plan = plan_turn("liste meus clientes", intent_sources={"customers"})
    assert not plan.authorized_sources
    access = access_for("AGENDA e DOCUMENTOS", "liste tudo")
    assert plan_turn(access.request.command, access=access).path == "model"


@pytest.fixture
def settings(tmp_path, monkeypatch):
    import ai.engine as engine
    import ai.react as react
    import core.agent_modes as modes
    from core.settings import Settings

    config = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    config.agent.explicit_module_access = True
    config.decision.enabled = False
    config.memory.auto_extract_facts = False
    config.modules.set_enabled(["chat", "settings"])
    monkeypatch.setattr("core.settings._settings", config)
    monkeypatch.setattr(engine, "get_settings", lambda: config)
    monkeypatch.setattr(engine, "loop_react", forbidden)
    monkeypatch.setattr(engine, "executar_comando", forbidden)
    monkeypatch.setattr(react, "loop_react", forbidden)
    monkeypatch.setattr(modes, "classify_mode", forbidden)
    monkeypatch.setattr("core.memory.get_memory_service", forbidden)
    monkeypatch.setattr("ai.rag.buscar_contexto", forbidden)
    monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", forbidden)
    return config


def wait(chat, job):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        state = chat.get_job(job["id"])
        if state["status"] in {"completed", "failed", "cancelled"}:
            return state
        time.sleep(0.005)
    pytest.fail("read did not complete")


@pytest.mark.parametrize("source", ["web", "whatsapp"])
@pytest.mark.parametrize("module,command,tool,args", CASES)
def test_shared_coordinator_reads_without_model_or_other_sources(
    settings, monkeypatch, source, module, command, tool, args
):
    from ai.tool_result import ToolResult
    from core.chat_service import ChatCoordinator
    from core.module_access_context import current_access
    from core.web_api.events import EventHub
    from core.whatsapp import route_whatsapp_message

    calls = []

    def execute(name, arguments, **kwargs):
        calls.append((name, arguments))
        assert current_access().grant.modules == access_for(module, command).grant.modules
        assert kwargs["require_approval"] is True
        return ToolResult.success(name, "Resultado local sintético")

    monkeypatch.setattr("ai.tools.executar_ferramenta", execute)
    chat = ChatCoordinator(settings=settings, event_hub=EventHub(), ensure_model_ready=forbidden)
    message = f"Acesse, {module} e {command}"
    mode = "assistente"
    if source == "whatsapp":
        message, mode = route_whatsapp_message(message)
    try:
        job = wait(
            chat,
            chat.submit(
                message=message,
                agent_mode=mode,
                source=source,
                work_mode=True,
                work_agents=["executor", "documentos"],
            ),
        )
        assert job["status"] == "completed", job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert calls == [(tool, args)]
        assert job["access_modules"] == sorted(access_for(module, command).grant.modules)
        if command not in {"Liste tudo", "Mostre todos", 'Busque por "São Paulo"'}:
            continued = wait(
                chat, chat.submit(message=command, conversation_id=job["conversation_id"])
            )
            assert "Resultado local sintético" in continued["response"]
            assert calls == [(tool, args), (tool, args)]
            denied = wait(chat, chat.submit(message=command))
            assert "Sem permissão" in denied["response"]
            assert calls == [(tool, args), (tool, args)]
    finally:
        chat.shutdown()


@pytest.mark.parametrize("module,command,tool,args", CASES[:10] + CASES[12:])
def test_native_worker_uses_the_same_read_plan(settings, monkeypatch, module, command, tool, args):
    from ai.tool_result import ToolResult
    import workers.ai_worker as native

    execute = Mock(return_value=ToolResult.success(tool, "Resultado local sintético"))
    monkeypatch.setattr("ai.tools.executar_ferramenta", execute)
    worker = native.AIWorker({"pergunta": f"acesse {module} e {command}", "work_mode": True})
    monkeypatch.setattr(worker, "_emit_switch_notice", lambda: None)
    monkeypatch.setattr(worker, "_emit_slow_model_suggestion", lambda *a: None)
    replies, errors = [], []
    worker.signals.finished.connect(replies.append)
    worker.signals.error.connect(errors.append)
    worker.run()
    assert not errors
    assert replies and "Resultado local sintético" in replies[0]
    execute.assert_called_once_with(tool, args, require_approval=True)


@pytest.mark.parametrize(
    "text", ["quem é voce?", "olá me diga as suas capacidades", "TAREFA: quem é voce?"]
)
def test_public_fast_answers_never_use_private_sources(settings, monkeypatch, text):
    import ai.engine as engine

    monkeypatch.setattr("ai.tools.executar_ferramenta", forbidden)
    assert engine.gerar_resposta({"pergunta": text})


def test_general_questions_still_need_model_and_writes_keep_approval(settings):
    from core.tool_policy import assess_tool

    plan = plan_turn("Por que o céu é azul?")
    assert plan.intent.kind == "general" and plan.path == "model"
    assert not plan.skips_model("assistente")
    assert assess_tool("criar_compromisso_agenda").requires_confirmation
    assert assess_tool("saida_estoque").requires_confirmation


@pytest.mark.parametrize(
    "module,command",
    [
        ("CLIENTES", "Liste itens abaixo do mínimo"),
        ("FORNECEDORES", 'Busque clientes por "Marília"'),
    ],
)
def test_filtered_read_cannot_use_a_different_granted_module(
    settings, monkeypatch, module, command
):
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub

    monkeypatch.setattr("ai.tools.executar_ferramenta", forbidden)
    chat = ChatCoordinator(settings=settings, event_hub=EventHub(), ensure_model_ready=forbidden)
    try:
        result = wait(chat, chat.submit(message=f"Acesse {module} e {command}"))
        assert "Sem permissão" in result["response"]
    finally:
        chat.shutdown()


def test_generic_quoted_filter_without_module_does_not_inherit_access():
    plan = plan_turn('Busque por "São Paulo"', allow_unscoped_reads=False)
    assert not plan.tool and not plan.authorized_sources


def test_explicit_mode_policy_remains_in_force_for_exact_agenda_read(settings):
    access = access_for("AGENDA", "Quais compromissos eu tenho hoje?")
    plan = plan_turn(access.request.command, access=access)
    assert resolve_turn_mode(plan) == "executor"
    assert resolve_turn_mode(plan, requested="pesquisador") == "pesquisador"
    assert not plan.skips_model("pesquisador")
