"""Real local coordination/artifacts with temporary stores and a simulated WhatsApp transport."""

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from core.chat_service import ChatBusyError, ChatCoordinator
from core.conversations import ConversationManager
from core.inventory import InventoryService
from core.module_access_context import current_access
from core.operations import BusinessOperationsService
from core.resource_access import bind_principal, principal_for_user
from core.settings import Settings
from core.users import UserRole, UserService
from core.web_api.events import EventHub
from core.whatsapp import DeliveryUnavailableError, WhatsAppService, route_whatsapp_message
from core.workflows import BusinessWorkflowService

SELF = "5514999999999@s.whatsapp.net"
CONTACT = "5514888888888@s.whatsapp.net"


def forbidden(*args, **kwargs):
    raise AssertionError("unnecessary model, private source or external resource")


@pytest.fixture
def remote(tmp_path, monkeypatch):
    import ai.tools as tools
    import ai.engine as engine
    import ai.react as react
    import core.inventory as inventory_module
    import core.operations as operations_module
    import core.memory as memory
    import core.settings as config
    import core.workflows as workflows

    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "inventory.json",
        memorias_file=tmp_path / "memory.json",
    )
    settings.agent.explicit_module_access = True
    settings.memory.auto_extract_facts = False
    settings.modules.set_enabled(
        ["chat", "settings", "inventory", "knowledge", "reports", "customers", "notifications"]
    )
    for module in (config, tools, engine, react):
        monkeypatch.setattr(module, "get_settings", lambda: settings)
    monkeypatch.setattr(memory, "get_memory_service", forbidden)
    inventory = InventoryService(settings=settings, data_file=settings.inventory_file)
    inventory.adicionar_item("Filtro de teste", "Peças", 7, 2, 20)
    operations = BusinessOperationsService(settings=settings, inventory_service=inventory)
    monkeypatch.setattr(inventory_module, "get_inventory_service", lambda: inventory)
    monkeypatch.setattr(operations_module, "get_operations_service", lambda: operations)
    monkeypatch.setattr(react, "get_multi_model_manager", forbidden)
    workflow = BusinessWorkflowService(
        settings=settings,
        operations_service=operations,
        relationship_service=SimpleNamespace(list_customers=forbidden, list_suppliers=forbidden),
    )
    monkeypatch.setattr(workflows, "get_workflow_service", lambda: workflow)
    users = UserService(settings.data_dir)
    owner = users.register("owner@example.test", "temporary-password-123")
    hub = EventHub()
    chat = ChatCoordinator(
        settings=settings,
        event_hub=hub,
        conversation_manager=ConversationManager(settings.data_dir / "conversations"),
        responder=engine.gerar_resposta,
        image_responder=forbidden,
        ensure_model_ready=forbidden,
    )
    service = WhatsAppService(
        settings=settings, coordinator=chat, user_service=users, event_hub=hub
    )
    service.config.update(owner_id=owner.id, enabled=True)
    service._state = "connected"
    service._self_ids = {SELF}
    calls = []

    def rpc(action, **kwargs):
        calls.append((action, kwargs))
        if action == "resolve":
            return {"matches": [{"jid": CONTACT, "name": "Contato de teste"}]}
        return {"message_id": "test-result"}

    service._rpc = rpc
    # A inspeção que representa o dono deve usar a identidade da conta, como a API.
    with bind_principal(principal_for_user(owner)):
        yield SimpleNamespace(
            service=service,
            chat=chat,
            settings=settings,
            owner=owner,
            users=users,
            calls=calls,
            inventory=inventory,
            hub=hub,
            rpc=rpc,
        )
    chat.shutdown()
    service.shutdown()
    service.db.close()
    assert current_access() is None


def receive(remote, text, message_id="message-1", **kwargs):
    remote.service.receive(
        {"type": "message", "id": message_id, "jid": SELF, "from_me": True, "text": text, **kwargs}
    )


def run(remote, text, message_id="message-1", **kwargs):
    receive(remote, text, message_id, **kwargs)
    row = remote.service.db.execute(
        "SELECT id,jid,text FROM inbox WHERE id=? AND state='queued'", (message_id,)
    ).fetchone()
    if row:
        remote.service._control(row)
    remote.service._tick()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        row = remote.service.db.execute(
            "SELECT state,job_id FROM inbox WHERE id=?", (message_id,)
        ).fetchone()
        if row and row[0] in {"completed", "failed", "cancelled"}:
            if row[1] and remote.chat._jobs[row[1]].future:
                remote.chat._jobs[row[1]].future.result(timeout=3)
            return remote.chat.get_job(row[1]) if row[1] else None
        time.sleep(0.01)
        remote.service._tick()
    pytest.fail("isolated WhatsApp turn did not finish")


