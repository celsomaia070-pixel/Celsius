"""Account isolation using real stores, synthetic facts and an offline encoder."""

import json
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

from core.json_persistence import atomic_write_json
from core.memory import MemoryService, ORIGEM_CONVERSA
from core.proactive_notifications import (
    NotificationPriority as Priority,
    NotificationRule,
    NotificationType as Kind,
    ProactiveNotificationService,
)
from core.resource_access import LOCAL, Principal, bind_principal
from core.settings import Settings
from core.sqlite_store import connect

GRANTS = tuple((module, ("read", "write")) for module in ("memory", "notifications", "inventory"))
ALICE = Principal("synthetic-a", "user", GRANTS)
BOB = Principal("synthetic-b", "user", GRANTS)


class Encoder:
    def __init__(self):
        self.calls = []
        self.callback = None

    def encode(self, texts):
        self.calls.extend(texts)
        if self.callback:
            callback, self.callback = self.callback, None
            callback()
        return np.array([[1.0, 0.5] for _ in texts])


@pytest.fixture
def stores(tmp_path, monkeypatch):
    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        memorias_file=tmp_path / "data/memories.json",
    )
    encoder = Encoder()
    monkeypatch.setattr(MemoryService, "_model_instance", property(lambda _: encoder))
    memory = MemoryService(settings)
    notices = ProactiveNotificationService(settings.data_dir)
    return SimpleNamespace(settings=settings, memory=memory, notices=notices, encoder=encoder)


def alert(service, **kwargs):
    return service.notify(
        Kind.INVENTORY,
        Priority.LOW,
        "Synthetic notice",
        "Synthetic data",
        source_module="inventory",
        **kwargs,
    )


def _receipt_process(data_dir, actor, identifier, queue):
    try:
        with bind_principal(actor):
            service = ProactiveNotificationService(data_dir)
            queue.put((service.mark_read(identifier), service.unread_count()))
    except BaseException as error:
        queue.put((False, type(error).__name__))


@pytest.mark.parametrize("reader", [BOB, replace(BOB, role="admin"), LOCAL])
def test_personal_memory_never_crosses_account_even_for_admin(stores, reader):
    with bind_principal(ALICE):
        stores.memory.add("Synthetic private astronomy fact")
        stores.memory.add(
            "Synthetic private conversation fact",
            origem=ORIGEM_CONVERSA,
            conversation_id="shared-external-id",
        )
    with bind_principal(reader):
        assert stores.memory.get_all() == []
        assert stores.memory.get_all_texts() == []
        assert stores.memory.get_user_memories() == []
        assert stores.memory.get_conversation_memories("shared-external-id") == []
        assert stores.memory.search("astronomy") == []
        assert stores.memory.search("lembra da minha preferencia") == []
        assert stores.memory.search_multi(["astronomy", "lembra de mim"]) == []


def test_dedup_and_returned_dictionaries_do_not_reveal_or_modify_other_accounts(stores):
    with bind_principal(ALICE):
        original = stores.memory.add_unique("Synthetic identical preference")
        original["owner_id"] = BOB.id
        copy = stores.memory.get_all()[0]
        copy["texto"] = "tampered"
        assert stores.memory.get_all()[0]["texto"] == "Synthetic identical preference"
    with bind_principal(BOB):
        assert stores.memory.add_unique("Synthetic identical preference") is not None
        assert stores.memory.add_unique("Synthetic identical preference") is None


@pytest.mark.parametrize("operation", ["correct", "delete", "clear", "replace", "conversation"])
def test_foreign_mutations_preserve_owner_memory(stores, operation):
    with bind_principal(ALICE):
        item = stores.memory.add("Synthetic private value")
        stores.memory.add("Synthetic conversation", origem=ORIGEM_CONVERSA, conversation_id="same")
    with bind_principal(BOB):
        if operation in {"correct", "delete"}:
            with pytest.raises(ValueError):
                if operation == "correct":
                    stores.memory.correct_memory(item["id"], item["texto"], "Synthetic replacement")
                else:
                    stores.memory.delete_memory(item["id"], item["texto"])
        elif operation == "clear":
            stores.memory.clear()
        elif operation == "conversation":
            assert stores.memory.delete_for_conversation("same") == 0
        else:
            stores.encoder.calls.clear()
            stores.memory.replace_all(
                [
                    {
                        "texto": "Synthetic import",
                        "owner_id": ALICE.id,
                        "scope_version": 1,
                        "scope": "company",
                    }
                ]
            )
            assert stores.memory.get_all()[0]["owner_id"] == BOB.id
            assert stores.memory.get_all()[0]["scope"] == "personal"
            assert "Synthetic private value" not in stores.encoder.calls
            assert "Synthetic conversation" not in stores.encoder.calls
    with bind_principal(ALICE):
        assert stores.memory.get_all_texts() == [
            "Synthetic private value",
            "Synthetic conversation",
        ]


