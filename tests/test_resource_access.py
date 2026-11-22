"""E1.3: isolamento entre contas reais em stores, HTTP, workers e eventos."""

import asyncio
import multiprocessing
import threading
import time
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from core.agent_schedule import AgentScheduleStore
from core.agent_tasks import AgentTaskStore
from core.account_permissions import full_local_permissions
from core.business_records import BusinessRecordService
from core.chat_attachments import AttachmentError, AttachmentStore
from core.chat_outputs import OutputAttachmentStore
from core.chat_service import ChatCoordinator, ChatNotFoundError
from core.conversations import ConversationManager
from core.conversation_history import ConversationHistoryService
from core.module_access_context import bind_module_access, preflight_access
from core.resource_access import (
    LOCAL,
    SYSTEM,
    Principal,
    bind_principal,
    current_principal,
    personal_scope,
    principal_for_user,
    require_module,
)
from core.settings import Settings
from core.suppliers import SupplierService
from core.users import UserRole, UserService
from core.web_api import EventHub, create_app

_EXPLICIT_GRANTS = tuple((key, tuple(actions)) for key, actions in full_local_permissions().items())
ALICE = Principal("alice", "admin", _EXPLICIT_GRANTS)
BOB = Principal("bob", "user", _EXPLICIT_GRANTS)


def _register_process(directory, barrier, name):
    service = UserService(directory)
    barrier.wait(timeout=15)
    service.register(f"{name}@synthetic.test", "synthetic-password")


def _probe_foreign_process(directory, conversation, task_id, queue):
    with bind_principal(BOB):
        manager = ConversationManager(directory / "conversations")
        blocked = manager.load(conversation) is None and manager.list() == []
        try:
            manager.save({"id": conversation, "messages": [], "owner_id": "bob"})
        except PermissionError:
            pass
        else:
            blocked = False
        try:
            AgentTaskStore(directory).get(task_id, "alice:scope")
        except PermissionError:
            pass
        else:
            blocked = False
        queue.put(blocked)


@pytest.fixture
def settings(tmp_path):
    result = Settings(base_dir=tmp_path, data_dir=tmp_path / "data")
    result.features.memory = False
    result.mobile.pairing_token = "synthetic-bootstrap"
    return result


def test_owner_is_immutable_and_legacy_stays_local(tmp_path):
    manager = ConversationManager(tmp_path)
    legacy = manager.create(title="Local")
    with bind_principal(ALICE):
        own = manager.create(title="Private Alice")
        own["owner_id"] = "bob"
        assert manager.save(own)["owner_id"] == "alice"
        assert manager.load(legacy["id"]) is None
    with bind_principal(BOB):
        assert manager.list() == []
        assert manager.load(own["id"]) is None
        assert manager.load_version(own["id"], 1) is None
        assert manager.get_version_history(own["id"]) == []
        assert not manager.delete(own["id"])
        with pytest.raises(PermissionError):
            manager.save(own)
    with bind_principal(ALICE):
        assert manager.load(own["id"])["title"] == "Private Alice"


def test_conversation_search_and_dates_never_return_other_account(tmp_path):
    manager = ConversationManager(tmp_path)
    with bind_principal(ALICE):
        a = manager.create()
        manager.add_message(a["id"], "user", "PRIVATE Alice synthetic " + "needle " * 30)
    with bind_principal(BOB):
        b = manager.create()
        manager.add_message(b["id"], "user", "Bob synthetic needle")
        assert {row["conversation_id"] for row in manager.search("needle")} == {b["id"]}
        assert manager.search("needle", limit=1)[0]["conversation_id"] == b["id"]
        assert manager.search_index.search("needle", limit=1)[0]["conversation_id"] == b["id"]
        assert {row["id"] for row in manager.search_by_date()} == {b["id"]}
        assert manager.export_markdown(a["id"]) is None
        manager.rebuild_search_index()
    with bind_principal(ALICE):
        assert manager.search("needle", limit=1)[0]["conversation_id"] == a["id"]