def texts(remote, jid=SELF):
    return [
        payload["text"]
        for action, payload in remote.calls
        if action == "send" and payload["jid"] == jid and "path" not in payload
    ]


@pytest.mark.parametrize(
    "question,module",
    [
        ("Celsius, gere um relatório de estoque", "ESTOQUE"),
        ("o projeto celsius faz parte da incubadora do TecUnimar?", "MEMÓRIAS"),
    ],
)
def test_private_denial_is_delivered_immediately_without_model_executor_or_false_work_notice(
    remote, monkeypatch, question, module
):
    monkeypatch.setattr(remote.chat._executor, "submit", forbidden)
    job = run(remote, question)
    assert job["status"] == "completed"
    assert job["timings"]["model_state"] == "not_used"
    assert len(texts(remote)) == 1
    assert f"Sem permissão para acessar {module}" in texts(remote)[0]
    assert f"acesse {module}" in texts(remote)[0]
    assert "Estou trabalhando" not in texts(remote)[0]
    assert not job["attachments"]


@pytest.mark.parametrize(
    "question",
    [
        "Acesse, agenda e verifique todos os compromissos listados.",
        "Acesse, agenda e liste todos os compromissos marcados.",
    ],
)
def test_agenda_comma_command_returns_actual_records_on_whatsapp(remote, monkeypatch, question):
    from datetime import datetime, timedelta
    from core.agenda import AgendaService
    from core.business_records import BusinessRecordService

    records = BusinessRecordService(data_file=remote.settings.data_dir / "agenda-test.json")
    records.save_record(
        "agenda",
        "Compromisso distante de teste",
        {"data_hora": (datetime.now() + timedelta(days=400)).strftime("%d/%m/%Y %H:%M")},
    )
    monkeypatch.setattr("core.agenda.get_agenda_service", lambda: AgendaService(records))
    monkeypatch.setattr("ai.engine.loop_react", forbidden)
    job = run(remote, question)
    assert job["status"] == "completed"
    assert job["timings"]["model_state"] == "not_used"
    assert job["access_modules"] == ["agenda"]
    assert "Compromisso distante de teste" in "\n".join(texts(remote))
    assert "AUTORIZAR" not in "\n".join(texts(remote))
    assert not job["attachments"]


@pytest.mark.parametrize(
    "message", ["quem é voce?", "olá me diga as suas capacidades", "TAREFA: Boa tarde"]
)
def test_fast_chat_does_not_enter_model_or_executor(remote, monkeypatch, message):
    monkeypatch.setattr(remote.chat._executor, "submit", forbidden)
    job = run(remote, message)
    assert job["status"] == "completed" and job["response"]
    assert job["timings"]["model_state"] == "not_used"
    assert job["access_modules"] == []
    assert len(texts(remote)) == 1
    assert remote.service._active is None


@pytest.mark.parametrize("format_name", ["PDF", "DOCX"])
def test_authorized_stock_report_has_real_registered_file_and_no_other_sources(remote, format_name):
    job = run(remote, f"Olá, acesse ESTOQUE e gere um relatório de estoque em {format_name}")
    assert job["status"] == "completed", job["response"]
    assert job["access_modules"] == ["inventory"]
    assert job["attachments"], job["response"]
    document_payloads = [
        payload for action, payload in remote.calls if action == "send" and "path" in payload
    ]
    assert len(document_payloads) == 1
    output = remote.chat.outputs.get(job["attachments"][0]["id"])
    assert document_payloads[0]["path"] == str(output.path)
    assert document_payloads[0]["jid"] == SELF
    assert output.path.is_file() and output.path.stat().st_size > 200
    assert all(str(remote.settings.data_dir) not in text for text in texts(remote))
    if format_name == "PDF":
        from pypdf import PdfReader

        content = "\n".join(page.extract_text() for page in PdfReader(output.path).pages)
    else:
        from docx import Document

        content = "\n".join(paragraph.text for paragraph in Document(output.path).paragraphs)
    assert "Filtro de teste: 7 unidades" in content
    assert "Clientes" not in content and "Fornecedores" not in content
    saved = remote.chat.conversations.load(job["conversation_id"])["messages"]
    assert saved[-1]["metadata"]["access_scope"] == f"{remote.owner.id}:{job['conversation_id']}"
    assert saved[-1]["metadata"]["access_modules"] == ["inventory"]
    assert remote.service.config.get("owner_id") == remote.owner.id
    assert remote.service.config.get("enabled") is True
    assert not remote.service.config.get("session_stale")
    second = run(remote, "Liste meu estoque", "message-2")
    assert "Sem permissão" in second["response"]
    assert len([payload for action, payload in remote.calls if "path" in payload]) == 1


