"""Agenda chat regressions with synthetic local records; no model or network."""

from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

from core.direct_actions import agenda_list_arguments
from core.tool_approval import PendingToolApproval, approval_message


@pytest.mark.parametrize(
    "text,args",
    [
        ("Traga todos os meus compromissos.", {"todos": True}),
        ("Verifique todos os compromissos listados.", {"todos": True}),
        ("Veja todos os compromissos.", {"todos": True}),
        ("Veja todos os meus compromissos cadastrados na minha agenda.", {"todos": True}),
        ("Confira todos os compromissos agendados.", {"todos": True}),
        ("Liste todos os compromissos marcados.", {"todos": True}),
        ("Liste todos os meus compromissos que estão marcados.", {"todos": True}),
        ("Liste todos os compromissos marcados com Diego.", None),
        ("Liste todos os compromissos marcados para amanhã.", {"periodo": "amanha", "todos": True}),
        ("Liste todos os compromissos marcados e cancele os antigos.", None),
        ("Verifique todos os compromissos confirmados.", None),
        ("Veja todos os compromissos cancelados.", None),
        ("Verifique todos os compromissos listados e gere um PDF.", None),
        ("Verifique todos os compromissos estados.", None),
        ("TAREFA: Olá! Liste todos os compromissos!", {"todos": True}),
        ("Consulte minha agenda", {"dias": 14}),
        ("Mostre a agenda nos próximos 90 dias.", {"dias": 90}),
        ("Traga todos os meus compromissos e exclua os antigos", None),
        ("Liste todos os compromissos e gere um PDF", None),
        ("Liste meus compromissos com Diego", None),
        ("Liste meus compromissos amanhã", {"periodo": "amanha"}),
        ("Liste meus compromissos nos próximos 0 dias", None),
        ("Liste meus compromissos nos próximos 366 dias", None),
        ("Traga todos os compromissos nos próximos 90 dias", None),
    ],
)
def test_direct_listing_is_unambiguous(text, args):
    assert agenda_list_arguments(text) == args


def test_declared_agenda_read_skips_probabilistic_risk_model():
    from core.decisions import DecisionClient, DecisionProvider, evaluate_tool_call
    from core.settings import DecisionLayerSettings

    settings = DecisionLayerSettings(enabled=True)
    provider = DecisionProvider()
    provider.decide = Mock(side_effect=AssertionError("unnecessary decision model"))
    verdict = evaluate_tool_call(
        DecisionClient(settings, provider=provider),
        settings,
        tool="listar_agenda",
        arguments={"todos": True},
    )
    assert not verdict.requires_confirmation
    assert verdict.source == "policy"
    provider.decide.assert_not_called()


def test_skipping_semantic_guard_never_releases_escalated_effect(monkeypatch):
    import core.tool_policy as policy
    from core.decisions import DecisionClient, evaluate_tool_call
    from core.settings import DecisionLayerSettings

    monkeypatch.setitem(
        policy._POLICIES,
        "listar_agenda",
        policy.ToolPolicy(
            policy.Risk.READ, "test", escalating_arguments=("apagar",), semantic_guard=False
        ),
    )
    settings = DecisionLayerSettings(enabled=False)
    verdict = evaluate_tool_call(
        DecisionClient(settings), settings, tool="listar_agenda", arguments={"apagar": True}
    )
    assert verdict.requires_confirmation


@pytest.mark.parametrize("tool", ["criar_compromisso_agenda", "marcar_lembrete_agenda"])
def test_agenda_writes_still_need_confirmation(tool):
    from core.tool_policy import assess_tool

    assert assess_tool(tool).requires_confirmation


def test_confirmation_describes_the_action_without_tool_syntax():
    message = approval_message(
        PendingToolApproval(
            "D2072258",
            "criar_compromisso_agenda",
            {
                "titulo": "Visita de teste",
                "data_hora": "16/10/2026 15:00",
                "local": "Local de teste",
                "token": "SECRET_VALUE",
            },
            0,
        )
    )
    assert "Criar um compromisso na agenda" in message
    assert "Título: Visita de teste" in message
    assert "Data e hora: 16/10/2026 15:00" in message
    assert "Local: Local de teste" in message
    assert "AUTORIZAR D2072258" in message and "CANCELAR D2072258" in message
    for internal in (
        "criar_compromisso_agenda",
        "Ferramenta:",
        "Argumentos propostos",
        "```json",
        "SECRET_VALUE",
    ):
        assert internal not in message