def test_attachment_cannot_be_consumed_or_discarded_by_other_account(tmp_path):
    store = AttachmentStore(tmp_path, allowed_extensions={".txt"}, max_size_mb=1)
    with bind_principal(ALICE):
        attachment = store.save("synthetic.txt", b"PRIVATE synthetic")
    with bind_principal(BOB):
        with pytest.raises(AttachmentError):
            store.resolve([attachment.id])
        with pytest.raises(AttachmentError):
            store.discard([attachment.id])
    with bind_principal(ALICE):
        assert store.resolve([attachment.id])[0].path.read_bytes() == b"PRIVATE synthetic"


def test_download_owner_survives_store_restart(tmp_path):
    source = tmp_path / "source.txt"
    source.write_text("PRIVATE synthetic")
    store = OutputAttachmentStore(tmp_path / "outputs", {".txt"}, 1024)
    with bind_principal(ALICE):
        output = store.register(source)
    reopened = OutputAttachmentStore(store.root, {".txt"}, 1024)
    with bind_principal(BOB), pytest.raises(AttachmentError):
        reopened.get(output.id)
    with bind_principal(ALICE):
        assert reopened.get(output.id).name == "source.txt"


def test_tasks_reject_cross_owner_scope_even_without_rollout_flag(tmp_path):
    store = AgentTaskStore(tmp_path / "tasks.db")
    with bind_principal(ALICE):
        task = store.create(personal_scope("conversation"), {"pergunta": "PRIVATE"})
        store.set_mode(task["scope"], "executor")
    with bind_principal(BOB):
        for operation in (
            lambda: store.get(task["id"], task["scope"]),
            lambda: store.list(task["scope"]),
            lambda: store.save(task),
            lambda: store.set_mode(task["scope"], "documentos"),
        ):
            with pytest.raises(PermissionError):
                operation()
    with bind_principal(ALICE):
        assert store.get(task["id"], task["scope"])["objective"] == "PRIVATE"


def test_schedule_owner_persists_and_system_reserves_without_reassigning(tmp_path, monkeypatch):
    store = AgentScheduleStore(tmp_path)
    monkeypatch.setattr("core.agent_schedule.time.time", lambda: 1000)
    with bind_principal(ALICE):
        schedule = store.create(scope="a", objective="PRIVATE", mode="executor", every_seconds=60)
    with bind_principal(BOB):
        assert AgentScheduleStore(tmp_path).list() == []
        assert store.set_enabled(schedule["id"], "a", False) is None
        assert store.due() == []
    monkeypatch.setattr("core.agent_schedule.time.time", lambda: 1061)
    with bind_principal(SYSTEM):
        due = store.due()
        assert due[0]["owner_id"] == "alice"
        assert store.due() == []


async def test_events_are_filtered_before_enqueue():
    hub = EventHub()
    with bind_principal(ALICE):
        async with hub.subscribe() as alice_queue:
            with bind_principal(BOB):
                async with hub.subscribe() as bob_queue:
                    hub.publish("chat.chunk", {"text": "Bob private"})
                    with bind_principal(ALICE):
                        hub.publish("chat.chunk", {"text": "Alice private"})
                    await asyncio.sleep(0)
                    assert (await alice_queue.get())["payload"]["text"] == "Alice private"
                    assert (await bob_queue.get())["payload"]["text"] == "Bob private"
                    assert alice_queue.empty() and bob_queue.empty()
    assert hub.subscriber_count == 0


def test_module_permissions_are_independent_of_sidebar_and_acesse(settings):
    settings.modules.set_enabled(["chat", "settings"])
    with bind_principal(BOB):
        decision = preflight_access("acesse estoque e liste os itens", settings=settings, scope="b")
        assert not decision.denial and "inventory" in decision.grant.modules
    denied = replace(BOB, permissions=(("inventory", ()),))
    with bind_principal(denied):
        decision = preflight_access(
            "acesse estoque e liste os produtos", settings=settings, scope="b"
        )
        assert decision.denial
        with pytest.raises(PermissionError):
            require_module("inventory")


def test_read_permission_does_not_allow_mutation_or_record_by_id(settings):
    supplier_service = SupplierService(settings=settings)
    records = BusinessRecordService(settings=settings)
    private = records.save_record("customers", "PRIVATE", {})
    restricted = replace(BOB, permissions=(("suppliers", ("read",)), ("customers", ())))
    with bind_principal(restricted):
        assert supplier_service.list_all() == []
        with pytest.raises(PermissionError):
            supplier_service.add("Must not write")
        assert records.get(private.id) is None
    assert supplier_service.list_all() == []