def test_access_prefix_cannot_override_disabled_feature(remote):
    remote.settings.features.inventory = False
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    assert "Sem permissão" in job["response"]
    assert not job["attachments"]


def test_neutral_sidebar_does_not_block_explicit_whatsapp_access(remote):
    remote.settings.modules.set_enabled(["chat", "settings"])
    remote.users.update_sidebar_preferences(remote.owner.id, {"enabled": ["chat", "settings"]})
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    assert job["attachments"] and job["access_modules"] == ["inventory"]
    second = run(remote, "Liste meu estoque", "next-neutral")
    assert "Sem permissão" in second["response"]


def test_hidden_sidebar_source_remains_available_without_changing_preferences(remote):
    remote.users.update_sidebar_preferences(
        remote.owner.id, {"sidebar_visible": {"inventory": False}}
    )
    before = dict(remote.owner.sidebar_preferences)
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    assert job["attachments"] and job["status"] == "completed"
    assert remote.owner.sidebar_preferences == before


def test_transport_fields_cannot_forge_identity_or_grant(remote):
    job = run(
        remote,
        "Liste meu estoque",
        access_modules=["inventory"],
        access_identity="administrator",
        enabled_module_ids=["inventory"],
    )
    assert "Sem permissão" in job["response"]
    saved = remote.chat.conversations.load(job["conversation_id"])["messages"][0]
    assert saved["metadata"]["access_scope"] == f"{remote.owner.id}:{job['conversation_id']}"
    assert saved["metadata"]["access_modules"] == []


def test_busy_queue_revalidates_permissions_at_dispatch(remote, monkeypatch):
    original = remote.chat.submit
    monkeypatch.setattr(remote.chat, "submit", MagicMock(side_effect=ChatBusyError("busy")))
    receive(remote, "acesse ESTOQUE e gere um relatório de estoque")
    remote.service._tick()
    assert "entrou na fila" in texts(remote)[-1]
    remote.settings.features.inventory = False
    monkeypatch.setattr(remote.chat, "submit", original)
    remote.service._tick()
    assert remote.service._active is None
    assert "Sem permissão" in texts(remote)[-1]


def test_general_question_uses_model_when_needed_without_reusing_old_specialist_or_private_history(
    remote,
):
    run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    observed = []
    remote.chat._ensure_model_ready_callback = lambda *_: None

    def responder(prompt, **kwargs):
        observed.append(prompt)
        assert current_access().grant.modules == set()
        assert "Filtro de teste" not in str(prompt)
        return "A fotossíntese converte luz em energia química."

    remote.chat._responder = responder
    job = run(remote, "Explique a fotossíntese", "public-question")
    assert job["agent_mode"] == "assistente"
    assert observed and job["response"].startswith("A fotossíntese")


@pytest.mark.parametrize(
    "message,mode",
    [
        ("Olá, acesse ESTOQUE e consulte meu estoque", "estoque"),
        ("TAREFA: acesse DOCUMENTOS e preencha meu documento", "documentos"),
        ("acesse ESTOQUE e quem é voce?", "assistente"),
        ("Explique como funciona uma planta", "assistente"),
    ],
)
def test_routing_preserves_prefix_and_does_not_force_previous_specialist(message, mode):
    routed, actual_mode = route_whatsapp_message(message, "documentos")
    assert actual_mode == mode
    if "acesse" in message:
        assert "acesse" in routed


def test_help_is_plain_and_uses_real_personal_choices(remote):
    remote.users.update_sidebar_preferences(
        remote.owner.id, {"enabled": ["chat", "settings", "knowledge"]}
    )
    run(remote, "AJUDA")
    assert "somente para aquele pedido" in texts(remote)[-1]
    assert "CLIENTES" in texts(remote)[-1] and "ESTOQUE" in texts(remote)[-1]
    assert "|" not in texts(remote)[-1]