def test_company_memory_requires_explicit_admin_publication_and_admin_mutation(stores):
    item = stores.memory.add("Synthetic company policy", scope="company")
    with bind_principal(ALICE):
        assert stores.memory.get_all_texts() == [item["texto"]]
        with pytest.raises(PermissionError):
            stores.memory.add("private publication", scope="company")
        with pytest.raises(ValueError):
            stores.memory.delete_memory(item["id"], item["texto"])
        stores.memory.clear()
        assert stores.memory.get_all_texts() == [item["texto"]]
    with pytest.raises(PermissionError):
        stores.memory.add("private conversation", origem=ORIGEM_CONVERSA, scope="company")
    with pytest.raises(PermissionError):
        stores.memory.add("unknown automatic origin", origem="modelo", scope="company")


def test_semantic_encoder_only_receives_visible_facts_and_rechecks_deletion(stores):
    with bind_principal(ALICE):
        stores.memory.add("Synthetic alpha fact")
    with bind_principal(BOB):
        stores.memory.add("Synthetic beta fact")
        stores.encoder.calls.clear()
        stores.encoder.callback = stores.memory.clear
        assert stores.memory.search("lembra da minha preferencia") == []
        assert "Synthetic alpha fact" not in stores.encoder.calls
        assert not stores.memory._cache_path.exists()


@pytest.mark.parametrize("action", ["read", "write"])
def test_revocation_during_encoder_prevents_delivery_or_write(stores, action):
    from core.users import UserRole

    active = SimpleNamespace(
        id=ALICE.id,
        role=UserRole.USER,
        is_active=True,
        module_permissions_version=1,
        module_permissions={"memory": ["read", "write"]},
    )
    with bind_principal(ALICE, resolver=lambda _: active):
        stores.memory.add("Synthetic existing fact")

        def revoke():
            active.module_permissions = {"memory": ["read"] if action == "write" else []}

        stores.encoder.callback = revoke
        with pytest.raises(PermissionError):
            if action == "read":
                stores.memory.search("lembra da minha preferencia")
            else:
                stores.memory.add("Synthetic forbidden write")
    with bind_principal(ALICE):
        assert stores.memory.get_all_texts() == ["Synthetic existing fact"]


def test_legacy_rows_quarantined_and_classification_requires_explicit_review(stores):
    with connect(stores.memory._db_path) as conn:
        manual = conn.execute(
            "INSERT INTO memories(texto) VALUES ('Synthetic legacy manual')"
        ).lastrowid
        auto = conn.execute(
            "INSERT INTO memories(texto, origem, conversation_id) VALUES (?, ?, ?)",
            ("Synthetic legacy conversation", ORIGEM_CONVERSA, "unknown"),
        ).lastrowid
    assert stores.memory.get_all() == []
    assert len(stores.memory.get_legacy_memories()) == 2
    with connect(stores.memory._db_path) as conn:
        unknown = conn.execute(
            "INSERT INTO memories(texto, origem, conversation_id) VALUES (?, ?, ?)",
            ("Synthetic unknown auto", "modelo", "unknown"),
        ).lastrowid
    with pytest.raises(PermissionError):
        stores.memory.classify_legacy_memory(unknown, "Synthetic unknown auto", scope="company")
    with bind_principal(ALICE), pytest.raises(PermissionError):
        stores.memory.get_legacy_memories()
    with pytest.raises(ValueError):
        stores.memory.classify_legacy_memory(manual, "stale text", scope="company")
    with pytest.raises(PermissionError):
        stores.memory.classify_legacy_memory(auto, "Synthetic legacy conversation", scope="company")
    stores.memory.classify_legacy_memory(manual, "Synthetic legacy manual", scope="company")
    with pytest.raises(ValueError):
        stores.memory.classify_legacy_memory(manual, "Synthetic legacy manual", scope="company")
    with bind_principal(ALICE):
        assert stores.memory.get_all_texts() == ["Synthetic legacy manual"]