def test_viewer_cannot_gain_write_by_custom_permission():
    viewer = Principal("viewer", "viewer", (("suppliers", ("read", "write")),))
    with bind_principal(viewer):
        require_module("suppliers")
        with pytest.raises(PermissionError):
            require_module("suppliers", "write")


def test_worker_keeps_identity_and_other_user_cannot_poll_or_cancel(settings):
    entered, release = threading.Event(), threading.Event()
    observed = []

    def responder(_prompt, **kwargs):
        observed.append(current_principal().id)
        entered.set()
        release.wait(timeout=4)
        return "Synthetic answer"

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda _: None,
    )
    try:
        with bind_principal(ALICE):
            job = coordinator.submit(message="Explique um conceito de engenharia")
        assert entered.wait(timeout=3)
        with bind_principal(BOB):
            with pytest.raises(ChatNotFoundError):
                coordinator.get_job(job["id"])
            with pytest.raises(ChatNotFoundError):
                coordinator.cancel(job["id"])
            with pytest.raises(ChatNotFoundError):
                coordinator.submit(message="Oi", conversation_id=job["conversation_id"])
        release.set()
        with bind_principal(ALICE):
            deadline = time.monotonic() + 4
            while coordinator.get_job(job["id"])["status"] not in {"completed", "failed"}:
                assert time.monotonic() < deadline
                time.sleep(0.01)
            assert observed == ["alice"]
            assert (
                coordinator.get_conversation(job["conversation_id"])["messages"][-1]["content"]
                == "Synthetic answer"
            )
    finally:
        release.set()
        coordinator.shutdown()


def test_permission_changes_and_logout_are_visible_to_another_service(tmp_path):
    first = UserService(tmp_path)
    account = first.register("alice@synthetic.test", "synthetic-password")
    token = first.authenticate(account.email, "synthetic-password")
    second = UserService(tmp_path)
    first.update_user(account.id, module_permissions={"inventory": []})
    assert second.validate_token(token.access_token).module_permissions == {"inventory": []}
    first.logout(token.access_token)
    assert second.validate_token(token.access_token) is None


def test_old_profile_cannot_restore_revoked_permissions(tmp_path):
    first = UserService(tmp_path)
    account = first.register("alice@synthetic.test", "synthetic-password")
    second = UserService(tmp_path)
    first.update_user(account.id, role=UserRole.VIEWER, module_permissions={"inventory": []})
    second.update_sidebar_preferences(account.id, {"hidden": ["inventory"]})
    updated = first.get_user(account.id)
    assert updated.role == UserRole.VIEWER and updated.module_permissions == {"inventory": []}


def test_permission_save_failure_does_not_change_effective_rights(tmp_path, monkeypatch):
    service = UserService(tmp_path)
    account = service.register("alice@synthetic.test", "synthetic-password")

    def fail(*_args, **_kwargs):
        raise OSError("synthetic failure")

    monkeypatch.setattr(service, "_save_user", fail)
    with pytest.raises(OSError):
        service.update_user(account.id, role=UserRole.VIEWER)
    assert service.get_user(account.id).role == UserRole.ADMIN


def test_two_registration_processes_create_only_one_initial_admin(tmp_path):
    context = multiprocessing.get_context("spawn")
    barrier = context.Barrier(2)
    processes = [
        context.Process(target=_register_process, args=(tmp_path, barrier, str(i)))
        for i in range(2)
    ]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=20)
        assert [process.exitcode for process in processes] == [0, 0]
        roles = [user.role for user in UserService(tmp_path).list_users()]
        assert roles.count(UserRole.ADMIN) == 1 and len(roles) == 2
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)


