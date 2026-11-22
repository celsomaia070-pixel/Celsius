"""Durable authorization tests use temporary stores and scripted tools, never a model."""

import re
import threading
from importlib import import_module
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import ai.engine as engine
import ai.react as react
import ai.tools as tools
from ai.task_runtime import TaskSession, handle_task_command
from ai.tool_result import ToolResult
from core.agent_tasks import AgentTaskStore
from core.module_access import MODULE_ACCESS_NAMES, decide_module_access, parse_module_access
from core.module_access_checkpoint import capture_access, restore_access
from core.module_access_context import (
    access_metadata,
    approval_outcome,
    bind_agent_mode,
    bind_module_access,
    current_access,
    prepare_ingress,
    remember_output,
)
from core.operation_control import OperationCancelled, bind_control
from core.settings import Settings
from core.sqlite_store import connect
from core.tool_approval import ToolApprovalStore


@pytest.fixture
def settings(tmp_path, monkeypatch):
    import core.decisions as decisions
    import core.settings as config

    value = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        inventory_file=tmp_path / "inventory.json",
        memorias_file=tmp_path / "memorias.json",
    )
    value.agent.explicit_module_access = True
    value.modules.enabled = list(MODULE_ACCESS_NAMES.keys() - {"memory"})
    for module in (config, engine, react, tools):
        monkeypatch.setattr(module, "get_settings", lambda: value)
    monkeypatch.setattr(decisions, "get_decision_client", lambda: SimpleNamespace(enabled=False))
    return value


def decision(text="continue", *, scope="owner:conversation", available=None, paths=()):
    return decide_module_access(
        parse_module_access(text),
        scope=scope,
        attached_paths=paths,
        permitted_modules=MODULE_ACCESS_NAMES if available is None else available,
    )


@pytest.fixture
def runtime(settings, monkeypatch):
    effects = []
    seen = []

    def execute(name, args, **kwargs):
        effects.append((name, dict(args), current_access().grant))
        return ToolResult.success(name, "Quantidade atualizada.")

    monkeypatch.setattr(tools, "executar_ferramenta", execute)

    def loop(prompt, *, task_session, **kwargs):
        seen.append(current_access().grant)
        if not task_session.task["steps"]:
            task_session.queue(
                [],
                [
                    {
                        "id": "entry",
                        "function": {
                            "name": "entrada_estoque",
                            "arguments": {"item_id": "item", "quantidade": 2},
                        },
                    }
                ],
                {"entrada_estoque"},
            )
            task_session.drain()
        task_session.finish("Quantidade atualizada.")
        return "Quantidade atualizada.", []

    def run(
        text,
        *,
        scope="owner:conversation",
        available=None,
        selected_loop=loop,
        should_cancel=None,
        extra=None,
        paths=(),
    ):
        context = decision(text, scope=scope, available=available, paths=paths)
        with bind_module_access(context):
            prompt, _ = prepare_ingress(
                {
                    "pergunta": text,
                    "approval_scope": "conversation",
                    "agent_mode": "estoque",
                    **(extra or {}),
                },
                settings,
            )
            reply = handle_task_command(
                prompt,
                settings=settings,
                loop=selected_loop,
                should_cancel=should_cancel,
            )
            metadata = access_metadata(context)
        assert current_access() is None
        return reply, metadata

    def pending():
        reply, _ = run("acesse ESTOQUE e TAREFA: ajuste a quantidade do item")
        task = AgentTaskStore(settings.data_dir / "agent_tasks.db").list("owner:conversation")[0]
        assert task["status"] == "waiting_confirmation", reply
        return task

    return SimpleNamespace(run=run, pending=pending, effects=effects, seen=seen, loop=loop)


def test_legitimate_confirmation_restores_original_sources_and_tags_history(settings, runtime):
    task = runtime.pending()
    code = task["steps"][0]["approval_code"]
    reply, metadata = runtime.run(f"AUTORIZAR {code}")
    assert "concluida" in reply
    assert len(runtime.effects) == 1
    assert runtime.effects[0][2].modules == {"inventory"}
    assert metadata["access_modules"] == ["inventory"]
    saved = AgentTaskStore(settings.data_dir / "agent_tasks.db").get(task["id"], task["scope"])
    assert saved["authorization_closed"] is True
    reply, _ = runtime.run(f"AUTORIZAR {code}")
    assert reply is None and len(runtime.effects) == 1


