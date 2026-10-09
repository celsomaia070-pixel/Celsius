"""Relatórios simples herdam somente a fonte explicitamente liberada no turno."""

import time
from unittest.mock import Mock

import pytest

from core.direct_actions import inventory_report_arguments
from core.module_access import decide_module_access, parse_module_access
from core.turn_routing import plan_turn, resolve_turn_mode


def access(text):
    request = parse_module_access(text)
    return decide_module_access(request, permitted_modules=request.requested_modules, scope="test")


@pytest.mark.parametrize("prefix", ["Acesse estoque e ", "TAREFA: Acesse, ESTOQUE e "])
@pytest.mark.parametrize("fmt", ["pdf", "docx", "xlsx", "md"])
def test_report_source_survives_access_prefix(prefix, fmt):
    decision = access(f"{prefix}gere um relatório em {fmt}.")
    assert not decision.denial
    plan = plan_turn(decision.request.command, access=decision)
    assert plan.path == "inventory_report"
    assert plan.tool == "gerar_relatorio_local"
    assert plan.arguments["fonte"] == "Estoque"
    assert plan.arguments["formato"] == fmt
    assert plan.skips_model("estoque")


@pytest.mark.parametrize("sources", [(), ("knowledge",), ("inventory", "agenda")])
def test_generic_report_does_not_guess_a_source(sources):
    assert inventory_report_arguments("gere um relatório em PDF", source_modules=sources) is None


@pytest.mark.parametrize(
    "command",
    [
        "gere um relatório dos últimos 30 dias em PDF",
        "gere um relatório em PDF e envie para João",
        "gere um relatório em PDF dos itens abaixo de 10 peças",
        "gere um relatório de clientes em PDF",
        "explique o comando gere um relatório em PDF",
        "gere um relatório em PDF e dê baixa nas peças",
    ],
)
def test_report_shortcut_preserves_filters_and_compound_requests(command):
    assert inventory_report_arguments(command, source_modules={"inventory"}) is None


@pytest.fixture
def report_settings(tmp_path, monkeypatch):
    from core.settings import Settings

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.decision.enabled = False
    settings.memory.auto_extract_facts = False
    settings.modules.set_enabled(["chat", "settings"])
    monkeypatch.setattr("core.settings._settings", settings)

    def forbidden(*args, **kwargs):
        pytest.fail("Um relatório direto não deve carregar modelo, embeddings, memória ou RAG")

    monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", forbidden)
    monkeypatch.setattr("core.memory.get_memory_service", forbidden)
    monkeypatch.setattr("ai.rag.buscar_contexto", forbidden)
    monkeypatch.setattr("ai.react._inventory_report_brief", lambda: "Resumo sintético")
    monkeypatch.setattr("ai.react.get_multi_model_manager", forbidden)
    return settings, forbidden


def test_native_report_skips_tool_retrieval_and_model(report_settings, monkeypatch):
    from ai.tool_result import ToolResult
    from workers.ai_worker import AIWorker

    settings, forbidden = report_settings
    execute = Mock(return_value=ToolResult.success("gerar_relatorio_local", "PDF criado"))
    monkeypatch.setattr("ai.react.executar_ferramenta", execute)
    worker = AIWorker({"pergunta": "Acesse estoque e gere um relatório em PDF.", "work_mode": True})
    monkeypatch.setattr(worker, "_emit_switch_notice", lambda: None)
    monkeypatch.setattr(worker, "_emit_slow_model_suggestion", lambda *args: None)
    replies, errors = [], []
    worker.signals.finished.connect(replies.append)
    worker.signals.error.connect(errors.append)
    worker.run()
    assert not errors
    assert replies and "Relatório gerado" in replies[0]
    assert execute.call_args.args[1]["fonte"] == "Estoque"
    execute.assert_called_once()


def test_context_report_keeps_explicit_mode_selection(report_settings):
    decision = access("Acesse estoque e gere um relatório em PDF")
    plan = plan_turn(decision.request.command, access=decision)
    assert resolve_turn_mode(plan, requested="assistente") == "estoque"
    assert resolve_turn_mode(plan, requested="pesquisador") == "pesquisador"


@pytest.mark.parametrize("source", ["web", "whatsapp"])
def test_shared_channels_keep_the_same_report_source(report_settings, monkeypatch, source):
    from ai.tool_result import ToolResult
    from core.chat_service import ChatCoordinator
    from core.web_api.events import EventHub
    from core.whatsapp import route_whatsapp_message

    settings, forbidden = report_settings
    execute = Mock(return_value=ToolResult.success("gerar_relatorio_local", "PDF criado"))
    monkeypatch.setattr("ai.react.executar_ferramenta", execute)
    monkeypatch.setattr("ai.tools.executar_ferramenta", execute)
    chat = ChatCoordinator(settings=settings, event_hub=EventHub(), ensure_model_ready=forbidden)
    message, mode = "Acesse estoque e gere um relatório em PDF.", "assistente"
    if source == "whatsapp":
        message, mode = route_whatsapp_message(message)
    try:
        job = chat.submit(message=message, agent_mode=mode, work_mode=True, source=source)
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            job = chat.get_job(job["id"])
            if job["status"] in {"completed", "failed", "cancelled"}:
                break
            time.sleep(0.005)
        assert job["status"] == "completed", job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert execute.call_args.args[1]["fonte"] == "Estoque"
        execute.assert_called_once()
    finally:
        chat.shutdown()