def test_http_accounts_cannot_access_conversations_jobs_downloads_or_schedules(settings, tmp_path):
    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=lambda *_args, **_kwargs: "Synthetic answer",
        ensure_model_ready=lambda _: None,
    )
    app = create_app(settings=settings, chat_coordinator=coordinator)
    users = app.state.user_service
    a = users.register("alice@synthetic.test", "synthetic-password")
    b = users.register("bob@synthetic.test", "synthetic-password")
    a_token = users.authenticate(a.email, "synthetic-password").access_token
    b_token = users.authenticate(b.email, "synthetic-password").access_token
    a_headers, b_headers = (
        {"Authorization": f"Bearer {a_token}"},
        {"Authorization": f"Bearer {b_token}"},
    )
    source = tmp_path / "synthetic.txt"
    source.write_text("Private Alice output")
    with bind_principal(principal_for_user(a)):
        output = coordinator.outputs.register(source)
    with TestClient(app) as client:
        submitted = client.post(
            "/api/v1/chat/messages", headers=a_headers, json={"message": "quem é você?"}
        )
        assert submitted.status_code == 202
        job = submitted.json()["job"]
        conversation = job["conversation_id"]
        with bind_principal(principal_for_user(a)):
            task = AgentTaskStore(settings.data_dir).create(
                f"{a.id}:{conversation}", {"pergunta": "Synthetic task"}, mode="executor"
            )
        assert client.get("/api/v1/chat/conversations", headers=b_headers).json()["items"] == []
        for method, url, body in (
            ("GET", f"/api/v1/chat/conversations/{conversation}", None),
            ("DELETE", f"/api/v1/chat/conversations/{conversation}", None),
            ("GET", f"/api/v1/chat/jobs/{job['id']}", None),
            ("POST", f"/api/v1/chat/jobs/{job['id']}/cancel", None),
            ("GET", f"/api/v1/chat/attachments/{output.id}", None),
            ("GET", f"/api/v1/agents/tasks?scope={conversation}", None),
            ("POST", f"/api/v1/agents/mode?scope={conversation}", {"mode": "executor"}),
            ("GET", f"/api/v1/agents/tasks/{task['id']}?scope={conversation}", None),
            ("POST", f"/api/v1/agents/tasks/{task['id']}/cancel?scope={conversation}", None),
            (
                "POST",
                f"/api/v1/agents/tasks/{task['id']}/confirm?scope={conversation}",
                {"approval_code": "SYNTHETIC"},
            ),
        ):
            response = client.request(method, url, headers=b_headers, json=body)
            assert response.status_code == 404, (url, response.text)
        assert (
            client.get(f"/api/v1/chat/attachments/{output.id}", headers=a_headers).status_code
            == 200
        )
        schedule = client.post(
            f"/api/v1/agents/schedules?scope={conversation}",
            headers=a_headers,
            json={"objective": "Synthetic objective"},
        ).json()["schedule"]
        assert (
            client.get(f"/api/v1/agents/schedules?scope={conversation}", headers=b_headers).json()[
                "items"
            ]
            == []
        )
        assert (
            client.post(
                f"/api/v1/agents/schedules/{schedule['id']}/enabled?scope={conversation}",
                headers=b_headers,
            ).status_code
            == 404
        )


def test_http_restricted_account_cannot_change_permissions_or_access_module(settings):
    app = create_app(settings=settings)
    users = app.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    user = users.register("bob@synthetic.test", "synthetic-password")
    users.update_user(user.id, module_permissions={"inventory": []})
    token = users.authenticate(user.email, "synthetic-password").access_token
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(app) as client:
        assert client.get("/api/v1/inventory", headers=headers).status_code == 403
        assert (
            client.put(
                f"/api/v1/auth/users/{user.id}", headers=headers, json={"module_permissions": {}}
            ).status_code
            == 403
        )
        assert (
            client.patch(
                "/api/v1/settings/sidebar",
                headers=headers,
                json={"sidebar_visible": {"inventory": False}},
            ).status_code
            == 200
        )


def test_history_service_cannot_spoof_owner_or_revoke_other_share(tmp_path):
    history = ConversationHistoryService(tmp_path)
    with bind_principal(ALICE):
        conversation = history.create_conversation("alice")
        history.add_message(conversation["id"], "alice", "user", "PRIVATE")
        share = history.share_conversation(conversation["id"], "alice")
    with bind_principal(BOB):
        assert history.get_conversation(conversation["id"]) is None
        assert history.get_conversation(conversation["id"], "alice") is None
        assert history.delete_conversation(conversation["id"], "alice") is False
        for action in (
            lambda: history.create_conversation("alice"),
            lambda: history.list_user_conversations("alice"),
            lambda: history.search_conversations("alice", "PRIVATE"),
            lambda: history.get_statistics("alice"),
            lambda: history.revoke_share(share["share_id"]),
        ):
            with pytest.raises(PermissionError):
                action()
        # Link publicado voluntariamente continua com expiração e limite de visualizações.
        assert history.get_shared_conversation(share["share_id"])["messages"]
    with bind_principal(ALICE):
        assert history.revoke_share(share["share_id"])
    assert history.get_shared_conversation(share["share_id"]) is None