@pytest.mark.parametrize("scope", ["other:conversation", "owner:other"])
def test_wrong_identity_or_conversation_cannot_resume(settings, runtime, scope):
    task = runtime.pending()
    reply, _ = runtime.run(f"RETOMAR {task['id']}", scope=scope)
    assert "nao encontrada" in reply
    reply, _ = runtime.run(f"AUTORIZAR {task['steps'][0]['approval_code']}", scope=scope)
    assert reply is None
    assert not runtime.effects and len(runtime.seen) == 1


@pytest.mark.parametrize("revocation", ["account", "feature", "configured"])
def test_current_permissions_rechecked_without_model(settings, runtime, revocation, monkeypatch):
    task = runtime.pending()
    available = None
    if revocation == "account":
        available = set(MODULE_ACCESS_NAMES) - {"inventory"}
    elif revocation == "feature":
        settings.features.inventory = False
    else:
        from dataclasses import replace
        import core.modules as modules

        catalog = tuple(
            replace(i, status="preparing") if i.id == "inventory" else i
            for i in modules.module_catalog()
        )
        monkeypatch.setattr(modules, "module_catalog", lambda: catalog)
    reply, _ = runtime.run(f"AUTORIZAR {task['steps'][0]['approval_code']}", available=available)
    assert "não está mais disponível" in reply
    assert not runtime.effects and len(runtime.seen) == 1


def test_new_access_prefix_cannot_expand_restored_task(settings, runtime):
    task = runtime.pending()
    reply, _ = runtime.run(f"acesse CLIENTES e AUTORIZAR {task['steps'][0]['approval_code']}")
    assert "concluida" in reply
    assert runtime.effects[0][2].modules == {"inventory"}


@pytest.mark.parametrize("changed", ["arguments", "tool", "mode"])
def test_changed_proposal_or_mode_is_not_executed(settings, runtime, changed):
    task = runtime.pending()
    code = task["steps"][0]["approval_code"]
    if changed == "arguments":
        task["steps"][0]["arguments"]["quantidade"] = 999
    elif changed == "tool":
        task["steps"][0]["tool"] = "saida_estoque"
    else:
        task["mode"] = "executor"
    AgentTaskStore(settings.data_dir / "agent_tasks.db").save(task)
    reply, _ = runtime.run(f"AUTORIZAR {code}")
    assert "alterad" in reply
    assert not runtime.effects and len(runtime.seen) == 1


def test_legacy_checkpoint_requires_new_authorization(settings, runtime):
    task = AgentTaskStore(settings.data_dir / "agent_tasks.db").create(
        "owner:conversation",
        {"pergunta": "acesse ESTOQUE e veja dados"},
        mode="estoque",
    )
    reply, _ = runtime.run(f"acesse ESTOQUE e RETOMAR {task['id']}")
    assert "antiga sem autorização" in reply
    assert not runtime.seen


@pytest.mark.parametrize("command", ["CANCELAR", "CANCELAR TAREFA", "stop_stream"])
def test_cancellation_closes_grant_and_releases_execution_lock(settings, runtime, command):
    task = runtime.pending()
    if command == "stop_stream":
        runtime.run(f"RETOMAR {task['id']}", should_cancel=lambda: True)
    else:
        arg = task["id"] if command.endswith("TAREFA") else task["steps"][0]["approval_code"]
        runtime.run(f"{command} {arg}")
    reply, _ = runtime.run(f"RETOMAR {task['id']}")
    assert "acesso foi encerrado" in reply
    assert not runtime.effects
    assert runtime.run("TAREFAS")[0].startswith("Tarefas desta conversa")


def test_external_cancellation_is_not_overwritten_by_runner(settings, runtime):
    task = runtime.pending()
    store = AgentTaskStore(settings.data_dir / "agent_tasks.db")
    stale = store.get(task["id"], task["scope"])
    task.update(status="cancelled", authorization_closed=True)
    store.save(task)
    stale["status"] = "running"
    store.save(stale)
    assert stale["status"] == "cancelled" and stale["authorization_closed"]
    with bind_module_access(decision("acesse ESTOQUE e continue")):
        session = TaskSession(store, stale, settings=settings)
        assert session.cancelled() is True


