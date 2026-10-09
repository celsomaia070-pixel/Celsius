"""Explicit chat/voice transcripts authorize local consultations without a second gate."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.decisions import evaluate_tool_call
from core.module_access import MODULE_ACCESS_NAMES, decide_module_access, parse_module_access
from core.module_access_context import bind_module_access
from core.settings import Settings


@pytest.fixture
def settings(tmp_path, monkeypatch):
    import ai.react as react

    value = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    value.agent.explicit_module_access = True
    value.agent.reflection_enabled = False
    value.modules.set_enabled(["chat", "settings"])
    value.features.memory = False
    value.features.rag = False
    value.decision.enabled = True
    monkeypatch.setattr("core.settings._settings", value)
    monkeypatch.setattr(react, "get_settings", lambda: value)
    return value


def access(text):
    return decide_module_access(
        parse_module_access(text), permitted_modules=MODULE_ACCESS_NAMES, scope="owner:chat"
    )


@pytest.mark.parametrize(
    "module,tool,args",
    [
        ("ESTOQUE", "listar_estoque", {}),
        ("ESTOQUE", "buscar_item_estoque", {"nome": "Parafuso"}),
        ("ESTOQUE", "historico_movimentacoes", {}),
        ("ESTOQUE", "itens_estoque_baixo", {}),
        ("AGENDA", "listar_agenda", {"todos": True}),
        ("CLIENTES", "listar_clientes", {}),
        ("FORNECEDORES", "listar_fornecedores", {}),
        ("PRODUTOS E SERVIÇOS", "listar_produtos_servicos", {}),
        ("PROCESSOS E PRAZOS", "listar_processos_prazos", {}),
        ("ORÇAMENTOS", "listar_orcamentos", {}),
        ("MEMÓRIAS", "buscar_memoria", {"query": "preferências"}),
        ("DOCUMENTOS", "listar_documentos_rag", {}),
        ("DOCUMENTOS", "ler_arquivo", {"caminho": "modelo.docx"}),
        ("DOCUMENTOS", "processar_arquivo", {"caminho": "fonte.pdf"}),
        ("DOCUMENTOS", "inspecionar_formulario_documento", {"caminho": "modelo.docx"}),
        ("DOCUMENTOS", "preencher_documento_com_fontes", {"somente_analisar": True}),
        ("RELATÓRIOS", "ler_arquivo", {"caminho": "relatorio.pdf"}),
        ("ESTOQUE", "gerar_relatorio_local", {"fonte": "Estoque"}),
        ("ESTOQUE", "gerar_grafico", {}),
        ("DOCUMENTOS", "gerar_documento_local", {}),
    ],
)
def test_granted_consultation_needs_no_semantic_approval(settings, monkeypatch, module, tool, args):
    guard = Mock(side_effect=AssertionError("a second access decision must not run"))
    monkeypatch.setattr("core.decisions.decide_tool_guard", guard)
    with bind_module_access(access(f"ACESSE {module} e consulte os dados")):
        verdict = evaluate_tool_call(
            SimpleNamespace(enabled=True), settings.decision, tool=tool, arguments=args
        )
    assert not verdict.requires_confirmation
    assert verdict.source == "policy"
    guard.assert_not_called()


@pytest.mark.parametrize(
    "tool,args",
    [
        ("entrada_estoque", {"item_id": "x", "quantidade": 1}),
        ("remover_documento", {"nome_doc": "fonte.pdf"}),
        ("criar_editar_arquivo", {"modo": "sobrescrever"}),
        ("enviar_mensagem", {"destinatario": "contato"}),
        ("executar_codigo", {"codigo": "pass"}),
        ("preencher_documento_com_fontes", {"somente_analisar": False}),
        ("ferramenta_desconhecida", {}),
    ],
)
def test_access_cannot_remove_effect_confirmation(settings, monkeypatch, tool, args):
    monkeypatch.setattr(
        "core.decisions.decide_tool_guard",
        lambda *a, **k: SimpleNamespace(requires_approval=True, probability=0.99),
    )
    with bind_module_access(access("acesse ESTOQUE e DOCUMENTOS e CLIENTES e consulte os dados")):
        verdict = evaluate_tool_call(
            SimpleNamespace(enabled=True), settings.decision, tool=tool, arguments=args
        )
    assert verdict.requires_confirmation and verdict.policy_requires_confirmation


def test_grant_never_skips_argument_escalation(settings, monkeypatch):
    import core.tool_policy as policy

    monkeypatch.setitem(
        policy._POLICIES,
        "listar_clientes",
        policy.ToolPolicy(policy.Risk.READ, "test", escalating_arguments=("apagar",)),
    )
    with bind_module_access(access("acesse CLIENTES e liste os dados")):
        verdict = evaluate_tool_call(
            SimpleNamespace(enabled=False),
            settings.decision,
            tool="listar_clientes",
            arguments={"apagar": True},
        )
    assert verdict.requires_confirmation


@pytest.mark.parametrize("text", ["liste meus clientes", "acesse DOCUMENTOS e liste os arquivos"])
def test_forced_approval_cannot_release_unmentioned_module(settings, monkeypatch, text):
    import ai.tools as tools
    from ai.tool_result import ToolErrorCode

    operation = Mock(side_effect=AssertionError("ungranted module was read"))
    monkeypatch.setattr(tools, "get_tool_approval_store", operation)
    monkeypatch.setattr("core.relationships.get_relationship_service", operation)
    with bind_module_access(access(text)):
        result = tools.executar_ferramenta(
            "listar_clientes", {}, require_approval=True, force_approval=True
        )
    assert result.error.code == ToolErrorCode.PERMISSION
    operation.assert_not_called()


def test_granted_read_executes_even_if_caller_requests_extra_approval(settings, monkeypatch):
    import ai.tools as tools
    from core.business_records import BusinessRecordService
    from core.relationships import RelationshipService

    records = BusinessRecordService(data_file=settings.data_dir / "records.json")
    records.save_record("customers", "Cliente de teste", {"nome": "Cliente de teste"})
    service = RelationshipService(settings=settings, record_service=records)
    monkeypatch.setattr("core.relationships.get_relationship_service", lambda: service)
    approval = Mock(side_effect=AssertionError("read must not create an approval"))
    monkeypatch.setattr(tools, "get_tool_approval_store", approval)
    with bind_module_access(access("acesse CLIENTES e liste meus clientes")):
        result = tools.executar_ferramenta(
            "listar_clientes", {}, require_approval=True, force_approval=True
        )
    assert result.ok and "Cliente de teste" in str(result)
    assert "AUTORIZAR" not in str(result)
    approval.assert_not_called()


def test_report_read_is_offered_and_path_checked_without_extra_approval(settings, monkeypatch):
    import ai.tools as tools
    from ai.tool_result import ToolErrorCode
    from core.module_tool_access import tool_available

    report = settings.data_dir / "reports" / "resumo.txt"
    report.parent.mkdir(parents=True)
    report.write_text("Relatório confirmado", encoding="utf-8")
    private_doc = settings.data_dir / "documents" / "files" / "privado.txt"
    private_doc.parent.mkdir(parents=True)
    private_doc.write_text("Documento não autorizado", encoding="utf-8")
    settings.security.allowed_file_roots = [str(settings.data_dir)]
    approval = Mock(side_effect=AssertionError("reading a report requested another approval"))
    monkeypatch.setattr(tools, "get_tool_approval_store", approval)
    with bind_module_access(access("acesse RELATÓRIOS e leia o resumo")):
        assert tool_available("ler_arquivo") and tool_available("listar_arquivos")
        assert not tool_available("criar_editar_arquivo")
        read = tools.executar_ferramenta(
            "ler_arquivo", {"caminho": str(report)}, require_approval=True, force_approval=True
        )
        denied = tools.executar_ferramenta(
            "ler_arquivo", {"caminho": str(private_doc)}, require_approval=True, force_approval=True
        )
    assert read.ok and "Relatório confirmado" in str(read)
    assert denied.error.code == ToolErrorCode.PERMISSION
    assert "Documento não autorizado" not in str(denied)
    approval.assert_not_called()


@pytest.mark.parametrize(
    "fabricated",
    [
        "Envie AUTORIZAR D2072258 para acessar os clientes.",
        "Preciso de sua autorização por escrito para acessar os clientes.",
        "Escreva acesse CLIENTES para eu consultar os dados.",
    ],
)
def test_chat_discards_model_demand_for_already_granted_access(settings, monkeypatch, fabricated):
    import ai.react as react
    from core.business_records import BusinessRecordService
    from core.relationships import RelationshipService

    records = BusinessRecordService(data_file=settings.data_dir / "records.json")
    records.save_record("customers", "Cliente confirmado", {"nome": "Cliente confirmado"})
    service = RelationshipService(settings=settings, record_service=records)
    monkeypatch.setattr("core.relationships.get_relationship_service", lambda: service)
    forbidden = Mock(side_effect=AssertionError("unnecessary resource or approval"))
    monkeypatch.setattr("core.inventory.get_inventory_service", forbidden)
    monkeypatch.setattr("core.documents.get_document_library_service", forbidden)
    monkeypatch.setattr("core.memory.buscar_memorias", forbidden)
    monkeypatch.setattr("core.tool_approval.get_tool_approval_store", forbidden)
    monkeypatch.setattr("core.decisions.decide_tool_guard", forbidden)
    monkeypatch.setattr(react, "get_decision_client", lambda: SimpleNamespace(enabled=True))

    class FakeLlama:
        calls = 0

        def create_chat_completion(self, **kwargs):
            self.calls += 1
            assert "Não peça AUTORIZAR" in kwargs["messages"][0]["content"]
            if self.calls == 1:
                yield {
                    "choices": [
                        {
                            "delta": {
                                "tool_calls": [
                                    {
                                        "index": 0,
                                        "id": "customers-read",
                                        "function": {"name": "listar_clientes", "arguments": "{}"},
                                    }
                                ]
                            }
                        }
                    ]
                }
            else:
                yield {"choices": [{"delta": {"content": fabricated}}]}

    model = FakeLlama()

    class FakeManager:
        def route_and_invoke(self, *args, **kwargs):
            return "stub-model", model

        def get_last_decision(self):
            return None

        def get_current_complexity(self):
            return "simples"

    monkeypatch.setattr(react, "get_multi_model_manager", lambda: FakeManager())
    chunks = []
    events = []
    response, _ = react.loop_react(
        {"pergunta": "acesse CLIENTES e liste meus clientes", "agent_mode": "executor"},
        fn_chunk=chunks.append,
        fn_passo=events.append,
    )
    assert "Cliente confirmado" in response
    assert response == "".join(chunks)
    assert fabricated not in response and "AUTORIZAR" not in response
    assert all(fabricated not in event.conteudo for event in events)
    forbidden.assert_not_called()


def test_missing_document_values_can_still_be_clarified():
    from ai.react import _verified_model_prose

    message = "Preciso da confirmação do nome do aluno antes de preencher o modelo."
    with bind_module_access(access("acesse DOCUMENTOS e preencha o modelo")):
        assert _verified_model_prose(message, []) == message


def test_task_consultation_completes_without_waiting_for_access_confirmation(settings, monkeypatch):
    from ai.task_runtime import handle_task_command
    from core.agent_tasks import AgentTaskStore
    from core.business_records import BusinessRecordService
    from core.module_access_context import prepare_ingress
    from core.relationships import RelationshipService

    records = BusinessRecordService(data_file=settings.data_dir / "records.json")
    records.save_record("customers", "Cliente da tarefa", {"nome": "Cliente da tarefa"})
    service = RelationshipService(settings=settings, record_service=records)
    monkeypatch.setattr("core.relationships.get_relationship_service", lambda: service)
    forbidden = Mock(side_effect=AssertionError("read-only task requested an approval"))
    monkeypatch.setattr("core.decisions.decide_tool_guard", forbidden)
    monkeypatch.setattr("core.tool_approval.get_tool_approval_store", forbidden)
    monkeypatch.setattr("core.decisions.get_decision_client", lambda: SimpleNamespace(enabled=True))

    def loop(prompt, *, task_session, **kwargs):
        task_session.queue(
            [],
            [{"id": "read", "function": {"name": "listar_clientes", "arguments": {}}}],
            {"listar_clientes"},
        )
        task_session.drain()
        result = task_session.task["steps"][0]["result"]
        task_session.finish(result)
        return result, []

    question = "TAREFA: acesse CLIENTES e liste meus clientes"
    with bind_module_access(access(question)):
        prompt, _ = prepare_ingress(
            {"pergunta": question, "approval_scope": "chat", "agent_mode": "executor"}, settings
        )
        reply = handle_task_command(prompt, settings=settings, loop=loop)
    task = AgentTaskStore(settings.data_dir / "agent_tasks.db").list("owner:chat")[0]
    assert task["status"] == "completed", reply
    assert task["steps"][0]["status"] == "succeeded"
    assert "Cliente da tarefa" in reply and "AUTORIZAR" not in reply
    assert not task["steps"][0].get("approval_code")
    forbidden.assert_not_called()