async def test_company_reminders_respect_read_permissions_and_revocation(tmp_path):
    service = UserService(tmp_path)
    alice = service.register("alice@synthetic.test", "synthetic-password")
    bob = service.register("bob@synthetic.test", "synthetic-password")
    service.update_user(bob.id, module_permissions={"agenda": []})
    hub = EventHub()
    with bind_principal(principal_for_user(alice), service.get_user):
        async with hub.subscribe() as alice_queue:
            with bind_principal(principal_for_user(service.get_user(bob.id)), service.get_user):
                async with hub.subscribe() as bob_queue:
                    with bind_principal(LOCAL):
                        hub.publish("agenda.reminder", {"title": "Synthetic"}, module="agenda")
                    await asyncio.sleep(0)
                    assert alice_queue.qsize() == 1 and bob_queue.empty()
                    await alice_queue.get()
                    service.update_user(alice.id, module_permissions={"agenda": []})
                    with bind_principal(LOCAL):
                        hub.publish("agenda.reminder", {"title": "Synthetic"}, module="agenda")
                    await asyncio.sleep(0)
                    assert alice_queue.empty() and bob_queue.empty()


@pytest.mark.parametrize("revocation", ["account", "module"])
def test_revoked_account_cannot_finish_an_inflight_answer(settings, revocation):
    users = UserService(settings.data_dir)
    account = users.register("alice@synthetic.test", "synthetic-password")
    other_process = UserService(settings.data_dir)
    entered, release = threading.Event(), threading.Event()

    def responder(*_args, **_kwargs):
        entered.set()
        release.wait(timeout=4)
        return "Must not publish as completed"

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=responder,
        ensure_model_ready=lambda _: None,
    )
    try:
        with bind_principal(principal_for_user(account), users.get_user):
            job = coordinator.submit(
                message=(
                    "Explique um conceito de engenharia"
                    if revocation == "account"
                    else "Acesse estoque e compare meu estoque com a demanda"
                )
            )
        assert entered.wait(timeout=3)
        if revocation == "account":
            other_process.update_user(account.id, is_active=False)
        else:
            other_process.update_user(account.id, module_permissions={"inventory": []})
        release.set()
        # Inspeção interna do teste; o token público já não permite consultar este job.
        deadline = time.monotonic() + 4
        while coordinator._jobs[job["id"]].status not in {"completed", "failed"}:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert coordinator._jobs[job["id"]].status == "failed"
        with bind_principal(principal_for_user(account)):
            assert "Must not publish" not in str(
                coordinator.get_conversation(job["conversation_id"])
            )
    finally:
        release.set()
        coordinator.shutdown()


def test_two_processes_cannot_read_or_overwrite_foreign_resources(tmp_path):
    with bind_principal(ALICE):
        manager = ConversationManager(tmp_path / "conversations")
        conversation = manager.create(title="PRIVATE")
        task = AgentTaskStore(tmp_path).create(
            "alice:scope", {"pergunta": "PRIVATE"}, mode="executor"
        )
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    process = context.Process(
        target=_probe_foreign_process, args=(tmp_path, conversation["id"], task["id"], queue)
    )
    try:
        process.start()
        process.join(timeout=20)
        assert process.exitcode == 0 and queue.get(timeout=2) is True
        with bind_principal(ALICE):
            assert manager.load(conversation["id"])["title"] == "PRIVATE"
    finally:
        if process.is_alive():
            process.terminate()
            process.join(timeout=5)
        queue.close()


def test_profile_updates_cannot_restore_old_password_or_role(tmp_path):
    first = UserService(tmp_path)
    account = first.register("alice@synthetic.test", "synthetic-password")
    stale = UserService(tmp_path)
    first.change_password(account.id, "synthetic-password", "changed-synthetic-password")
    first.update_user(account.id, role=UserRole.VIEWER)
    stale.update_user(account.id, display_name="Synthetic new name")
    assert first.get_user(account.id).role == UserRole.VIEWER
    stale.update_sidebar_preferences(account.id, {"sidebar_visible": {"inventory": False}})
    with pytest.raises(ValueError):
        first.authenticate(account.email, "synthetic-password")
    assert first.authenticate(account.email, "changed-synthetic-password").access_token