def test_error_closes_context_and_lock(settings, runtime):
    def fail(*args, **kwargs):
        raise RuntimeError("scripted failure")

    with pytest.raises(RuntimeError, match="scripted failure"):
        runtime.run("acesse ESTOQUE e TAREFA: verifique os dados", selected_loop=fail)
    task = AgentTaskStore(settings.data_dir / "agent_tasks.db").list("owner:conversation")[0]
    assert task["authorization_closed"] and task["status"] == "failed"
    assert runtime.run("TAREFAS")[0].startswith("Tarefas desta conversa")
    assert current_access() is None


def test_file_hash_and_exact_attachment_are_revalidated(settings):
    source = settings.base_dir / "source.txt"
    neighbor = settings.base_dir / "neighbor.txt"
    source.write_text("original", encoding="utf-8")
    neighbor.write_text("unrelated", encoding="utf-8")
    with bind_module_access(decision(paths=[str(source)])):
        record = capture_access(mode="documentos")
    with bind_module_access(decision("RETOMAR abcdef123456")):
        restored = restore_access(record, settings=settings)
        with bind_module_access(restored):
            from core.file_security import validate_agent_path

            assert validate_agent_path(source, settings=settings) == source
            with pytest.raises(PermissionError):
                validate_agent_path(neighbor, settings=settings)
    source.write_text("changed", encoding="utf-8")
    with bind_module_access(decision()), pytest.raises(PermissionError, match="alterado"):
        restore_access(record, settings=settings)


def test_produced_file_is_retained_without_granting_neighbor_files(settings):
    root = settings.data_dir / "agent_workspaces" / "abcdef123456"
    root.mkdir(parents=True)
    output = root / "report.txt"
    output.write_text("verified output", encoding="utf-8")
    with bind_module_access(decision("acesse ESTOQUE e continue")):
        remember_output(output)
        record = capture_access()
    with bind_module_access(decision()):
        restored = restore_access(record, settings=settings)
        assert restored.grant.attached_paths == {str(output)}
    assert current_access() is None


def test_pending_approval_survives_restart_and_is_consumed_once(settings):
    path = settings.data_dir / "approvals.db"
    with bind_module_access(decision("acesse ESTOQUE e ajuste")), bind_agent_mode("estoque"):
        pending = ToolApprovalStore(path=path).request(
            "entrada_estoque",
            {"item_id": "id", "quantidade": 2},
            scope="conversation",
        )
    assert pending.scope == "owner:conversation"
    store = ToolApprovalStore(path=path)
    with bind_module_access(decision(scope="other:conversation")):
        assert store.consume(pending.code, scope="conversation") is None
    with bind_module_access(decision()):
        consumed = store.consume(pending.code, scope="conversation")
        assert consumed.authorization["modules"] == ["inventory"]
        assert restore_access(consumed.authorization, settings=settings).grant.modules == {
            "inventory"
        }
        assert store.consume(pending.code, scope="conversation") is None


def test_pending_argument_mutation_and_expiry_fail_closed(settings):
    store = ToolApprovalStore()
    args = {"nested": {"value": 1}}
    pending = store.request("example", args, scope="conversation")
    args["nested"]["value"] = 2
    assert pending.arguments["nested"]["value"] == 1
    pending.arguments["nested"]["value"] = 9
    assert store.consume(pending.code, scope="conversation") is None
    path = settings.data_dir / "expired.db"
    with bind_module_access(decision()):
        pending = ToolApprovalStore(ttl_seconds=-1, path=path).request("example", {})
        assert ToolApprovalStore(path=path).consume(pending.code) is None


def test_persistent_approval_concurrent_consumers_have_one_winner(settings):
    path = settings.data_dir / "concurrent.db"
    pending = ToolApprovalStore(path=path).request("example", {}, scope="conversation")
    barrier = threading.Barrier(2)

    def consume(_):
        store = ToolApprovalStore(path=path)
        barrier.wait(timeout=5)
        return store.consume(pending.code, scope="conversation")

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(consume, range(2)))
    assert sum(r is not None for r in results) == 1