def test_legacy_json_retains_origin_and_does_not_reappear_after_deletion(tmp_path, monkeypatch):
    settings = Settings(_env_file=None, base_dir=tmp_path, memorias_file=tmp_path / "legacy.json")
    atomic_write_json(
        settings.memorias_file,
        [
            {
                "texto": "Synthetic old fact",
                "origem": "conversa",
                "conversation_id": "old-conversation",
            }
        ],
    )
    monkeypatch.setattr(MemoryService, "_model_instance", property(lambda _: Encoder()))
    service = MemoryService(settings)
    assert service.get_all() == []
    item = service.get_legacy_memories()[0]
    assert item["origem"] == "conversa" and item["conversation_id"] == "old-conversation"
    service.classify_legacy_memory(item["id"], item["texto"], scope="personal", owner_id="local")
    assert service.delete_for_conversation("old-conversation") == 1
    assert MemoryService(settings).get_legacy_memories() == []


def test_personal_notifications_and_rules_are_private(stores):
    with bind_principal(ALICE):
        item = alert(stores.notices)
        rule = stores.notices.add_rule(
            NotificationRule(
                "",
                "Synthetic",
                Kind.INVENTORY,
                Priority.LOW,
                "inventory",
                "count > 0",
                "Synthetic template",
            )
        )
    with bind_principal(BOB):
        assert stores.notices.list_notifications() == []
        assert stores.notices.unread_count() == 0
        assert not stores.notices.mark_read(item.id)
        assert not stores.notices.delete_notification(item.id)
        assert stores.notices.list_rules() == []
        assert stores.notices.update_rule(rule.id, enabled=False) is None
        assert not stores.notices.delete_rule(rule.id)


def test_company_notification_read_and_dismissal_are_per_account_across_instances(stores):
    item = alert(stores.notices, scope="company")
    other = ProactiveNotificationService(stores.settings.data_dir)
    with bind_principal(ALICE):
        assert other.mark_read(item.id)
        assert stores.notices.unread_count() == 0
        assert stores.notices.delete_notification(item.id)
        assert other.list_notifications() == []
    with bind_principal(BOB):
        assert stores.notices.unread_count() == 1
        assert not other.list_notifications()[0].read
        assert other.mark_all_read() == 1
        assert stores.notices.unread_count() == 0
    with bind_principal(LOCAL):
        assert stores.notices.unread_count() == 1


def test_notification_receipts_are_isolated_and_observed_across_windows_processes(stores):
    import multiprocessing

    item = alert(stores.notices, scope="company")
    context = multiprocessing.get_context("spawn")
    queue = context.Queue()
    child = context.Process(
        target=_receipt_process, args=(stores.settings.data_dir, ALICE, item.id, queue)
    )
    child.start()
    child.join(30)
    if child.is_alive():
        child.terminate()
        child.join(5)
        pytest.fail("Receipt child did not finish")
    assert child.exitcode == 0
    assert queue.get(timeout=5) == (True, 0)
    with bind_principal(ALICE):
        assert stores.notices.unread_count() == 0
    with bind_principal(BOB):
        assert stores.notices.unread_count() == 1


def test_notification_metadata_and_rule_fields_cannot_change_ownership(stores):
    with bind_principal(ALICE):
        item = alert(stores.notices, metadata={"synthetic": ["private"]})
        item.metadata["synthetic"].append("mutated")
        assert stores.notices.list_notifications()[0].metadata == {"synthetic": ["private"]}
        rule = stores.notices.add_rule(
            NotificationRule("", "Synthetic", Kind.SYSTEM, Priority.LOW, "", "true", "Synthetic")
        )
        with pytest.raises(ValueError):
            stores.notices.update_rule(rule.id, owner_id=BOB.id)
        with pytest.raises(ValueError):
            stores.notices.update_rule(rule.id, id="../escape")
        with pytest.raises(PermissionError):
            alert(stores.notices, scope="company")


def test_source_revocation_filters_shared_notifications_and_receipts(stores):
    item = alert(stores.notices, scope="company")
    denied = replace(ALICE, permissions=(("notifications", ("read", "write")),))
    with bind_principal(denied):
        assert stores.notices.list_notifications() == []
        assert not stores.notices.mark_read(item.id)
        assert not stores.notices.delete_notification(item.id)
    with bind_principal(ALICE):
        assert stores.notices.unread_count() == 1