def test_websocket_filters_private_events_and_rechecks_module_grants(settings):
    hub = EventHub()
    app = create_app(settings=settings, event_hub=hub)
    users = app.state.user_service
    alice = users.register("alice@synthetic.test", "synthetic-password")
    bob = users.register("bob@synthetic.test", "synthetic-password")
    alice_token = users.authenticate(alice.email, "synthetic-password").access_token
    bob_token = users.authenticate(bob.email, "synthetic-password").access_token
    with (
        TestClient(app) as client,
        client.websocket_connect(
            "/api/v1/events", headers={"Authorization": f"Bearer {alice_token}"}
        ) as alice_ws,
        client.websocket_connect(
            "/api/v1/events", headers={"Authorization": f"Bearer {bob_token}"}
        ) as bob_ws,
    ):
        assert alice_ws.receive_json()["type"] == "system.connected"
        assert bob_ws.receive_json()["type"] == "system.connected"
        with bind_principal(principal_for_user(alice)):
            hub.publish("chat.chunk", {"text": "PRIVATE Alice"})
        with bind_principal(principal_for_user(bob)):
            hub.publish("chat.chunk", {"text": "PRIVATE Bob"})
        assert alice_ws.receive_json()["payload"]["text"] == "PRIVATE Alice"
        assert bob_ws.receive_json()["payload"]["text"] == "PRIVATE Bob"
        users.update_user(bob.id, module_permissions={"agenda": []})
        with bind_principal(LOCAL):
            hub.publish("agenda.reminder", {"title": "Synthetic"}, module="agenda")
        with bind_principal(principal_for_user(users.get_user(bob.id))):
            hub.publish("test.marker")
        assert alice_ws.receive_json()["type"] == "agenda.reminder"
        assert bob_ws.receive_json()["type"] == "test.marker"


def test_document_job_does_not_reveal_other_account_processing(settings):
    from core.documents import DocumentJob, DocumentLibraryError, DocumentLibraryService

    service = DocumentLibraryService(settings=settings, rag_service=object())
    service._jobs["synthetic-job"] = DocumentJob(
        "synthetic-job", "private-document", owner_id="alice"
    )
    try:
        with bind_principal(BOB), pytest.raises(DocumentLibraryError):
            service.get_job("synthetic-job")
        with bind_principal(ALICE):
            assert service.get_job("synthetic-job")["document_id"] == "private-document"
    finally:
        service.shutdown()


def test_denied_account_does_not_load_model_or_private_module(settings):
    def forbidden(*_args, **_kwargs):
        raise AssertionError("Modelo ou fonte desnecessária foi acionado")

    coordinator = ChatCoordinator(
        settings=settings,
        event_hub=EventHub(),
        responder=forbidden,
        ensure_model_ready=forbidden,
    )
    try:
        denied = replace(BOB, permissions=(("inventory", ()),))
        with bind_principal(denied):
            job = coordinator.submit(message="Acesse estoque e liste os itens")
            assert job["status"] == "completed"
            assert job["access_modules"] == []
            assert "permiss" in job["response"].casefold()
    finally:
        coordinator.shutdown()


def test_company_notification_source_cannot_bypass_module_permissions(settings):
    from core.proactive_notifications import NotificationPriority, NotificationType

    app = create_app(settings=settings)
    users = app.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    bob = users.register("bob@synthetic.test", "synthetic-password")
    users.update_user(
        bob.id, module_permissions={"inventory": [], "notifications": ["read", "write"]}
    )
    token = users.authenticate(bob.email, "synthetic-password").access_token
    headers = {"Authorization": f"Bearer {token}"}
    notification = app.state.notification_service.notify(
        NotificationType.INVENTORY,
        NotificationPriority.HIGH,
        "PRIVATE stock",
        "Synthetic",
        source_module="inventory",
        scope="company",
    )
    with TestClient(app) as client:
        assert client.get("/api/v1/notifications/", headers=headers).json() == []
        assert (
            client.get("/api/v1/notifications/unread-count", headers=headers).json()["count"] == 0
        )
        assert (
            client.post(
                f"/api/v1/notifications/{notification.id}/read", headers=headers
            ).status_code
            == 404
        )
        assert (
            client.delete(f"/api/v1/notifications/{notification.id}", headers=headers).status_code
            == 404
        )
        assert client.post("/api/v1/notifications/read-all", headers=headers).json()["marked"] == 0
    assert app.state.notification_service.unread_count() == 1