def test_common_responder_restores_pending_grant_without_model(settings, monkeypatch):
    store = ToolApprovalStore(path=settings.data_dir / "pending.db")
    with bind_module_access(decision("acesse ESTOQUE e ajuste")), bind_agent_mode("estoque"):
        pending = store.request("entrada_estoque", {"item_id": "id", "quantidade": 2})
    monkeypatch.setattr("core.tool_approval.get_tool_approval_store", lambda: store)
    called = []

    def execute(name, args, **kwargs):
        called.append(current_access().grant.modules)
        return ToolResult.success(name, "ok")

    monkeypatch.setattr(tools, "executar_ferramenta", execute)
    monkeypatch.setattr(
        import_module("core.llama_cpp"),
        "get_llama_manager",
        Mock(side_effect=AssertionError("no model")),
    )
    with bind_module_access(decision()):
        result = engine.gerar_resposta(
            {
                "pergunta": f"AUTORIZAR {pending.code}",
                "approval_scope": "conversation",
            }
        )
        assert result == "ok"
        assert approval_outcome(pending.code) is True
    assert called == [frozenset({"inventory"})]


def test_cancelled_restore_does_not_hash_or_read_files(settings):
    with (
        bind_control(lambda: True),
        bind_module_access(decision()),
        pytest.raises(OperationCancelled),
    ):
        restore_access({"version": 1}, settings=settings)


def test_retained_multiple_attachments_survive_upload_cleanup(settings, runtime):
    uploads = []
    for name in ("first.txt", "second.txt"):
        path = settings.base_dir / name
        path.write_text(name, encoding="utf-8")
        uploads.append({"nome": name, "caminho": str(path)})

    def pause(prompt, *, task_session, **kwargs):
        task_session.pause("Pausa solicitada para revisão.")

    reply, _ = runtime.run(
        "TAREFA: analise os anexos",
        paths=[i["caminho"] for i in uploads],
        extra={"agent_mode": "documentos", "documentos_anexados": uploads},
        selected_loop=pause,
    )
    task = AgentTaskStore(settings.data_dir / "agent_tasks.db").list("owner:conversation")[0]
    assert task["status"] == "paused", reply
    for item in uploads:
        Path(item["caminho"]).unlink()
    seen = []

    def finish(prompt, *, task_session, **kwargs):
        from core.file_security import validate_agent_path

        prepare_ingress(prompt, settings)
        for item in prompt["documentos_anexados"]:
            path = validate_agent_path(item["caminho"], settings=settings)
            seen.append(path.read_text(encoding="utf-8"))
        assert current_access().grant.modules == frozenset()
        task_session.finish("Anexos analisados.")
        return "Anexos analisados.", []

    reply, _ = runtime.run(f"RETOMAR {task['id']}", selected_loop=finish)
    assert "concluida" in reply and seen == ["first.txt", "second.txt"]


def test_expired_task_approval_reissues_code_without_effect(settings, runtime):
    store = AgentTaskStore(settings.data_dir / "agent_tasks.db")
    task = runtime.pending()
    old_code = task["steps"][0]["approval_code"]
    task["steps"][0]["expires"] = 0
    store.save(task)
    reply, _ = runtime.run(f"AUTORIZAR {old_code}")
    assert "expirada" in reply and not runtime.effects
    runtime.run(f"RETOMAR {task['id']}")
    renewed = store.get(task["id"], task["scope"])
    code = renewed["steps"][0]["approval_code"]
    assert code != old_code and not runtime.effects
    reply, _ = runtime.run(f"AUTORIZAR {code}")
    assert "concluida" in reply and len(runtime.effects) == 1


def test_completed_result_is_not_replayed_without_private_access(settings, runtime):
    task = runtime.pending()
    runtime.run(f"AUTORIZAR {task['steps'][0]['approval_code']}")
    reply, metadata = runtime.run(f"RETOMAR {task['id']}")
    assert "Quantidade atualizada" not in reply
    assert metadata["access_modules"] == []