def test_contact_lookup_requires_access_before_resolving_any_contact(remote):
    run(remote, "mande mensagem para João: olá")
    assert "Sem permissão para acessar CANAIS E NOTIFICAÇÕES" in texts(remote)[-1]
    assert not any(action == "resolve" for action, _ in remote.calls)
    assert not texts(remote, CONTACT)


def propose_contact(remote):
    run(remote, "acesse CANAIS E NOTIFICAÇÕES e mande mensagem para João: mensagem de teste")
    assert not texts(remote, CONTACT)
    return remote.service.db.execute("SELECT code FROM confirmations").fetchone()[0]


def test_contact_confirmation_restores_same_scoped_access_and_is_single_use(remote):
    code = propose_contact(remote)
    run(remote, "CONFIRMAR " + code, "confirm")
    assert texts(remote, CONTACT) == ["mensagem de teste"]
    run(remote, "CONFIRMAR " + code, "confirm-again")
    assert len(texts(remote, CONTACT)) == 1
    assert current_access() is None


@pytest.mark.parametrize(
    "change",
    ["user", "module", "conversation", "body", "recipient", "legacy", "array", "null", "owner"],
)
def test_contact_confirmation_rejects_revocation_changed_scope_or_changed_proposal(
    remote, change, monkeypatch
):
    code = propose_contact(remote)
    if change == "user":
        remote.users.update_user(remote.owner.id, is_active=False)
    elif change == "module":
        from dataclasses import replace
        import core.modules as modules

        catalog = tuple(
            replace(i, status="preparing") if i.id == "notifications" else i
            for i in modules.module_catalog()
        )
        monkeypatch.setattr(modules, "module_catalog", lambda: catalog)
    elif change == "conversation":
        remote.service._conversation_id = "abcdef123456"
    elif change == "body":
        remote.service.db.execute("UPDATE confirmations SET body='alterado'")
    elif change == "recipient":
        remote.service.db.execute(
            "UPDATE confirmations SET recipient='5514000000000@s.whatsapp.net'"
        )
    elif change == "legacy":
        remote.service.db.execute("UPDATE confirmations SET authorization=''")
    elif change in {"array", "null"}:
        remote.service.db.execute(
            "UPDATE confirmations SET authorization=?", ("[]" if change == "array" else "null",)
        )
    else:
        remote.users.update_user(remote.owner.id, role=UserRole.VIEWER)
    remote.service.db.commit()
    receive(remote, "CONFIRMAR " + code, "confirm")
    remote.service._tick()
    assert not texts(remote, CONTACT)
    assert not any(
        action == "send" and payload.get("jid") == "5514000000000@s.whatsapp.net"
        for action, payload in remote.calls
    )


@pytest.mark.parametrize("change", ["user", "module", "owner", "phone"])
def test_deferred_result_delivery_never_bypasses_revoked_access(remote, change):
    def unavailable(action, **kwargs):
        if "path" in kwargs or "Relatorio gerado" in kwargs.get("text", ""):
            raise DeliveryUnavailableError("offline")
        return remote.rpc(action, **kwargs)

    remote.service._rpc = unavailable
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    assert job["attachments"]
    assert remote.service.outbox.counts({SELF})["queued"] >= 1
    if change == "user":
        remote.users.update_user(remote.owner.id, is_active=False)
    elif change == "module":
        remote.settings.features.inventory = False
    elif change == "owner":
        second = remote.users.register("second@example.test", "temporary-password-123")
        remote.service.config["owner_id"] = second.id
    else:
        remote.service._self_ids = {"5514111111111@s.whatsapp.net"}
    remote.service._rpc = remote.rpc
    remote.service._tick()
    assert not any(action == "send" and "path" in payload for action, payload in remote.calls)
    assert not any("Filtro de teste" in payload.get("text", "") for action, payload in remote.calls)


def test_reconnect_and_explicit_retry_only_deliver_original_outputs_without_rerunning(
    remote, monkeypatch
):
    def unavailable(action, **kwargs):
        if "path" in kwargs:
            raise RuntimeError("uncertain delivery")
        return remote.rpc(action, **kwargs)

    remote.service._rpc = unavailable
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    assert remote.service.outbox.counts({SELF})["uncertain"] == 1
    assert job["attachments"]
    monkeypatch.setattr(remote.chat, "submit", forbidden)
    remote.service._rpc = remote.rpc
    run(remote, "REENVIAR RESULTADO", "retry")
    remote.service._tick()
    files = [payload for action, payload in remote.calls if "path" in payload]
    assert len(files) == 1
    assert files[0]["path"] == str(remote.chat.outputs.get(job["attachments"][0]["id"]).path)