def test_supervisor_store_cannot_move_or_replace_foreign_run(tmp_path):
    from ai.multi_agent import AgentRunStore

    store = AgentRunStore(tmp_path)
    checkpoint = {"id": "synthetic", "scope": "alice:scope", "objective": "PRIVATE"}
    with bind_principal(ALICE):
        store.save(checkpoint)
    with bind_principal(BOB):
        with pytest.raises(PermissionError):
            store.get("synthetic", "alice:scope")
        with pytest.raises(PermissionError):
            store.list("alice:scope")
        store.save({"id": "synthetic", "scope": "bob:scope", "objective": "Forged"})
        assert store.get("synthetic", "bob:scope") is None
    with bind_principal(ALICE):
        assert store.get("synthetic", "alice:scope")["objective"] == "PRIVATE"


async def test_only_internal_forwarder_can_subscribe_to_all_owners():
    hub = EventHub()
    with bind_principal(ALICE), pytest.raises(PermissionError):
        async with hub.subscribe(all_owners=True):
            pytest.fail("Conta comum ganhou acesso global")
    with bind_principal(SYSTEM):
        async with hub.subscribe(all_owners=True) as queue:
            with bind_principal(BOB):
                hub.publish("chat.chunk", {"text": "Synthetic"})
            await asyncio.sleep(0)
            assert (await queue.get())["owner_id"] == "bob"


def test_mobile_pairing_keeps_account_owner_and_cannot_be_reused_by_other_account(
    settings, monkeypatch
):
    import core.web_api.app as web_app

    servers = []

    def fake_server(**kwargs):
        server = SimpleNamespace(
            is_running=True,
            use_https=True,
            url="https://synthetic.local/phone",
            pairing_code="synthetic-only",
            stop=lambda: None,
            publish_response=lambda *_args, **_kwargs: None,
            publish_partial=lambda *_args, **_kwargs: None,
        )
        server.command = kwargs["command_callback"]
        server.start = lambda: server
        servers.append(server)
        return server

    monkeypatch.setattr(web_app, "MobileAccessServer", fake_server)
    monkeypatch.setattr(
        web_app, "ensure_mobile_certificate", lambda path: (path / "cert", path / "key")
    )
    monkeypatch.setattr("core.web_api.mobile._qr_data_url", lambda _url: "")
    app = create_app(settings=settings)
    users = app.state.user_service
    alice = users.register("alice@synthetic.test", "synthetic-password")
    bob = users.register("bob@synthetic.test", "synthetic-password")
    a_headers = {
        "Authorization": "Bearer "
        + users.authenticate(alice.email, "synthetic-password").access_token
    }
    b_headers = {
        "Authorization": "Bearer "
        + users.authenticate(bob.email, "synthetic-password").access_token
    }
    with TestClient(app) as client:
        assert client.get("/api/v1/mobile/pairing").status_code == 401
        assert client.get("/api/v1/mobile/pairing", headers=a_headers).status_code == 200
        assert client.get("/api/v1/mobile/pairing", headers=b_headers).status_code == 403
        mobile_job = servers[0].command("quem é você?")
        assert mobile_job["ok"]
        assert (
            client.get(f"/api/v1/chat/jobs/{mobile_job['job_id']}", headers=b_headers).status_code
            == 404
        )
        assert (
            client.get(f"/api/v1/chat/jobs/{mobile_job['job_id']}", headers=a_headers).status_code
            == 200
        )
        users.update_user(alice.id, is_active=False)
        assert servers[0].command("quem é você?")["ok"] is False


def test_unbound_mobile_session_cannot_remain_privileged_after_accounts_are_created(settings):
    from core.web_api.mobile_bridge import MobileChatBridge

    users = UserService(settings.data_dir)
    bridge = MobileChatBridge(
        chat_coordinator=object(),
        whisper_model="unused",
        local_access_allowed=lambda: not users.has_registered_users(),
    )
    users.register("alice@synthetic.test", "synthetic-password")
    assert bridge.handle_command("quem é você?")["ok"] is False