@pytest.mark.parametrize("approve", [True, False])
def test_http_confirmation_passes_identity_and_cannot_preauthorize_if_busy(
    settings,
    runtime,
    approve,
):
    from fastapi import HTTPException

    from core.chat_service import ChatBusyError
    from core.web_api.agents import ConfirmRequest, agent_task_confirm
    from core.resource_access import Principal, bind_principal

    task = runtime.pending()
    submit = Mock(return_value={"id": "job"})
    if not approve:
        submit.side_effect = ChatBusyError("busy")
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=settings,
                chat_coordinator=SimpleNamespace(submit=submit, get_conversation=Mock()),
            )
        ),
        state=SimpleNamespace(current_user=SimpleNamespace(id="owner")),
    )
    payload = ConfirmRequest(approval_code=task["steps"][0]["approval_code"])
    if approve:
        with bind_principal(Principal("owner", "user", (("inventory", ("read", "write")),))):
            result = agent_task_confirm(task["id"], payload, request, scope="conversation")
        assert result["resumed"]
    else:
        with (
            bind_principal(Principal("owner", "user", (("inventory", ("read", "write")),))),
            pytest.raises(HTTPException) as exc,
        ):
            agent_task_confirm(task["id"], payload, request, scope="conversation")
        assert exc.value.status_code == 409
    assert submit.call_args.kwargs["access_identity"] == "owner"
    assert submit.call_args.kwargs["message"] == f"AUTORIZAR {payload.approval_code}"
    stored = AgentTaskStore(settings.data_dir / "agent_tasks.db").get(task["id"], task["scope"])
    assert stored["steps"][0]["status"] == "awaiting_approval"


@pytest.mark.parametrize("user", [None, "other", "revoked"])
def test_http_refuses_untrusted_or_revoked_confirmation(settings, runtime, user):
    from fastapi import HTTPException

    from core.web_api.agents import ConfirmRequest, agent_task_confirm
    from core.resource_access import LOCAL, Principal, bind_principal

    task = runtime.pending()
    identity = (
        None
        if user is None
        else SimpleNamespace(
            id="other" if user == "other" else "owner",
            sidebar_preferences={"enabled": ["chat"]},
        )
    )
    if user == "revoked":
        settings.features.inventory = False
    submit = Mock()
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                settings=settings,
                chat_coordinator=SimpleNamespace(submit=submit, get_conversation=Mock()),
            )
        ),
        state=SimpleNamespace(current_user=identity),
    )
    principal = LOCAL if identity is None else Principal(identity.id, "user")
    with bind_principal(principal), pytest.raises(HTTPException) as exc:
        agent_task_confirm(
            task["id"],
            ConfirmRequest(
                approval_code=task["steps"][0]["approval_code"],
            ),
            request,
            scope="conversation",
        )
    assert exc.value.status_code == {None: 401, "other": 404, "revoked": 403}[user]
    submit.assert_not_called()


def test_multi_agent_resumes_exact_run_and_trusts_execution_outcome(settings, monkeypatch):
    from ai.multi_agent import AgentRunStore, run_multi_agent_work
    from core.tool_approval import approval_message

    store = ToolApprovalStore(path=settings.data_dir / "team_approvals.db")
    monkeypatch.setattr("core.tool_approval.get_tool_approval_store", lambda: store)
    effects = []

    def execute(name, args, **kwargs):
        effects.append(current_access().grant)
        return ToolResult.success(name, "Efeito verificado na ferramenta de teste.")

    monkeypatch.setattr(tools, "executar_ferramenta", execute)
    pending = []
    contexts = []

    def responder(prompt, **kwargs):
        contexts.append(current_access().grant)
        if prompt["pergunta"].startswith("AUTORIZAR"):
            return engine.gerar_resposta(prompt)
        if prompt.get("disable_tools"):
            return "Resultado consolidado."
        if prompt["agent_mode"] == "estoque":
            with bind_agent_mode("estoque"):
                approval = store.request("entrada_estoque", {"item_id": "id", "quantidade": 2})
            pending.append(approval)
            return approval_message(approval)
        return "Contribuição restante."

    def run(text, scope="owner:conversation"):
        with bind_module_access(decision(text, scope=scope)):
            return run_multi_agent_work(
                {
                    "pergunta": text,
                    "approval_scope": "conversation",
                    "work_agents": ["estoque", "executor"],
                },
                responder,
                data_dir=settings.data_dir,
            )

    run("acesse ESTOQUE e ajuste a quantidade")
    first = AgentRunStore(settings.data_dir).list("owner:conversation")[0]
    run("acesse ESTOQUE e ajuste outra quantidade")
    second = AgentRunStore(settings.data_dir).list("owner:conversation")[0]
    reply = run(f"AUTORIZAR {pending[0].code}", scope="other:conversation")
    assert "nao existe" in reply and effects == []
    contexts.clear()
    assert run(f"AUTORIZAR {pending[0].code}") == "Resultado consolidado."
    assert all(g.modules == {"inventory"} for g in contexts)
    assert len(effects) == 1
    ledger = AgentRunStore(settings.data_dir)
    assert ledger.get(first["id"], first["scope"])["status"] == "completed"
    assert ledger.get(first["id"], first["scope"])["authorization_closed"]
    assert ledger.get(second["id"], second["scope"])["status"] == "waiting_confirmation"
    assert "nao existe" in run(f"AUTORIZAR {pending[0].code}")
    assert len(effects) == 1