def test_legacy_delivery_is_not_automatically_released_under_new_policy(remote):
    remote.service.outbox.enqueue("legacy-result", SELF, {"response": "OLD_PRIVATE_RESULT"})
    remote.service._tick()
    assert not texts(remote)
    assert remote.service.outbox.counts({SELF})["failed"] == 1


def test_result_with_table_is_readable_in_transport(remote):
    remote.chat._ensure_model_ready_callback = lambda *_: None
    remote.chat._responder = lambda *a, **k: (
        "# Comparação\n| Opção | Vantagem |\n|---|---|\n| A | Simples |"
    )
    run(remote, "Compare as opções em uma tabela")
    assert "• A\n  Vantagem: Simples" in texts(remote)[-1]
    assert "|---|" not in texts(remote)[-1]


def test_cancel_active_request_does_not_leave_access_or_replay_work(remote):
    started = threading.Event()
    remote.chat._ensure_model_ready_callback = lambda *_: None

    def slow_responder(prompt, *, should_cancel, **kwargs):
        from core.operation_control import check_control

        started.set()
        while not should_cancel():
            time.sleep(0.01)
        check_control(should_cancel)

    remote.chat._responder = slow_responder
    receive(remote, "acesse ESTOQUE e compare meu estoque com a demanda")
    remote.service._tick()
    assert started.wait(2)
    job_id = remote.service._active["job_id"]
    run(remote, "CANCELAR", "cancel")
    deadline = time.monotonic() + 3
    while remote.service._active and time.monotonic() < deadline:
        remote.service._tick()
        time.sleep(0.01)
    assert remote.chat.get_job(job_id)["status"] == "cancelled"
    assert remote.service._active is None
    assert current_access() is None


@pytest.mark.parametrize("outcome", ["completed", "failed", "cancelled"])
def test_terminal_event_observes_restored_sources_before_publishing(remote, outcome, monkeypatch):
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_checkpoint import capture_access, restore_access
    from core.module_access_context import bind_module_access
    from core.operation_control import OperationCancelled

    conversation = remote.chat.conversations.create()
    scope = f"{remote.owner.id}:{conversation['id']}"
    decision = decide_module_access(
        parse_module_access("acesse ESTOQUE e execute"),
        permitted_modules=["inventory"],
        scope=scope,
    )
    with bind_module_access(decision):
        record = capture_access(mode="estoque", paths=())
    seen = []
    publish = remote.hub.publish

    def observe(event, payload):
        if event == f"chat.{outcome}":
            seen.append(remote.chat.get_job(payload["job_id"])["access_modules"])
        return publish(event, payload)

    monkeypatch.setattr(remote.hub, "publish", observe)

    def responder(prompt, **kwargs):
        restored = restore_access(record, settings=remote.settings)
        with bind_module_access(restored):
            if outcome == "failed":
                raise ValueError("simulated failure after authorized read")
            if outcome == "cancelled":
                raise OperationCancelled()
            return "Authorized saved result"

    remote.chat._responder = responder
    remote.service._conversation_id = conversation["id"]
    job = run(remote, "AUTORIZAR ABCD1234")
    assert job["status"] == outcome
    assert seen == [["inventory"]]


