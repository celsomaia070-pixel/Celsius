"""Selective chat context with rollout enabled only on temporary test settings."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.chat_attachments import AttachmentStore
from core.chat_service import ChatCoordinator
from core.conversations import ConversationManager
from core.module_access_context import (
    AttachmentConsent,
    access_metadata,
    access_reply,
    bind_module_access,
    current_access,
    filter_access_history,
    module_context_allowed,
    permitted_modules,
    preflight_access,
    prepare_ingress,
)
from core.operation_control import OperationCancelled, bind_control
from core.settings import Settings
from core.web_api.events import EventHub


@pytest.fixture
def access_settings(tmp_path, monkeypatch):
    import core.settings as config
    import ai.engine as engine
    import ai.react as react

    settings = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    settings.agent.explicit_module_access = True
    settings.modules.set_enabled(
        [
            "chat",
            "settings",
            "inventory",
            "knowledge",
            "customers",
            "suppliers",
            "reports",
            "agenda",
        ]
    )
    settings.features.memory = True
    settings.memory.auto_extract_facts = False
    settings.customer.business_context = "CONFIDENTIAL_PROFILE_TEST"
    for module in (config, engine, react):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    return settings


def forbidden(*args, **kwargs):
    pytest.fail("unnecessary or unauthorized resource")


@pytest.mark.parametrize(
    "task_prefix,agents", [("", []), ("TAREFA: ", []), ("", ["executor", "documentos"])]
)
@pytest.mark.parametrize(
    "access_prefix,command",
    [
        ("acesse a AGENDA", "traga todos os meus compromissos"),
        ("Acesse, agenda", "verifique todos os compromissos listados"),
        ("Acesse, agenda", "liste todos os compromissos marcados"),
        ("Acesse, a agenda", "veja todos os compromissos cadastrados"),
    ],
)
def test_agenda_listing_uses_real_local_data_without_model(
    access_settings, monkeypatch, task_prefix, agents, access_prefix, command
):
    import ai.engine as engine
    import core.agenda as agenda
    from core.business_records import BusinessRecordService
    from datetime import datetime, timedelta

    access_settings.modules.set_enabled(["chat", "settings"])
    records = BusinessRecordService(data_file=access_settings.data_dir / "records.json")
    future = datetime.now() + timedelta(days=400)
    record = records.save_record(
        "agenda",
        "Compromisso de teste",
        {
            "data_hora": future.strftime("%d/%m/%Y %H:%M"),
            "status": "Confirmado",
        },
    )
    service = agenda.AgendaService(records)
    monkeypatch.setattr(agenda, "get_agenda_service", lambda: service)
    monkeypatch.setattr(engine, "loop_react", forbidden)
    monkeypatch.setattr("ai.task_runtime.handle_task_command", forbidden)
    chat = coordinator(access_settings, engine.gerar_resposta)
    monkeypatch.setattr(chat, "_load_memories", forbidden)
    try:
        job = terminal(
            chat,
            chat.submit(
                message=f"{access_prefix} e {task_prefix}{command}.",
                work_mode=True,
                work_agents=agents,
            ),
        )
        assert job["status"] == "completed"
        assert "Compromisso de teste" in job["response"]
        assert record.id not in job["response"]
        assert "AUTORIZAR" not in job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert job["access_modules"] == ["agenda"]
        next_job = terminal(
            chat,
            chat.submit(
                message="Traga todos os meus compromissos.", conversation_id=job["conversation_id"]
            ),
        )
        assert "Compromisso de teste" in next_job["response"]
    finally:
        chat.shutdown()


def coordinator(settings, responder, *, prepare=forbidden):
    return ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        conversation_manager=ConversationManager(settings.data_dir / "conversations"),
        attachment_store=AttachmentStore(
            settings.data_dir / "uploads", allowed_extensions=settings.all_extensions, max_size_mb=1
        ),
        responder=responder,
        image_responder=forbidden,
        ensure_model_ready=prepare,
    )


def terminal(chat, job):
    end = time.monotonic() + 3
    while time.monotonic() < end:
        current = chat.get_job(job["id"])
        if current["status"] in {"completed", "failed", "cancelled"}:
            return current
        time.sleep(0.01)
    pytest.fail("chat did not finish")


def test_work_full_access_grants_all_available_modules_without_access_phrase(access_settings):
    chat = coordinator(
        access_settings,
        lambda _prompt, **_kwargs: "Consulta autorizada",
        prepare=lambda _status: None,
    )
    try:
        job = chat.submit(
            message="Quem são meus clientes? E quantos são?",
            work_mode=True,
            work_approval_mode="full_access",
        )
        assert "customers" in job["access_modules"]
        assert "memory" in job["access_modules"]
        assert "inventory" in job["access_modules"]
        assert "Sem permissão" not in (job.get("response") or "")
    finally:
        chat.shutdown()


def test_work_full_access_allows_complete_inventory_question_without_prefix(access_settings):
    chat = coordinator(
        access_settings,
        lambda _prompt, **_kwargs: "Consulta autorizada",
        prepare=lambda _status: None,
    )
    try:
        job = chat.submit(
            message=(
                "Liste todos os itens cadastrados no meu estoque, com quantidades, "
                "categorias e identificação dos itens com estoque baixo. "
                "Apresente um resumo geral sem modificar nenhum dado."
            ),
            work_mode=True,
            work_approval_mode="full_access",
        )
        assert "inventory" in job["access_modules"]
        assert "Sem permissão" not in (job.get("response") or "")
    finally:
        chat.shutdown()


def test_work_selected_modules_are_sufficient_without_access_phrase(access_settings):
    chat = coordinator(
        access_settings,
        lambda _prompt, **_kwargs: "Consulta autorizada",
        prepare=lambda _status: None,
    )
    try:
        job = chat.submit(
            message="Quem são meus clientes? E quantos são?",
            work_mode=True,
            work_approval_mode="ask",
            access_modules=["customers"],
        )
        assert job["access_modules"] == ["customers"]
        assert "Sem permissão" not in (job.get("response") or "")
    finally:
        chat.shutdown()


@pytest.mark.parametrize(
    "text,module",
    [
        ("TAREFA: Olá, consulte meu estoque", "ESTOQUE"),
        ("Gere um relatório de estoque", "ESTOQUE"),
        ("Quem sou eu?", "MEMÓRIAS"),
        ("Liste meus clientes", "CLIENTES"),
        ("Preencha meu documento", "DOCUMENTOS"),
        ("Quando é o meu próximo compromisso?", "AGENDA"),
        ("o projeto celsius faz parte da incubadora do TecUnimar?", "MEMÓRIAS"),
        ("TAREFA: O Celsius é de qual universidade?", "MEMÓRIAS"),
    ],
)
def test_denial_skips_model_executor_context_and_attachment_preparation(
    access_settings, monkeypatch, text, module
):
    import core.chat_service as service

    chat = coordinator(access_settings, forbidden)
    monkeypatch.setattr(chat._executor, "submit", forbidden)
    monkeypatch.setattr(chat, "_load_memories", forbidden)
    monkeypatch.setattr(service, "prepare_prompt_attachments", forbidden)
    monkeypatch.setattr(service, "resolve_mode", forbidden)
    try:
        job = chat.submit(message=text, work_mode=True)
        assert job["status"] == "completed"
        assert f"Sem permissão para acessar {module}" in job["response"]
        assert job["timings"]["model_state"] == "not_used"
        assert "module_access" in job["timings"]["phases_ms"]
        saved = chat.conversations.load(job["conversation_id"])
        assert saved["messages"][0]["content"] == text
        assert saved["messages"][1]["metadata"]["access_modules"] == []
    finally:
        chat.shutdown()
    assert current_access() is None


def test_inventory_denial_returns_reusable_explicit_access_command(access_settings):
    chat = coordinator(
        access_settings,
        lambda _prompt, **_kwargs: "Consulta autorizada",
        prepare=lambda _status: None,
    )
    question = (
        "Liste todos os itens cadastrados no meu estoque, com quantidades, "
        "categorias e identificação dos itens com estoque baixo. "
        "Apresente um resumo geral sem modificar nenhum dado."
    )
    try:
        denied = chat.submit(message=question, work_mode=True)
        assert "Sem permissão para acessar ESTOQUE" in denied["response"]
        authorized_command = "acesse ESTOQUE e " + question
        assert authorized_command in denied["response"]
        granted = chat.submit(message=authorized_command, work_mode=True)
        assert "inventory" in granted["access_modules"]
        assert "Sem permissão" not in (granted.get("response") or "")
    finally:
        chat.shutdown()


@pytest.mark.parametrize(
    "text", ["quem é voce?", "olá me diga as suas capacidades", "TAREFA: Olá!"]
)
def test_fast_questions_remain_fast_with_strict_policy(access_settings, monkeypatch, text):
    chat = coordinator(access_settings, forbidden)
    monkeypatch.setattr(chat._executor, "submit", forbidden)
    monkeypatch.setattr(chat, "_load_memories", forbidden)
    try:
        job = chat.submit(message=text, work_mode=True, work_agents=["estoque", "documentos"])
        assert job["status"] == "completed"
        assert "Sem permissão" not in job["response"]
        assert job["response"]
    finally:
        chat.shutdown()


def test_authorized_command_is_cleaned_but_history_keeps_original(access_settings):
    prompts = []

    def respond(prompt, **kwargs):
        prompts.append(prompt)
        assert current_access().grant.modules == {"inventory"}
        return "Dados de exemplo autorizados"

    chat = coordinator(access_settings, respond)
    text = "acesse ESTOQUE e gere um relatório de estoque"
    try:
        job = chat.submit(message=text)
        assert terminal(chat, job)["status"] == "completed"
        assert prompts[0]["pergunta"] == "gere um relatório de estoque"
        assert "Fontes privadas liberadas para este pedido: ESTOQUE" in prompts[0]["system_prompt"]
        saved = chat.conversations.load(job["conversation_id"])
        assert saved["messages"][0]["content"] == text
        assert saved["messages"][1]["metadata"]["access_modules"] == ["inventory"]
        second = chat.submit(message="Consulte meu estoque", conversation_id=job["conversation_id"])
        assert terminal(chat, second)["status"] == "completed"
        assert "Sem permissão" not in terminal(chat, second)["response"]
        assert len(prompts) == 2
        other = chat.submit(message="Consulte meu estoque")
        assert "Sem permissão" in terminal(chat, other)["response"]
    finally:
        chat.shutdown()


def test_conversation_access_does_not_override_revoked_feature(access_settings):
    chat = coordinator(access_settings, lambda *_args, **_kwargs: "OK", prepare=lambda _: None)
    try:
        first = terminal(chat, chat.submit(message="acesse ESTOQUE e consulte meu estoque"))
        access_settings.features.inventory = False
        second = terminal(
            chat,
            chat.submit(message="consulte meu estoque", conversation_id=first["conversation_id"]),
        )
        assert "Sem permissão" in second["response"]
    finally:
        chat.shutdown()


def test_conversation_access_survives_coordinator_restart(access_settings):
    def responder(*_args, **_kwargs):
        return "Consulta autorizada"

    first = coordinator(access_settings, responder, prepare=lambda _: None)
    try:
        job = terminal(first, first.submit(message="acesse estoque e consulte meu estoque"))
        conversation_id = job["conversation_id"]
    finally:
        first.shutdown()
    second = coordinator(access_settings, responder, prepare=lambda _: None)
    try:
        followup = terminal(
            second, second.submit(message="consulte meu estoque", conversation_id=conversation_id)
        )
        assert followup["status"] == "completed"
        assert "inventory" in followup["access_modules"]
        assert "Sem permissão" not in followup["response"]
    finally:
        second.shutdown()


def test_stock_list_and_movements_use_real_read_tools(access_settings, monkeypatch):
    import ai.engine as engine
    import ai.tools as tools
    import core.inventory as inventory

    service = inventory.InventoryService(
        settings=access_settings, data_file=access_settings.data_dir / "synthetic-inventory.json"
    )
    item = service.adicionar_item("Válvula fictícia", "Teste", 120, 10, 500)
    for _ in range(31):
        service.entrada(item.id, 1)
    service.saida(item.id, 7)
    monkeypatch.setattr(inventory, "get_inventory_service", lambda: service)
    monkeypatch.setattr(tools, "get_settings", lambda: access_settings)
    chat = coordinator(access_settings, engine.gerar_resposta)
    try:
        denied = terminal(
            chat, chat.submit(message="liste os itens suas movimentações e quantidades")
        )
        assert "Sem permissão" in denied["response"]
        result = terminal(
            chat,
            chat.submit(message="acesse estoque e liste os itens suas movimentações e quantidades"),
        )
        assert result["status"] == "completed"
        assert result["timings"]["model_state"] == "not_used"
        text = result["response"]
        assert "Válvula fictícia" in text and "144 un." in text
        assert "Historico de movimentacoes (32 registros)" in text
        assert "apenas as 30 movimentacoes mais recentes" in text
        assert "SAIDA" in text and "151 -> 144" in text
        assert "ENTRADA" in text
        assert service.get_item(item.id).quantidade == 144
    finally:
        chat.shutdown()


def test_stock_list_with_movements_does_not_drop_other_actions():
    from ai.react import _try_direct_stock_list
    from core.direct_actions import inventory_list_with_movements
    from core.module_access import decide_module_access, parse_module_access
    from core.turn_routing import plan_turn

    text = "liste os itens suas movimentações e quantidades"
    assert inventory_list_with_movements(text)
    assert _try_direct_stock_list(text) is None
    request = parse_module_access("acesse estoque e " + text)
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="test")
    plan = plan_turn(request.command, access=decision)
    assert plan.path == "inventory_with_history"
    assert not plan.skips_model("pesquisador")
    compound = text + " e dê baixa em 3 unidades"
    request = parse_module_access("acesse estoque e " + compound)
    decision = decide_module_access(request, permitted_modules={"inventory"}, scope="test")
    assert plan_turn(request.command, access=decision).path != "inventory_with_history"
    assert _try_direct_stock_list(compound) is None


def test_conversation_grants_ignore_other_scopes_and_assistant_messages():
    from core.module_access_context import conversation_modules

    metadata = {"access_policy": 1, "access_scope": "owner:one", "access_modules": ["inventory"]}
    message = {"role": "user", "content": "acesse ESTOQUE e liste", "metadata": metadata}
    assert conversation_modules([message], "owner:one") == {"inventory"}
    assert not conversation_modules([message], "owner:two")
    assert not conversation_modules([{**message, "role": "assistant"}], "owner:one")
    assert not conversation_modules([{**message, "metadata": {}}], "owner:one")


def test_simple_stock_chart_skips_semantic_selection_but_checks_access(
    access_settings, monkeypatch
):
    import ai.react as react
    import ai.tools as tools
    import core.inventory as inventory

    item = SimpleNamespace(
        nome="Item ficticio", categoria="Teste", quantidade=14, estoque_min=5, estoque_max=20
    )
    monkeypatch.setattr(
        inventory, "get_inventory_service", lambda: SimpleNamespace(get_all_items=lambda: [item])
    )
    monkeypatch.setattr(tools, "get_settings", lambda: access_settings)
    monkeypatch.setattr(react, "_filtrar_ferramentas", forbidden)
    question = "agora gere um grafico de pizza do estoque"
    grant = preflight_access("acesse estoque e consulte", settings=access_settings, scope="test")
    with bind_module_access(grant):
        result, _ = react.loop_react({"pergunta": question, "agent_mode": "estoque"})
    assert react._response_has_generated_chart(result)
    with bind_module_access(preflight_access(question, settings=access_settings, scope="other")):
        result, _ = react.loop_react({"pergunta": question, "agent_mode": "estoque"})
    assert "Sem permissão" in result
    assert not react._is_simple_stock_chart_request(question + " e apague o estoque")


@pytest.mark.parametrize("overrides", [{"disable_tools": True}, {"agent_mode": "pesquisador"}])
def test_fast_chart_does_not_bypass_tool_or_mode_restrictions(
    access_settings, monkeypatch, overrides
):
    import ai.react as react

    class SelectionReachedError(Exception):
        pass

    def selection(*_args, **_kwargs):
        raise SelectionReachedError

    monkeypatch.setattr(react, "_try_direct_business_chart", forbidden)
    monkeypatch.setattr(react, "_filtrar_ferramentas", selection)
    grant = preflight_access("acesse estoque e consulte", settings=access_settings, scope="test")
    prompt = {"pergunta": "gere um grafico de pizza do estoque", "agent_mode": "estoque"}
    prompt.update(overrides)
    with bind_module_access(grant), pytest.raises(SelectionReachedError):
        react.loop_react(prompt)


@pytest.mark.parametrize(
    "question",
    [
        "agora gere um crafico de barras desse estoque",
        "agora gere um grafico de pizza do estoque",
    ],
)
def test_stock_chart_followup_uses_conversation_grant(access_settings, monkeypatch, question):
    import ai.react as react
    import core.inventory as inventory

    item = SimpleNamespace(
        nome="Produto ficticio", categoria="Teste", quantidade=14, estoque_min=5, estoque_max=20
    )
    monkeypatch.setattr(
        inventory, "get_inventory_service", lambda: SimpleNamespace(get_all_items=lambda: [item])
    )

    def respond(prompt, **_kwargs):
        if react._is_chart_request(prompt["pergunta"]):
            return react._try_direct_business_chart(prompt["pergunta"])
        return "Estoque autorizado"

    chat = coordinator(access_settings, respond, prepare=lambda _: None)
    try:
        first = terminal(
            chat,
            chat.submit(message="acesse estoque e liste os itens suas movimentações e quantidades"),
        )
        second = terminal(
            chat,
            chat.submit(
                message=question,
                conversation_id=first["conversation_id"],
            ),
        )
        assert second["status"] == "completed"
        assert "gerado com sucesso" in second["response"]
        assert len(second["attachments"]) == 1
        assert chat.outputs.get(second["attachments"][0]["id"]).path.is_file()
    finally:
        chat.shutdown()


def test_general_question_uses_responder_without_private_context(access_settings, monkeypatch):
    prompts = []
    prepared = []
    chat = coordinator(
        access_settings,
        lambda prompt, **kw: prompts.append(prompt) or "Explicação",
        prepare=lambda status: prepared.append(True),
    )
    monkeypatch.setattr(chat, "_load_memories", forbidden)
    monkeypatch.setattr(chat, "_kick_memory_extraction", forbidden)
    try:
        job = chat.submit(message="Explique energia solar")
        assert terminal(chat, job)["response"] == "Explicação"
        assert prepared == [True]
        assert prompts[0]["memorias_relevantes"] == []
        assert prompts[0]["memorias_ativas"] is False
        assert "CONFIDENTIAL_PROFILE_TEST" not in prompts[0]["system_prompt"]
    finally:
        chat.shutdown()


def test_missing_source_denies_before_reading_real_upload(access_settings, monkeypatch):
    import core.chat_service as service

    chat = coordinator(access_settings, forbidden)
    attachment = chat.attachments.save("formulario.txt", b"Dados enviados explicitamente")
    monkeypatch.setattr(service, "prepare_prompt_attachments", forbidden)
    try:
        job = chat.submit(
            message="Preencha este documento com dados do meu estoque",
            attachment_ids=[attachment.id],
        )
        assert job["status"] == "completed"
        assert "Sem permissão para acessar ESTOQUE" in job["response"]
    finally:
        chat.shutdown()


def test_uploaded_file_is_prepared_without_unlocking_document_base(access_settings, monkeypatch):
    import core.chat_service as service

    prompts = []
    stages = []

    def prepare(prompt, **kwargs):
        stages.append(True)
        assert not module_context_allowed("knowledge")
        prompt["documento"] = "Texto apenas do anexo desta mensagem"

    monkeypatch.setattr(service, "prepare_prompt_attachments", prepare)
    chat = coordinator(
        access_settings,
        lambda prompt, **kw: prompts.append(prompt) or "Preenchido",
        prepare=lambda status: None,
    )
    attachment = chat.attachments.save("formulario.txt", b"Dados enviados explicitamente")
    try:
        job = chat.submit(message="Preencha este documento", attachment_ids=[attachment.id])
        assert terminal(chat, job)["response"] == "Preenchido"
        assert stages == [True]
        assert prompts[0]["documento"] == "Texto apenas do anexo desta mensagem"
        assert job["access_modules"] == []
        saved = chat.conversations.load(job["conversation_id"])
        assert saved["messages"][-1]["metadata"]["private_attachments"] is True
    finally:
        chat.shutdown()


def test_permission_availability_and_visibility_are_independent(access_settings):
    access_settings.modules.sidebar_visible["inventory"] = False
    assert "inventory" in permitted_modules(access_settings)
    request = preflight_access(
        "acesse ESTOQUE e consulte meu estoque",
        settings=access_settings,
        scope="conv",
        enabled_ids=["knowledge"],
    )
    assert request.unavailable_modules == {"inventory"}
    assert request.denial
    access_settings.features.inventory = False
    assert "inventory" not in permitted_modules(access_settings)


@pytest.mark.parametrize(
    "source,command",
    [
        ("AGENDA", "liste meus compromissos"),
        ("CLIENTES", "liste meus clientes"),
        ("FORNECEDORES", "liste meus fornecedores"),
    ],
)
def test_transcribed_voice_requires_access_word_with_neutral_sidebar(
    access_settings, source, command
):
    from core.web_api.mobile_bridge import WakeWordController

    access_settings.modules.set_enabled(["chat", "settings"])
    speech = WakeWordController().process(f"Celsius acesse {source} e {command}")
    assert speech["command_submitted"]
    authorized = preflight_access(speech["command"], settings=access_settings, scope="voice")
    assert not authorized.denial and len(authorized.grant.modules) == 1
    speech = WakeWordController().process(f"Celsius {command}")
    denied = preflight_access(speech["command"], settings=access_settings, scope="voice")
    assert denied.denial and not denied.grant.modules


def test_identity_scope_does_not_reuse_another_users_private_history(access_settings):
    prompts = []
    chat = coordinator(
        access_settings,
        lambda prompt, **kw: prompts.append(prompt) or "Resposta",
        prepare=lambda status: None,
    )
    try:
        first = chat.submit(
            message="acesse ESTOQUE e consulte meu estoque", access_identity="user-a"
        )
        assert terminal(chat, first)["status"] == "completed"
        second = chat.submit(
            message="Explique energia solar",
            conversation_id=first["conversation_id"],
            access_identity="user-b",
        )
        assert terminal(chat, second)["status"] == "completed"
        assert prompts[1]["historico"] == []
    finally:
        chat.shutdown()


@pytest.mark.parametrize("failure", [RuntimeError("falha de teste"), OperationCancelled()])
def test_context_is_restored_after_responder_failure_or_cancellation(access_settings, failure):
    def respond(prompt, **kwargs):
        assert current_access().grant.modules == {"inventory"}
        raise failure

    chat = coordinator(access_settings, respond, prepare=lambda status: None)
    try:
        job = chat.submit(message="acesse ESTOQUE e consulte meu estoque")
        result = terminal(chat, job)
        assert result["status"] in {"failed", "cancelled"}
        saved = chat.conversations.load(job["conversation_id"])
        assert saved["messages"][-1]["metadata"]["access_modules"] == ["inventory"]
        assert current_access() is None
    finally:
        chat.shutdown()


def test_history_filters_source_scope_attachments_and_unknown_legacy(access_settings):
    decision = preflight_access(
        "acesse ESTOQUE e consulte meu estoque", settings=access_settings, scope="a"
    )
    public = {
        "role": "assistant",
        "content": "Public",
        "metadata": {"access_policy": 1, "access_scope": "a", "access_modules": []},
    }
    stock = {"role": "assistant", "content": "Stock", "metadata": access_metadata(decision)}
    other = {
        "role": "assistant",
        "content": "Customer",
        "metadata": {"access_policy": 1, "access_scope": "a", "access_modules": ["customers"]},
    }
    attached = {
        "role": "assistant",
        "content": "Uploaded",
        "metadata": {
            "access_policy": 1,
            "access_scope": "a",
            "access_modules": [],
            "private_attachments": True,
        },
    }
    other_scope = {
        "role": "assistant",
        "content": "Other user",
        "metadata": {"access_policy": 1, "access_scope": "b", "access_modules": []},
    }
    legacy = {"role": "assistant", "content": "Old data with no reliable provenance"}
    messages = [public, stock, other, attached, other_scope, legacy]
    assert [item["content"] for item in filter_access_history(messages, decision.grant)] == [
        "Public",
        "Stock",
    ]
    assert messages[1]["metadata"] == access_metadata(decision)


def test_context_isolated_between_workers_and_nested_exceptions(access_settings):
    barrier = threading.Barrier(2)

    def observe(source):
        decision = preflight_access("acesse " + source, settings=access_settings, scope=source)
        with bind_module_access(decision):
            barrier.wait(timeout=2)
            assert current_access().grant.scope == source
            try:
                with bind_module_access(None):
                    raise RuntimeError("inner")
            except RuntimeError:
                pass
            assert current_access() is decision
            return current_access().grant.modules

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(observe, ("ESTOQUE", "MEMÓRIAS")))
    assert results == [{"inventory"}, {"memory"}]
    assert current_access() is None


def test_provided_memory_is_removed_if_not_granted_and_caller_cannot_bypass_history(
    access_settings,
):
    prompt = {
        "pergunta": "Explique energia solar",
        "memorias_relevantes": ["PRIVATE_MEMORY"],
        "memorias_consultadas": True,
        "_access_prepared": True,
        "historico": [{"role": "assistant", "content": "PRIVATE_LEGACY"}],
    }
    cleaned, decision = prepare_ingress(prompt, access_settings)
    assert cleaned["historico"] == []
    assert cleaned["memorias_relevantes"] == []
    assert cleaned["memorias_consultadas"] is False
    assert prompt["memorias_relevantes"] == ["PRIVATE_MEMORY"]
    assert decision is not None


def test_inherited_grant_cannot_be_expanded_by_child_message(access_settings):
    parent = preflight_access(
        "acesse ESTOQUE e consulte meu estoque", settings=access_settings, scope="a"
    )
    with bind_module_access(parent):
        cleaned, decision = prepare_ingress(
            {
                "pergunta": "acesse CLIENTES e consulte meus clientes",
                "access_modules": ["customers"],
            },
            access_settings,
        )
        assert decision.grant.modules == {"inventory"}
        assert "CLIENTES" in decision.denial
        assert cleaned["pergunta"] == "consulte meus clientes"


@pytest.mark.parametrize("text", ["acesse ESTOQUE", "TAREFA: acesse MEMÓRIAS"])
def test_access_only_message_grants_only_its_module_in_conversation(access_settings, text):
    chat = coordinator(
        access_settings, lambda *_args, **_kwargs: "Consulta autorizada", prepare=lambda _: None
    )
    try:
        result = chat.submit(message=text)
        assert result["status"] == "completed"
        assert "liberado nesta conversa" in result["response"]
        next_turn = terminal(
            chat,
            chat.submit(message="Consulte meu estoque", conversation_id=result["conversation_id"]),
        )
        assert ("Sem permissão" in next_turn["response"]) == ("MEMÓRIAS" in text)
    finally:
        chat.shutdown()


def test_native_consent_does_not_extend_global_allowed_roots(access_settings, tmp_path):
    from core.file_security import get_allowed_roots

    selected = tmp_path / "external" / "chosen.txt"
    selected.parent.mkdir()
    selected.write_text("User explicitly attached this", encoding="utf-8")
    roots = get_allowed_roots()
    prompt = {
        "pergunta": "Preencha este documento",
        "anexos": [(str(selected), selected.name)],
        "_attachment_consent": AttachmentConsent((str(selected),)),
    }
    cleaned, decision = prepare_ingress(prompt, access_settings)
    assert decision.grant.attached_paths == {str(selected.resolve())}
    assert not decision.denial
    assert get_allowed_roots() == roots
    assert cleaned["anexos"] == prompt["anexos"]
    for consent in ({"paths": [str(selected)]}, AttachmentConsent(())):
        prompt["_attachment_consent"] = consent
        with pytest.raises(PermissionError):
            prepare_ingress(prompt, access_settings)


def test_attachment_is_not_touched_on_denial(access_settings, monkeypatch):
    import core.module_access_context as ingress

    monkeypatch.setattr(ingress, "_validated_prompt_paths", forbidden)
    cleaned, decision = prepare_ingress(
        {
            "pergunta": "Preencha o anexo com dados do meu estoque",
            "anexos": [("missing.docx", "form.docx")],
        },
        access_settings,
    )
    assert access_reply(decision).startswith("Sem permissão")


@pytest.mark.parametrize("text", ["Olá, consulte meu estoque", "TAREFA: quem sou eu?"])
def test_common_engine_denies_before_task_model_commands_or_context(
    access_settings, monkeypatch, text
):
    import ai.engine as engine
    import ai.task_runtime as tasks

    for name in ("loop_react", "executar_comando", "_responder_lista_estoque_direta"):
        monkeypatch.setattr(engine, name, forbidden)
    monkeypatch.setattr(tasks, "handle_task_command", forbidden)
    chunks = []
    result = engine.gerar_resposta({"pergunta": text}, None, None, chunks.append)
    assert result.startswith("Sem permissão")
    assert chunks == [result]
    assert current_access() is None


def test_vision_denies_before_opening_image_or_preparing_model(access_settings, monkeypatch):
    import ai.engine as engine

    monkeypatch.setattr(engine, "_ensure_vision_manager", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    result = engine.gerar_resposta_com_imagem(
        "missing.png", "Consulte meu estoque e analise a imagem"
    )
    assert result.startswith("Sem permissão para acessar ESTOQUE")


def test_agenda_context_does_not_instantiate_service_without_access(access_settings, monkeypatch):
    import ai.react as react
    import core.agenda as agenda

    monkeypatch.setattr(agenda, "get_agenda_service", forbidden)
    decision = preflight_access("Explique energia solar", settings=access_settings, scope="a")
    with bind_module_access(decision):
        assert react._agenda_prompt_context() == ""


def test_common_engine_passes_general_question_to_model_loop_with_minimal_context(
    access_settings, monkeypatch
):
    import ai.engine as engine

    received = []
    monkeypatch.setattr(engine, "executar_comando", forbidden)
    monkeypatch.setattr(engine, "_responder_lista_estoque_direta", forbidden)
    monkeypatch.setattr(engine, "_responder_rapido", lambda text: None)

    def loop(prompt, **kwargs):
        received.append(prompt)
        assert not module_context_allowed("memory")
        assert not module_context_allowed("knowledge")
        return "Explicação pelo modelo de teste"

    monkeypatch.setattr("ai.general_response.answer_general", loop)
    result = engine.gerar_resposta(
        {
            "pergunta": "Explique energia solar",
            "memorias_relevantes": ["PRIVATE"],
            "historico": [{"role": "assistant", "content": "PRIVATE"}],
        }
    )
    assert result == "Explicação pelo modelo de teste"
    assert len(received) == 1
    assert received[0]["memorias_relevantes"] == []
    assert received[0]["historico"] == []
    assert current_access() is None


def test_common_engine_cleaned_stock_request_preserves_authorized_handler(
    access_settings, monkeypatch
):
    import ai.engine as engine

    observed = []
    monkeypatch.setattr(engine, "executar_comando", lambda question: None)
    monkeypatch.setattr(engine, "_responder_rapido", lambda question: None)
    monkeypatch.setattr(engine, "loop_react", forbidden)

    def handler(question):
        observed.append(question)
        assert current_access().grant.modules == {"inventory"}
        return "Estoque de teste"

    monkeypatch.setattr(engine, "_responder_lista_estoque_direta", handler)
    result = engine.gerar_resposta({"pergunta": "acesse ESTOQUE e consulte meu estoque"})
    assert result == "Estoque de teste"
    assert observed == ["consulte meu estoque"]
    assert current_access() is None


def test_cancel_before_common_preflight_remains_a_cancellation(access_settings):
    import ai.engine as engine

    with pytest.raises(OperationCancelled):
        engine.gerar_resposta({"pergunta": "Consulte meu estoque"}, should_cancel=lambda: True)
    assert current_access() is None


def test_cancel_during_attachment_validation_does_not_leave_context(
    access_settings, tmp_path, monkeypatch
):
    import core.file_security as security

    selected = access_settings.data_dir / "chosen.txt"
    selected.parent.mkdir(parents=True, exist_ok=True)
    selected.write_text("Attached", encoding="utf-8")
    cancelled = threading.Event()

    def cancel_on_validation(path):
        cancelled.set()
        return selected

    monkeypatch.setattr(security, "validate_path", cancel_on_validation)
    with bind_control(cancelled.is_set), pytest.raises(OperationCancelled):
        cleaned, decision = prepare_ingress(
            {"pergunta": "Preencha o anexo", "anexos": [(str(selected), selected.name)]},
            access_settings,
        )
    assert current_access() is None


def test_memory_extraction_requires_current_permission(access_settings, monkeypatch):
    import core.memory as memory

    access_settings.memory.auto_extract_facts = True
    calls = []
    monkeypatch.setattr(
        memory, "extract_and_store_async", lambda messages, **kw: calls.append(messages)
    )
    chat = coordinator(access_settings, lambda prompt, **kw: "General", prepare=lambda status: None)
    try:
        job = chat.submit(message="Explique energia solar")
        assert terminal(chat, job)["status"] == "completed"
        assert calls == []
    finally:
        chat.shutdown()


def test_authorized_memory_search_has_only_allowed_topics(access_settings):
    queries = []
    prompts = []
    chat = coordinator(
        access_settings, lambda prompt, **kw: prompts.append(prompt) or "Memory answer"
    )
    chat.memory_service = SimpleNamespace(
        search_multi=lambda items: queries.extend(items) or ["Allowed fact"]
    )
    conversation = chat.conversations.create()
    stock = preflight_access(
        "acesse ESTOQUE e consulte meu estoque", settings=access_settings, scope=conversation["id"]
    )
    chat.conversations.add_message(
        conversation["id"], "user", "Private old stock topic", metadata=access_metadata(stock)
    )
    try:
        job = chat.submit(
            message="acesse MEMÓRIAS e procure nas minhas memórias",
            conversation_id=conversation["id"],
        )
        assert terminal(chat, job)["status"] == "completed"
        assert queries == ["procure nas minhas memórias"]
        assert prompts[0]["memorias_relevantes"] == ["Allowed fact"]
        assert "Private old stock topic" not in str(prompts[0]["historico"])
    finally:
        chat.shutdown()


def test_memory_read_does_not_start_another_model_for_extraction(access_settings, monkeypatch):
    import core.memory as memory

    access_settings.memory.auto_extract_facts = True
    monkeypatch.setattr(memory, "extract_and_store_async", forbidden)
    chat = coordinator(access_settings, lambda prompt, **kwargs: "Allowed fact")
    chat.memory_service = SimpleNamespace(search_multi=lambda queries: ["Allowed fact"])
    try:
        job = chat.submit(message="acesse MEMÓRIAS e procure nas minhas memórias")
        assert terminal(chat, job)["status"] == "completed"
    finally:
        chat.shutdown()


def test_authorized_fact_extraction_uses_only_current_user_statement(access_settings, monkeypatch):
    import core.memory as memory

    access_settings.memory.auto_extract_facts = True
    captures = []
    monkeypatch.setattr(
        memory, "extract_and_store_async", lambda messages, **kw: captures.append(messages)
    )
    chat = coordinator(
        access_settings,
        lambda prompt, **kwargs: "Unverified assistant hypothesis",
        prepare=lambda status: None,
    )
    try:
        job = chat.submit(message="acesse MEMÓRIAS e memorize que eu sou professor")
        assert terminal(chat, job)["status"] == "completed"
        assert len(captures) == 1
        assert captures[0] == [
            {"role": "user", "content": "acesse MEMÓRIAS e memorize que eu sou professor"}
        ]
    finally:
        chat.shutdown()


def test_async_memory_worker_keeps_original_scope(access_settings, monkeypatch):
    import core.memory as memory

    captured = []
    done = threading.Event()

    def remember(messages, **kwargs):
        captured.append(current_access().grant)
        done.set()

    monkeypatch.setattr(memory, "remember_from_turn", remember)
    decision = preflight_access(
        "acesse MEMÓRIAS e memorize que eu sou professor", settings=access_settings, scope="a"
    )
    with bind_module_access(decision):
        memory.extract_and_store_async(
            [{"role": "user", "content": "Eu sou professor"}], conversation_id="a"
        )
    assert done.wait(timeout=2)
    assert captured == [decision.grant]
    assert current_access() is None