def test_multi_agent_never_completes_from_claimed_approval_without_effect(settings):
    from ai.multi_agent import AgentRunStore, run_multi_agent_work
    from core.tool_approval import APPROVAL_REQUIRED_PREFIX

    def responder(prompt, **kwargs):
        if prompt["pergunta"].startswith("AUTORIZAR"):
            return "Eu executei tudo com sucesso."  # No trusted effect outcome was recorded.
        if prompt.get("disable_tools"):
            pytest.fail("supervisor cannot consolidate an unverified approval")
        return f"{APPROVAL_REQUIRED_PREFIX}\nAUTORIZAR ABCD1234"

    prompt = {"approval_scope": "conversation", "work_agents": ["estoque", "executor"]}
    with bind_module_access(decision("acesse ESTOQUE e execute")):
        run_multi_agent_work(
            {**prompt, "pergunta": "acesse ESTOQUE e execute"},
            responder,
            data_dir=settings.data_dir,
        )
    with bind_module_access(decision()):
        result = run_multi_agent_work(
            {**prompt, "pergunta": "AUTORIZAR ABCD1234"}, responder, data_dir=settings.data_dir
        )
    assert "executei" in result
    task = AgentRunStore(settings.data_dir).list("owner:conversation")[0]
    assert task["status"] == "waiting_confirmation"


def test_chat_history_records_restored_sources_and_filters_next_request(settings, monkeypatch):

    from core.chat_service import ChatCoordinator
    from core.conversations import ConversationManager
    from core.module_access_context import filter_access_history
    from core.web_api.events import EventHub

    with bind_module_access(decision("acesse ESTOQUE e consulte")):
        record = capture_access(mode="estoque")
    settings.memory.auto_extract_facts = False

    def responder(prompt, **kwargs):
        restored = restore_access(record, settings=settings)
        with bind_module_access(restored):
            return "RESULTADO_PRIVADO_TESTE"

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        conversation_manager=ConversationManager(settings.data_dir / "conversations"),
        ensure_model_ready=lambda *args, **kwargs: None,
    )
    try:
        conversation = coordinator.conversations.create()
        record["scope"] = f"owner:{conversation['id']}"
        job = coordinator.submit(
            message="AUTORIZAR ABCD1234",
            conversation_id=conversation["id"],
            access_identity="owner",
        )
        end = time.monotonic() + 5
        while coordinator.get_job(job["id"])["status"] not in {"completed", "failed", "cancelled"}:
            assert time.monotonic() < end
            time.sleep(0.01)
        done = coordinator.get_job(job["id"])
        assert done["status"] == "completed", done
        assert done["access_modules"] == ["inventory"]
        messages = coordinator.get_conversation(conversation["id"])["messages"]
        answer = next(m for m in messages if m.get("content") == "RESULTADO_PRIVADO_TESTE")
        assert answer["metadata"]["access_modules"] == ["inventory"]
        public_grant = decision(scope=record["scope"]).grant
        assert not any(
            m["content"] == "RESULTADO_PRIVADO_TESTE"
            for m in filter_access_history(messages, public_grant)
        )
    finally:
        coordinator.shutdown()