def test_stock_write_approval_and_resume_keep_original_access_without_repeating_mutation(
    remote, monkeypatch
):
    import re
    import ai.engine as engine

    remote.chat._ensure_model_ready_callback = lambda *_: None
    item = remote.inventory.get_all_items()[0]

    def planned_loop(prompt, *, task_session, **kwargs):
        if not task_session.task["steps"]:
            task_session.queue(
                [],
                [
                    {
                        "id": "entry",
                        "function": {
                            "name": "entrada_estoque",
                            "arguments": {"item_id": item.id, "quantidade": 3},
                        },
                    }
                ],
                {"entrada_estoque"},
            )
        task_session.drain()
        task_session.finish("Movimentação verificada.")
        return "Movimentação verificada.", []

    monkeypatch.setattr(engine, "loop_react", planned_loop)
    before = remote.inventory.get_all_items()[0].quantidade
    proposal = run(
        remote, "acesse ESTOQUE e dê entrada de 3 unidades de Filtro de teste no estoque"
    )
    code = re.search(r"AUTORIZAR\s+([A-Z0-9]{6,12})", proposal["response"])
    assert code, proposal["response"]
    assert remote.inventory.get_all_items()[0].quantidade == before
    accepted = run(remote, "AUTORIZAR " + code[1], "authorize")
    assert accepted["access_modules"] == ["inventory"]
    assert remote.inventory.get_all_items()[0].quantidade == before + 3
    run(remote, "AUTORIZAR " + code[1], "authorize-again")
    assert remote.inventory.get_all_items()[0].quantidade == before + 3
    task = re.search(r"Tarefa ([a-f0-9]{12})", accepted["response"])
    assert task, accepted["response"]
    resumed = run(remote, "RETOMAR " + task[1], "resume")
    assert "encerrada" in resumed["response"] or "completed" in resumed["response"]
    assert remote.inventory.get_all_items()[0].quantidade == before + 3


def test_cancellation_is_not_published_as_finished_before_saved_response_is_ready(
    remote, monkeypatch
):
    from core.operation_control import OperationCancelled

    original = remote.chat.conversations.add_message
    observed = []

    def observe(*args, **kwargs):
        if kwargs.get("metadata", {}).get("interrupted"):
            current = next(iter(remote.chat._jobs.values()))
            observed.append(current.status)
        return original(*args, **kwargs)

    monkeypatch.setattr(remote.chat.conversations, "add_message", observe)
    remote.chat._ensure_model_ready_callback = lambda *_: None
    remote.chat._responder = lambda *a, **k: (_ for _ in ()).throw(OperationCancelled())
    job = run(remote, "Explique a fotossíntese")
    assert job["status"] == "cancelled"
    assert observed == ["running"]


def test_status_does_not_repeat_private_progress_without_new_access(remote):
    started = threading.Event()
    remote.chat._ensure_model_ready_callback = lambda *_: None

    def responder(prompt, *, should_cancel, fn_status, **kwargs):
        from core.operation_control import check_control

        fn_status("PRIVATE_CUSTOMER_IDENTIFIER")
        started.set()
        while not should_cancel():
            time.sleep(0.01)
        check_control(should_cancel)

    remote.chat._responder = responder
    receive(remote, "acesse CLIENTES e analise meus clientes")
    remote.service._tick()
    try:
        assert started.wait(2)
        run(remote, "STATUS", "status")
        assert "PRIVATE_CUSTOMER_IDENTIFIER" not in texts(remote)[-1]
        assert "Estou trabalhando" in texts(remote)[-1]
    finally:
        run(remote, "CANCELAR", "cancel")


def test_contact_confirmation_survives_restart_without_repairing_account(remote):
    code = propose_contact(remote)
    remote.service._save_config()
    restarted = WhatsAppService(
        settings=remote.settings,
        coordinator=remote.chat,
        user_service=remote.users,
        event_hub=remote.hub,
    )
    try:
        restarted._state = "connected"
        restarted._self_ids = {SELF}
        restarted._rpc = remote.rpc
        assert restarted.config["owner_id"] == remote.owner.id
        assert restarted._control(("confirm-after-restart", SELF, "CONFIRMAR " + code))
        assert texts(remote, CONTACT) == ["mensagem de teste"]
        assert restarted.db.execute("SELECT state FROM confirmations").fetchone()[0] == "sending"
    finally:
        restarted.shutdown()
        restarted.db.close()


def test_missing_registered_output_fails_delivery_without_rerunning_task(remote, monkeypatch):
    def unavailable(action, **kwargs):
        if "path" in kwargs:
            raise DeliveryUnavailableError("offline")
        return remote.rpc(action, **kwargs)

    remote.service._rpc = unavailable
    job = run(remote, "acesse ESTOQUE e gere um relatório de estoque")
    output = remote.chat.outputs.get(job["attachments"][0]["id"])
    assert output.path.is_relative_to(remote.settings.data_dir)
    output.path.unlink()
    monkeypatch.setattr(remote.chat, "submit", forbidden)
    remote.service._rpc = remote.rpc
    remote.service._tick()
    assert not any("path" in payload for action, payload in remote.calls)
    assert remote.service.outbox.counts({SELF})["failed"] == 1
    assert "Um arquivo não pôde ser enviado" in remote.service._error