def test_write_revocation_while_loading_receipt_blocks_persistence(stores, monkeypatch):
    import core.proactive_notifications as notifications
    from core.users import UserRole

    item = alert(stores.notices, scope="company")
    active = SimpleNamespace(
        id=ALICE.id,
        role=UserRole.USER,
        is_active=True,
        module_permissions_version=1,
        module_permissions={"notifications": ["read", "write"], "inventory": ["read"]},
    )
    original = notifications.read_json

    def revoke(path, default=None):
        result = original(path, default)
        if "notification_receipts" in str(path):
            active.module_permissions["notifications"] = ["read"]
        return result

    monkeypatch.setattr(notifications, "read_json", revoke)
    with bind_principal(ALICE, resolver=lambda _: active), pytest.raises(PermissionError):
        stores.notices.mark_read(item.id)
    assert not list((stores.settings.data_dir / "notification_receipts").rglob("*.json"))


def test_unscoped_notifications_and_rules_are_preserved_but_never_inferred(stores):
    path = stores.settings.data_dir / "notifications/legacy.json"
    atomic_write_json(
        path,
        {
            "id": "legacy",
            "type": "system",
            "priority": "low",
            "title": "old",
            "message": "Synthetic legacy",
            "source_module": "",
        },
    )
    atomic_write_json(
        stores.settings.data_dir / "notification_rules.json",
        [
            {
                "id": "legacy-rule",
                "name": "old",
                "notification_type": "system",
                "priority": "low",
                "source_module": "",
                "condition": "true",
                "message_template": "Synthetic legacy",
            }
        ],
    )
    assert stores.notices.list_notifications() == []
    assert stores.notices.list_rules() == []
    assert path.exists()
    assert stores.notices.mark_all_read() == 0


def test_notification_invalid_ids_do_not_escape_managed_storage(stores):
    assert not stores.notices.mark_read("../escape")
    assert not stores.notices.delete_notification("../escape")
    path = stores.settings.data_dir / "notifications/malformed.json"
    atomic_write_json(
        path,
        {
            "id": "../escape",
            "type": "system",
            "priority": "low",
            "title": "old",
            "message": "Synthetic",
            "source_module": "",
            "scope_version": 1,
            "scope": "company",
            "owner_id": "",
        },
    )
    assert stores.notices.list_notifications() == []


def test_http_two_accounts_have_private_memory_and_independent_company_receipts(stores):
    from core.web_api import create_app

    settings = stores.settings
    settings.features.memory = False
    settings.voice.enabled = False
    app = create_app(settings=settings, memory_service=stores.memory)
    users = app.state.user_service
    admin = users.register("admin@synthetic.test", "synthetic-password")
    member = users.register(
        "member@synthetic.test",
        "synthetic-password",
        module_permissions={
            "memory": ["read", "write"],
            "notifications": ["read", "write"],
            "inventory": ["read"],
        },
    )
    headers = [
        {
            "Authorization": "Bearer "
            + users.authenticate(user.email, "synthetic-password").access_token
        }
        for user in (admin, member)
    ]
    item = alert(app.state.notification_service, scope="company")
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/memories", headers=headers[0], json={"text": "Synthetic admin private"}
        )
        assert response.status_code == 201
        mid = response.json()["memory"]["id"]
        assert client.get("/api/v1/memories", headers=headers[1]).json()["items"] == []
        assert (
            client.request(
                "DELETE",
                f"/api/v1/memories/{mid}",
                headers=headers[1],
                params={},
                json={"expected_text": "Synthetic admin private"},
            ).status_code
            == 409
        )
        assert (
            client.post(
                "/api/v1/memories",
                headers=headers[1],
                json={"text": "Synthetic escalation", "scope": "company"},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/memories/legacy", headers=headers[1]).status_code == 403
        with connect(stores.memory._db_path) as connection:
            old_id = connection.execute(
                "INSERT INTO memories(texto) VALUES ('Synthetic old private')"
            ).lastrowid
        assert client.get("/api/v1/memories/legacy", headers=headers[0]).json()["count"] == 1
        classified = client.post(
            f"/api/v1/memories/{old_id}/classify",
            headers=headers[0],
            json={
                "expected_text": "Synthetic old private",
                "scope": "personal",
                "owner_id": member.id,
            },
        )
        assert classified.status_code == 200
        assert (
            client.get("/api/v1/memories", headers=headers[1]).json()["items"][0]["text"]
            == "Synthetic old private"
        )
        assert client.get("/api/v1/memories", headers=headers[0]).json()["count"] == 1
        assert (
            client.post(f"/api/v1/notifications/{item.id}/read", headers=headers[0]).status_code
            == 200
        )
        assert (
            client.get("/api/v1/notifications/unread-count", headers=headers[1]).json()["count"]
            == 1
        )
        assert (
            client.delete(f"/api/v1/notifications/{item.id}", headers=headers[0]).status_code == 200
        )
        assert len(client.get("/api/v1/notifications/", headers=headers[1]).json()) == 1