def test_only_produced_unchanged_outputs_count_as_task_artifacts(settings):
    from core.agent_artifacts import verify_task, workspace_for
    from core.module_access_checkpoint import file_record

    workspace = workspace_for(settings.data_dir, "abcdef123456")
    unrelated = workspace / "old.txt"
    unrelated.write_text("unproven", encoding="utf-8")
    produced = workspace / "report.txt"
    produced.write_text("genuine output", encoding="utf-8")
    task = {
        "id": "abcdef123456",
        "steps": [],
        "authorization": {
            "files": [file_record(str(produced))],
            "output_paths": [str(produced)],
        },
    }
    verified = verify_task(task, settings.data_dir)
    assert verified["artifact_count"] == 1
    assert verified["artifacts"][0]["relative_path"] == "report.txt"
    produced.write_text("changed externally", encoding="utf-8")
    assert verify_task(task, settings.data_dir)["artifact_count"] == 0


def test_cancellation_during_effect_does_not_replay_and_unlocks(settings, runtime, monkeypatch):
    task = runtime.pending()
    effects = []

    def interrupted(*args, **kwargs):
        effects.append("started")
        raise OperationCancelled()

    monkeypatch.setattr(tools, "executar_ferramenta", interrupted)
    with pytest.raises(OperationCancelled):
        runtime.run(f"AUTORIZAR {task['steps'][0]['approval_code']}")
    saved = AgentTaskStore(settings.data_dir / "agent_tasks.db").get(task["id"], task["scope"])
    assert saved["authorization_closed"] and saved["status"] == "cancelled"
    assert saved["steps"][0]["status"] == "running"
    reply, _ = runtime.run(f"RETOMAR {task['id']}")
    assert "acesso foi encerrado" in reply
    assert effects == ["started"]
    assert runtime.run("TAREFAS")[0].startswith("Tarefas desta conversa")


def test_tool_success_does_not_confirm_unfinished_task(settings, runtime):
    task = runtime.pending()
    code = task["steps"][0]["approval_code"]

    def unfinished(prompt, *, task_session, **kwargs):
        task_session.pause("Ainda faltam evidências para concluir.")

    with bind_module_access(decision()):
        handle_task_command(
            {"pergunta": f"AUTORIZAR {code}", "approval_scope": "conversation"},
            settings=settings,
            loop=unfinished,
        )
        assert approval_outcome(code) is False
    assert len(runtime.effects) == 1


def test_single_worker_fallback_propagates_cancellation(settings):
    from ai.multi_agent import run_multi_agent_work
    from core.operation_control import check_control

    cancelled = threading.Event()

    def responder(prompt, *, should_cancel, **kwargs):
        cancelled.set()
        check_control(should_cancel)

    with bind_module_access(decision()), pytest.raises(OperationCancelled):
        run_multi_agent_work(
            {"pergunta": "continue", "work_agents": ["executor"]},
            responder,
            data_dir=settings.data_dir,
            should_cancel=cancelled.is_set,
        )
    assert current_access() is None


def test_agenda_task_keeps_references_for_model_but_not_public_result(
    settings, runtime, monkeypatch
):
    from core.decisions import DecisionClient, DecisionProvider
    from core.settings import DecisionLayerSettings

    provider = DecisionProvider()
    provider.decide = Mock(side_effect=AssertionError("unnecessary semantic guard"))
    client = DecisionClient(DecisionLayerSettings(enabled=True), provider=provider)
    monkeypatch.setattr("core.decisions.get_decision_client", lambda: client)
    monkeypatch.setattr(
        tools,
        "executar_ferramenta",
        lambda *args, **kwargs: ToolResult.success(
            "listar_agenda",
            "Compromisso. Referência: PRIVATE_REFERENCE",
            display_text="Compromisso de teste.",
        ),
    )

    def loop(prompt, *, task_session, **kwargs):
        task_session.queue(
            [],
            [
                {
                    "id": "agenda",
                    "function": {
                        "name": "listar_agenda",
                        "arguments": {"todos": True},
                    },
                }
            ],
            {"listar_agenda"},
        )
        task_session.drain()
        assert task_session.task["steps"][0]["result"] == "Compromisso de teste."
        assert "PRIVATE_REFERENCE" in task_session.task["messages"][-1]["content"]
        task_session.finish("Compromisso de teste.")
        return "Compromisso de teste.", []

    reply, _ = runtime.run(
        "acesse AGENDA e TAREFA: consulte a agenda",
        selected_loop=loop,
        extra={"agent_mode": "executor"},
    )
    assert "Compromisso de teste" in reply
    assert "AUTORIZAR" not in reply and "PRIVATE_REFERENCE" not in reply
    provider.decide.assert_not_called()