def test_tool_keeps_references_internal_and_lists_every_record(tmp_path, monkeypatch):
    import core.agenda as agenda
    from ai.tools import executar_ferramenta
    from core.business_records import BusinessRecordService

    records = BusinessRecordService(data_file=tmp_path / "records.json")
    service = agenda.AgendaService(records)
    now = datetime.now()
    ids = []
    for title, offset, status in [
        ("Passado", -30, "Concluido"),
        ("Próximo", 10, "Confirmado"),
        ("Distante", 400, "Agendado"),
    ]:
        record = records.save_record(
            "agenda",
            title,
            {
                "data_hora": (now + timedelta(days=offset)).strftime("%d/%m/%Y %H:%M"),
                "status": status,
                "responsavel": "Responsável de teste",
                "local": "Local de teste",
            },
        )
        ids.append(record.id)
    monkeypatch.setattr(agenda, "get_agenda_service", lambda: service)
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_context import bind_agent_mode, bind_module_access

    grant = decide_module_access(
        parse_module_access("acesse AGENDA e liste meus compromissos"),
        permitted_modules={"agenda"},
        scope="agenda-test",
    )
    with bind_module_access(grant), bind_agent_mode("executor"):
        result = executar_ferramenta("listar_agenda", {"todos": True}, require_approval=True)
    assert result.ok
    assert "3 compromissos" in str(result)
    assert all(title in str(result) for title in ("Passado", "Próximo", "Distante"))
    assert "Responsável: Responsável de teste" in str(result)
    assert "Local: Local de teste" in str(result)
    assert " | " not in str(result)
    for record_id in ids:
        assert record_id not in str(result)
        assert record_id in result.model_content
    with bind_module_access(grant), bind_agent_mode("executor"):
        future = executar_ferramenta("listar_agenda", {"dias": 90}, require_approval=True)
    assert "Próximo" in str(future)
    assert "Distante" not in str(future) and "Passado" not in str(future)


@pytest.mark.parametrize("when", ["before", "after"])
def test_direct_agenda_respects_cancellation(monkeypatch, when):
    import ai.engine as engine
    import ai.tools as tools
    from ai.tool_result import ToolResult
    from core.operation_control import OperationCancelled
    from core.settings import Settings

    settings = Settings(_env_file=None)
    settings.agent.explicit_module_access = True
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr(engine, "get_settings", lambda: settings)

    cancelled = when == "before"

    def execute(*args, **kwargs):
        nonlocal cancelled
        cancelled = True
        return ToolResult.success("listar_agenda", "Teste")

    call = Mock(side_effect=execute)
    monkeypatch.setattr(tools, "executar_ferramenta", call)
    with pytest.raises(OperationCancelled):
        engine.gerar_resposta(
            {
                "pergunta": "acesse AGENDA e traga todos os meus compromissos",
                "agent_mode": "executor",
            },
            should_cancel=lambda: cancelled,
        )
    assert call.call_count == (0 if when == "before" else 1)


@pytest.mark.parametrize("suffix", ["", " ou CANCELAR D2072258"])
def test_model_cannot_replay_confirmation_from_history(tmp_path, monkeypatch, suffix):
    import ai.react as react
    from ai.tool_result import ToolResult
    from core.settings import Settings

    settings = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = False
    settings.agent.reflection_enabled = False
    settings.features.memory = False
    settings.features.rag = False
    settings.decision.enabled = False
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr(react, "get_settings", lambda: settings)
    fabricated = "Preciso de aprovação. Envie AUTORIZAR D2072258" + suffix + "."
    display = "**Visita de teste**\n- Data e hora: 16/10/2026 às 15:00"
    real_result = ToolResult.success(
        "listar_agenda", display + "\nReferência interna: PRIVATE_ID", display_text=display
    )
    execute = Mock(return_value=real_result)
    monkeypatch.setattr(react, "executar_ferramenta", execute)

    class FakeLlama:
        def create_chat_completion(self, **kwargs):
            yield {"choices": [{"delta": {"content": fabricated}}]}

    class FakeManager:
        def route_and_invoke(self, *args, **kwargs):
            return "stub-model", FakeLlama()

        def get_last_decision(self):
            return None

        def get_current_complexity(self):
            return "simples"

    monkeypatch.setattr(react, "get_multi_model_manager", lambda: FakeManager())
    chunks = []
    response, _ = react.loop_react(
        {"pergunta": "Consulte minha agenda para os próximos 90 dias"}, fn_chunk=chunks.append
    )
    assert response == display
    execute.assert_called_once()
    assert chunks == [display]
    assert "AUTORIZAR" not in "".join(chunks) and "PRIVATE_ID" not in response
