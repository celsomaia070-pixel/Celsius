"""E1.4: SQLite/arquivos reais, recuperação, interrupção e proteção do legado."""

import json
import multiprocessing
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

from core.agent_tasks import AgentTaskStore
from core.audit_log import AuditLogger
from core.business_records import BusinessRecordService
from core.conversations import ConversationManager
from core.enterprise_migration import (
    plan_migration,
    prepare_migration,
    restore_backup,
    verify_bundle,
)
from core.json_persistence import atomic_write_json, read_json as read_persisted_json
from core.resource_access import Principal, bind_principal
from core.sqlite_store import connect, copy_database


def read_json(path):
    return read_persisted_json(path, None)


@pytest.fixture
def sources(tmp_path):
    data = tmp_path / "live/data"
    data.mkdir(parents=True)
    atomic_write_json(
        data / "conversations/c1.json",
        {"id": "c1", "messages": [{"role": "user", "content": "secret fixture"}], "version": 1},
    )
    atomic_write_json(
        data / "conversations/c1/versions/v1.json", {"id": "c1", "messages": [], "version": 1}
    )
    atomic_write_json(
        data / "conversations/c2.json",
        {"id": "c2", "owner_id": "alice", "messages": [], "version": 1},
    )
    atomic_write_json(data / "suppliers.json", {"suppliers": [{"id": "s1", "nome": "Sintético"}]})
    atomic_write_json(
        data / "business_records.json",
        {"records": [{"id": "a1", "module_id": "agenda", "title": "Reunião", "fields": {}}]},
    )
    atomic_write_json(
        data / "agent_schedules.json", [{"id": "schedule1", "scope": "c1", "enabled": True}]
    )
    atomic_write_json(
        data / "whatsapp/connection.json",
        {"enabled": True, "owner_id": "alice", "conversation_id": "c1"},
    )
    atomic_write_json(data / "whatsapp/session/creds.json", {"fixture": "preserve-pairing"})
    atomic_write_json(data / "auth_tokens.json", {"secret-token": "alice"})
    binary = data / ("chat_outputs/" + "a" * 32 + ".pdf")
    binary.parent.mkdir()
    binary.write_bytes(b"synthetic binary to preserve")
    workspace = data / "agent_workspaces/old/report.docx"
    workspace.parent.mkdir(parents=True)
    workspace.write_bytes(b"synthetic docx content")
    inventory = tmp_path / "live/inventory.json"
    atomic_write_json(
        inventory, {"items": [{"id": "p1", "nome": "Papel", "quantidade": 7}], "movimentacoes": []}
    )
    memory = tmp_path / "live/memorias.json"
    atomic_write_json(
        memory,
        [
            {
                "texto": "Fato sintético",
                "data": "07/10/2026",
                "origem": "modelo",
                "conversation_id": "c1",
            }
        ],
    )
    store = AgentTaskStore(data / "agent_tasks.db")
    task = store.create("c1", {"pergunta": "secret fixture task"})
    task.update(
        status="waiting_confirmation",
        steps=[{"approval_code": "OLD", "expires": 9999999999}],
    )
    store.save(task)
    with connect(data / "tool_approvals.db") as db:
        db.execute("CREATE TABLE tool_approvals(code TEXT,scope TEXT,expires REAL,checkpoint TEXT)")
        db.execute("INSERT INTO tool_approvals VALUES ('OLD','c1',9999999999,'{}')")
    with connect(data / "whatsapp/inbox.sqlite3", exact_path=True) as db:
        db.execute("CREATE TABLE inbox(id TEXT,state TEXT)")
        db.execute("INSERT INTO inbox VALUES ('message1','queued')")
        db.execute("CREATE TABLE confirmations(code TEXT,state TEXT,expires REAL)")
        db.execute("INSERT INTO confirmations VALUES ('send1','pending',9999999999)")
    with connect(data / "whatsapp/outbox.db") as db:
        db.execute("CREATE TABLE deliveries(id TEXT,state TEXT)")
        db.executemany(
            "INSERT INTO deliveries VALUES (?,?)",
            [("queued", "queued"), ("sent", "sent"), ("uncertain", "uncertain")],
        )
    return {"data": data, "inventory": inventory, "memory": memory}


def _snapshot(sources):
    return {
        str(path): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in sources["data"].parent.rglob("*")
        if path.is_file() and not path.name.endswith((".lock", "-shm"))
    }


def test_candidate_does_not_reactivate_source_device_credentials(sources, tmp_path):
    from core.users import UserService

    users = UserService(sources["data"])
    owner = users.register("owner@synthetic.test", "synthetic-password")
    code = users.device_store.issue_pairing(owner.id, owner.auth_version, purpose="browser")
    token = users.device_store.exchange_pairing(code, purpose="browser")
    before = _snapshot(sources)
    bundle = tmp_path / "bundle-device"
    prepare_migration(sources, bundle, writers_stopped=True)
    assert _snapshot(sources) == before
    candidate = UserService(bundle / "candidate/data")
    assert candidate.device_store.validate_credential(token, purpose="browser") is None
    assert users.device_store.validate_credential(token, purpose="browser") is not None


def test_plan_and_prepare_do_not_load_models_or_change_originals(sources, tmp_path, monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "core.llama_cpp", None)
    monkeypatch.setitem(sys.modules, "core.embeddings", None)
    before = _snapshot(sources)
    report = plan_migration(sources)
    assert report["policy"] == "legacy_stays_local"
    assert "secret" not in json.dumps(report)
    bundle = tmp_path / "bundle"
    assert prepare_migration(sources, bundle, writers_stopped=True)["state"] == "prepared"
    assert _snapshot(sources) == before
    assert verify_bundle(bundle)["state"] == "verified"
    assert verify_bundle(bundle)["state"] == "verified"
    assert read_json(bundle / "manifest.json")["sources"]["inventory"] == str(sources["inventory"])


def test_legacy_local_owner_preserves_existing_accounts_and_versions(sources, tmp_path):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    data = bundle / "candidate/data"
    assert read_json(data / "conversations/c1.json")["owner_id"] == "local"
    assert read_json(data / "conversations/c1/versions/v1.json")["owner_id"] == "local"
    assert read_json(data / "conversations/c2.json")["owner_id"] == "alice"
    assert read_json(data / ("chat_outputs/" + "a" * 32 + ".json"))["owner_id"] == "local"
    with bind_principal(Principal("bob", "user")):
        manager = ConversationManager(data / "conversations")
        assert manager.list() == []
        assert manager.load("c1") is None
    with bind_principal(Principal("alice", "user")):
        assert ConversationManager(data / "conversations").load("c2") is not None


def test_pending_effects_are_suspended_pairing_and_completed_deliveries_preserved(
    sources, tmp_path
):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    data = bundle / "candidate/data"
    task = AgentTaskStore(data / "agent_tasks.db").list("c1")[0]
    assert task["status"] == "cancelled"
    assert task["authorization_closed"]
    assert task["steps"][0]["approval_expires"] == 0
    task["status"] = "running"
    AgentTaskStore(data / "agent_tasks.db").save(task)
    assert AgentTaskStore(data / "agent_tasks.db").list("c1")[0]["status"] == "cancelled"
    assert read_json(data / "auth_tokens.json") == {}
    assert not read_json(data / "agent_schedules.json")[0]["enabled"]
    assert not read_json(data / "whatsapp/connection.json")["enabled"]
    assert read_json(data / "whatsapp/connection.json")["conversation_id"] == ""
    assert read_json(data / "whatsapp/connection.json")["owner_id"] == "alice"
    assert read_json(data / "whatsapp/session/creds.json")["fixture"] == "preserve-pairing"
    with connect(data / "tool_approvals.db") as db:
        assert db.execute("SELECT expires FROM tool_approvals").fetchone()[0] == 0
    with connect(data / "whatsapp/inbox.sqlite3", exact_path=True) as db:
        assert db.execute("SELECT state FROM inbox").fetchone()[0] == "interrupted"
        assert tuple(db.execute("SELECT state,expires FROM confirmations").fetchone()) == (
            "cancelled",
            0,
        )
    with connect(data / "whatsapp/outbox.db") as db:
        assert dict(db.execute("SELECT id,state FROM deliveries")) == {
            "queued": "cancelled",
            "sent": "sent",
            "uncertain": "cancelled",
        }


def test_business_sources_migrated_without_rag_preserve_legacy_files(sources, tmp_path):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    assert (bundle / "candidate/inventory/inventory.json").read_bytes() == sources[
        "inventory"
    ].read_bytes()
    with connect(bundle / "candidate/inventory/inventory.db") as db:
        assert db.execute("SELECT quantidade FROM inventory_items WHERE id='p1'").fetchone()[0] == 7
    with connect(bundle / "candidate/memory/memorias.db") as db:
        assert db.execute("SELECT COUNT(*) FROM memories").fetchone()[0] == 1
        assert tuple(db.execute("SELECT origem,conversation_id FROM memories").fetchone()) == (
            "modelo",
            "c1",
        )
    with connect(bundle / "candidate/data/suppliers.db") as db:
        assert db.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0] == 1
    assert (
        BusinessRecordService(settings=SimpleNamespace(data_dir=bundle / "candidate/data"))
        .get("a1")
        .title
        == "Reunião"
    )


def test_restore_full_set_to_new_directory_preserves_business_values_and_binary(sources, tmp_path):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    destination = tmp_path / "recovered"
    assert restore_backup(bundle, destination)["state"] == "recovered"
    assert (
        destination / "data/agent_workspaces/old/report.docx"
    ).read_bytes() == b"synthetic docx content"
    assert read_json(destination / "data/conversations/c1.json").get("owner_id") is None
    assert read_json(destination / "data/agent_schedules.json")[0]["enabled"]
    assert read_json(destination / "recovery.json")["activation"] == "forbidden"
    assert (
        AgentTaskStore(destination / "data/agent_tasks.db").list("c1")[0]["status"]
        == "waiting_confirmation"
    )
    with pytest.raises(FileExistsError):
        restore_backup(bundle, destination)


def test_requires_stop_and_never_overwrites_source_or_existing_bundle(sources, tmp_path):
    with pytest.raises(ValueError, match="escritores"):
        prepare_migration(sources, tmp_path / "bundle")
    with pytest.raises(ValueError, match="separado"):
        prepare_migration(sources, sources["data"] / "bundle", writers_stopped=True)
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    with pytest.raises(FileExistsError):
        prepare_migration(sources, bundle, writers_stopped=True)


@pytest.mark.parametrize("part", ["backup", "candidate"])
def test_corrupt_or_extra_file_prevents_verify_and_restore(sources, tmp_path, part):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    (bundle / part / "unexpected.txt").write_text("unexpected")
    with pytest.raises(ValueError, match="divergem"):
        verify_bundle(bundle)
    with pytest.raises(ValueError):
        restore_backup(bundle, tmp_path / "recovered")
    assert not (tmp_path / "recovered").exists()


@pytest.mark.parametrize("damage", ["content", "extra", "missing"])
def test_explicit_original_recovery_does_not_depend_on_candidate(sources, tmp_path, damage):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    before = _snapshot(sources)
    candidate = bundle / "candidate/data/conversations/c1.json"
    if damage == "content":
        candidate.write_bytes(b"damaged candidate")
    elif damage == "extra":
        (bundle / "candidate/unexpected.txt").write_text("unexpected")
    else:
        candidate.unlink()
    destination = tmp_path / "recovered"
    with pytest.raises((ValueError, OSError)):
        restore_backup(bundle, destination)
    assert not destination.exists()
    result = restore_backup(bundle, destination, backup_only=True)
    assert result["verification_scope"] == "backup_only"
    assert result["activation"] == "forbidden"
    assert read_json(destination / "recovery.json")["verification_scope"] == "backup_only"
    assert (destination / "inventory/inventory.json").read_bytes() == sources[
        "inventory"
    ].read_bytes()
    assert read_json(destination / "data/conversations/c1.json").get("owner_id") is None
    with connect(destination / "data/agent_tasks.db") as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert _snapshot(sources) == before
    with pytest.raises(FileExistsError):
        restore_backup(bundle, destination, backup_only=True)


@pytest.mark.parametrize("damage", ["content", "extra", "traversal"])
def test_original_only_recovery_still_refuses_untrusted_backup(sources, tmp_path, damage):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    if damage == "content":
        (bundle / "backup/data/conversations/c1.json").write_bytes(b"damaged backup")
    elif damage == "extra":
        (bundle / "backup/unexpected.txt").write_text("unexpected")
    else:
        manifest = read_json(bundle / "manifest.json")
        manifest["backup"]["../outside"] = {}
        atomic_write_json(bundle / "manifest.json", manifest)
    destination = tmp_path / "recovered"
    with pytest.raises((ValueError, PermissionError)):
        restore_backup(bundle, destination, backup_only=True)
    assert not destination.exists()


def test_original_only_recovery_preserves_boundaries_and_private_permissions(
    sources, tmp_path, monkeypatch
):
    import core.enterprise_migration as migration

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    before = _snapshot(sources)
    for destination in (sources["data"], sources["data"] / "recovered", bundle / "recovered"):
        with pytest.raises(ValueError, match="separada"):
            restore_backup(bundle, destination, backup_only=True)
    monkeypatch.setattr(migration, "restrict_private_directory", lambda _: False)
    destination = tmp_path / "recovered"
    with pytest.raises(PermissionError, match="proteger"):
        restore_backup(bundle, destination, backup_only=True)
    assert list(destination.iterdir()) == []
    assert _snapshot(sources) == before


def test_cli_backup_only_recovery_requires_restore_and_preserves_evidence(
    sources, tmp_path, capsys
):
    from scripts.enterprise_migration import main

    for action in ("plan", "prepare", "verify", "review"):
        with pytest.raises(SystemExit) as error:
            main([action, "--bundle", "unused", "--backup-only-recovery"])
        assert error.value.code == 2
    capsys.readouterr()
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    (bundle / "candidate/unexpected.txt").write_text("unexpected")
    destination = tmp_path / "recovered"
    assert (
        main(
            [
                "restore",
                "--bundle",
                str(bundle),
                "--destination",
                str(destination),
                "--backup-only-recovery",
            ]
        )
        == 0
    )
    output = capsys.readouterr().out
    assert json.loads(output)["verification_scope"] == "backup_only"
    assert "secret" not in output
    assert "candidate" not in output


@pytest.mark.parametrize(
    "name", ["../outside", "/absolute", "data/../../outside", "C:/escape", "data\\escape"]
)
def test_manifest_traversal_rejected_before_recovery(sources, tmp_path, name):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    manifest = read_json(bundle / "manifest.json")
    manifest["backup"][name] = {}
    atomic_write_json(bundle / "manifest.json", manifest)
    with pytest.raises((ValueError, PermissionError)):
        restore_backup(bundle, tmp_path / "recovered")
    assert not (tmp_path / "recovered").exists()


def test_changed_origin_blocks_bundle_and_preserves_changes(sources, tmp_path, monkeypatch):
    import core.enterprise_migration as migration

    original = migration._prepare_candidate

    def change_origin(root, selected):
        original(root, selected)
        atomic_write_json(sources["data"] / "new.json", {"user_change": True})

    monkeypatch.setattr(migration, "_prepare_candidate", change_origin)
    bundle = tmp_path / "bundle"
    with pytest.raises(RuntimeError, match="origem mudou"):
        prepare_migration(sources, bundle, writers_stopped=True)
    assert read_json(bundle / "manifest.json")["state"] == "failed"
    assert read_json(sources["data"] / "new.json")["user_change"]
    with pytest.raises(ValueError):
        verify_bundle(bundle)


def test_partial_copy_failure_preserves_original_and_partial_evidence(
    sources, tmp_path, monkeypatch
):
    import core.enterprise_migration as migration

    before = _snapshot(sources)
    monkeypatch.setattr(
        migration, "_prepare_candidate", lambda *_: (_ for _ in ()).throw(OSError("fixture"))
    )
    with pytest.raises(OSError):
        prepare_migration(sources, tmp_path / "bundle", writers_stopped=True)
    assert _snapshot(sources) == before
    assert read_json(tmp_path / "bundle/manifest.json")["state"] == "failed"
    assert (tmp_path / "bundle/backup/data/conversations/c1.json").exists()


def test_sqlite_copy_includes_uncheckpointed_wal_and_refuses_overwrite(tmp_path):
    source = tmp_path / "source.db"
    with connect(source) as db:
        db.execute("CREATE TABLE fixture(value TEXT)")
    with connect(source) as db:
        db.execute("INSERT INTO fixture VALUES ('wal')")
        db.commit()
        destination = tmp_path / "copy.db"
        copy_database(source, destination, data_root=tmp_path)
        with connect(destination) as copy:
            assert copy.execute("SELECT value FROM fixture").fetchone()[0] == "wal"
        with pytest.raises(FileExistsError):
            copy_database(source, destination, data_root=tmp_path)


def _audit_writer(path, prefix):
    audit = AuditLogger(Path(path))
    for number in range(12):
        audit.record_store_write(
            actor=prefix, source="inventory", operation=f"write{number}", outcome="returned"
        )


def test_audit_two_processes_keeps_complete_lines(tmp_path):
    context = multiprocessing.get_context("spawn")
    path = tmp_path / "audit.log"
    processes = [
        context.Process(target=_audit_writer, args=(str(path), str(index))) for index in range(2)
    ]
    try:
        for process in processes:
            process.start()
        for process in processes:
            process.join(timeout=20)
        assert [process.exitcode for process in processes] == [0, 0]
        events = [json.loads(line) for line in path.read_text().splitlines()]
        assert len(events) == 24
        assert len({event["actor"] for event in events}) == 2
    finally:
        for process in processes:
            if process.is_alive():
                process.terminate()
                process.join(timeout=5)


def test_direct_write_audit_has_no_content_and_failure_does_not_replay(tmp_path, monkeypatch):
    settings = SimpleNamespace(data_dir=tmp_path)
    service = BusinessRecordService(settings=settings)
    service.save_record("customers", "private title", {"email": "secret fixture"})
    event = json.loads((tmp_path / "audit.log").read_text().splitlines()[-1])
    assert event["outcome"] == "committed"
    assert "private" not in json.dumps(event) and "secret" not in json.dumps(event)
    monkeypatch.setattr(
        AuditLogger,
        "record_store_write",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("sensitive fixture")),
    )
    saved = service.save_record("customers", "another", {})
    assert service.get(saved.id) is not None
    assert len(service.list_by_module("customers")) == 2


def test_archived_databases_are_not_rewritten_as_live_automation(sources, tmp_path):
    archive = sources["data"] / "backups/agent_tasks-old.db"
    copy_database(sources["data"] / "agent_tasks.db", archive, data_root=sources["data"])
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    with connect(bundle / "candidate/data/backups/agent_tasks-old.db") as db:
        checkpoint = json.loads(db.execute("SELECT checkpoint FROM agent_tasks").fetchone()[0])
        assert checkpoint["status"] == "waiting_confirmation"
    review = read_json(bundle / "manifest.json")["review"]
    assert review["orphan_account_owners"] == 1
    assert review["requires_review"]


def test_completed_task_and_supervisor_results_are_preserved(sources, tmp_path):
    tasks = AgentTaskStore(sources["data"] / "agent_tasks.db")
    completed = tasks.create("c1", {"pergunta": "historic"})
    completed.update(
        status="completed", result="historic verified result", verification={"files": True}
    )
    tasks.save(completed)
    with connect(sources["data"] / "agent_runs.db") as db:
        db.execute("CREATE TABLE agent_runs(id TEXT,scope TEXT,status TEXT,checkpoint TEXT)")
        db.execute(
            "INSERT INTO agent_runs VALUES('run1','c1','running',?)",
            (json.dumps({"status": "running", "scope": "c1"}),),
        )
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    task = AgentTaskStore(bundle / "candidate/data/agent_tasks.db").get(completed["id"], "c1")
    assert task["status"] == "completed" and task["result"] == "historic verified result"
    with connect(bundle / "candidate/data/agent_runs.db") as db:
        assert db.execute("SELECT status FROM agent_runs").fetchone()[0] == "cancelled"


def test_changed_database_value_same_count_invalidates_bundle(sources, tmp_path):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    with connect(bundle / "backup/data/agent_tasks.db") as db:
        db.execute("UPDATE agent_tasks SET checkpoint='{}'")
    with pytest.raises(ValueError, match="Integridade"):
        verify_bundle(bundle)


def test_corrupt_source_database_creates_no_bundle(sources, tmp_path):
    (sources["data"] / "broken.db").write_bytes(b"not a database")
    with pytest.raises(sqlite3.DatabaseError):
        prepare_migration(sources, tmp_path / "bundle", writers_stopped=True)
    assert not (tmp_path / "bundle").exists()


def test_sqlite_copy_timeout_releases_locks_and_leaves_no_destination(tmp_path):
    source = tmp_path / "busy.db"
    with connect(source) as db:
        db.execute("CREATE TABLE fixture(value TEXT)")
        db.commit()
        db.execute("BEGIN EXCLUSIVE")
        db.execute("INSERT INTO fixture VALUES ('pending')")
        with pytest.raises(TimeoutError):
            copy_database(source, tmp_path / "copy.db", data_root=tmp_path, timeout=0.000001)
    assert not (tmp_path / "copy.db").exists()
    copy_database(source, tmp_path / "copy.db", data_root=tmp_path)


def test_task_audit_redacts_arguments_and_error_payload(tmp_path):
    path = tmp_path / "audit.log"
    AuditLogger(path).record_task_action(
        task_id="t1",
        mode="executor",
        user="local",
        step=1,
        tool="fixture",
        args_summary="password=private credential; complete document",
        jev_decision="allowed",
        policy_decision="read",
        confirmation=None,
        result="secret result",
        error="private patient record",
    )
    text = path.read_text()
    assert "private" not in text and "secret result" not in text and "complete document" not in text
    assert json.loads(text)["error"] == "tool_error"


def test_direct_write_versions_change_without_logging_values(tmp_path):
    service = BusinessRecordService(settings=SimpleNamespace(data_dir=tmp_path))
    record = service.save_record("customers", "private name", {})
    service.save_record("customers", "private revised name", {}, record.id)
    events = [json.loads(line) for line in (tmp_path / "audit.log").read_text().splitlines()]
    assert events[0]["resource"] == events[1]["resource"]
    assert events[0]["version"] != events[1]["version"]
    assert "private" not in json.dumps(events)


def test_cli_plan_does_not_initialize_application_or_print_private_content(
    sources, monkeypatch, capsys
):
    from scripts.enterprise_migration import main
    import core.settings

    settings = SimpleNamespace(
        base_dir=sources["data"].parent,
        data_dir=sources["data"],
        inventory_file=sources["inventory"],
        memorias_file=sources["memory"],
        local_preferences_file=sources["data"] / "preferences.json",
        customer_profile_file=sources["data"] / "profile.json",
        chats_file=sources["data"] / "chats.json",
    )
    monkeypatch.setattr(core.settings, "Settings", lambda **_: settings)
    before = _snapshot(sources)
    assert main([]) == 0
    text = capsys.readouterr().out
    assert "secret" not in text and "legacy_stays_local" in text
    assert _snapshot(sources) == before


def test_account_audit_excludes_identity_and_credentials(tmp_path):
    from core.users import UserRole, UserService

    service = UserService(tmp_path)
    user = service.register("private@example.test", "private-password")
    service.update_user(user.id, role=UserRole.VIEWER, module_permissions={"inventory": ["read"]})
    service.change_password(user.id, "private-password", "rotated-password")
    text = (tmp_path / "audit.log").read_text()
    assert "private" not in text and "rotated" not in text and user.password_hash not in text
    assert {event["operation"] for event in map(json.loads, text.splitlines())} == {
        "register",
        "update_permissions",
        "change_password",
    }


@pytest.mark.parametrize("part", ["backup", "candidate"])
def test_changed_binary_invalidates_bundle(sources, tmp_path, part):
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    (bundle / part / "data/agent_workspaces/old/report.docx").write_bytes(b"altered")
    with pytest.raises(ValueError, match="Integridade"):
        verify_bundle(bundle)


def test_disposable_cache_and_baselines_excluded_but_business_files_preserved(sources, tmp_path):
    cache = sources["data"] / "cache/huggingface/invalid.db"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"derived model resource, not a business database")
    atomic_write_json(sources["data"] / "enterprise_baselines/old.json", {"fixture": True})
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    assert not (bundle / "backup/data/cache").exists()
    assert not (bundle / "backup/data/enterprise_baselines").exists()
    assert (bundle / "backup/data/agent_workspaces/old/report.docx").exists()
    assert plan_migration(sources)["excluded_data_directories"] == ["cache", "enterprise_baselines"]


def test_whatsapp_owned_conversation_is_kept(sources, tmp_path):
    atomic_write_json(
        sources["data"] / "whatsapp/connection.json",
        {"enabled": True, "owner_id": "alice", "conversation_id": "c2"},
    )
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    assert read_json(bundle / "candidate/data/whatsapp/connection.json")["conversation_id"] == "c2"


def test_business_link_is_rejected_even_inside_source_root(sources, tmp_path, monkeypatch):
    original = Path.is_symlink
    path = sources["data"] / "documents/linked-file"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"fixture")
    monkeypatch.setattr(Path, "is_symlink", lambda target: target == path or original(target))
    with pytest.raises(PermissionError, match="Links"):
        prepare_migration(sources, tmp_path / "bundle", writers_stopped=True)
    assert not (tmp_path / "bundle").exists()


def test_private_directory_failure_prevents_copy(sources, tmp_path, monkeypatch):
    import core.enterprise_migration as migration

    before = _snapshot(sources)
    monkeypatch.setattr(migration, "restrict_private_directory", lambda _: False)
    bundle = tmp_path / "bundle"
    with pytest.raises(PermissionError, match="proteger"):
        prepare_migration(sources, bundle, writers_stopped=True)
    assert list(bundle.iterdir()) == []
    assert _snapshot(sources) == before


def test_copy_root_privacy_failure_prevents_content_copy(sources, tmp_path, monkeypatch):
    import core.enterprise_migration as migration

    original = migration.restrict_private_directory

    def deny_backup(path):
        return False if Path(path).name == "backup" else original(path)

    monkeypatch.setattr(migration, "restrict_private_directory", deny_backup)
    bundle = tmp_path / "bundle"
    before = _snapshot(sources)
    with pytest.raises(PermissionError, match="raiz"):
        prepare_migration(sources, bundle, writers_stopped=True)
    assert not (bundle / "backup/data").exists()
    assert _snapshot(sources) == before


def test_runtime_review_maps_external_roots_without_activation(sources, tmp_path, monkeypatch):
    from core.enterprise_preflight import review_runtime

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    before = _snapshot(sources)
    monkeypatch.setitem(__import__("sys").modules, "core.llama_cpp", None)
    monkeypatch.setitem(__import__("sys").modules, "core.embeddings", None)
    report = review_runtime(sources, bundle, check_sources=True, writers_stopped=True)
    assert report["state"] == "reviewed" and report["configured_roots_match"]
    assert report["source_freshness"]["state"] == "matches"
    assert not report["production_ready"] and not report["activation_performed"]
    assert (
        report["runtime_files"]["inventory"]["candidate_relative_path"]
        == "inventory/inventory.json"
    )
    assert report["runtime_files"]["memory"]["outside_original_data"]
    assert report["runtime_files"]["inventory"]["sqlite_present"]
    assert "secret" not in json.dumps(report)
    assert _snapshot(sources) == before


def test_runtime_review_maps_files_inside_data(sources, tmp_path):
    from core.enterprise_preflight import review_runtime

    sources["inventory"] = sources["data"] / "nested/inventory.json"
    atomic_write_json(sources["inventory"], {"items": [], "movimentacoes": []})
    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    entry = review_runtime(sources, bundle)["runtime_files"]["inventory"]
    assert entry["candidate_relative_path"] == "data/nested/inventory.json"
    assert not entry["outside_original_data"] and entry["sqlite_present"]


@pytest.mark.parametrize("change", ["content", "added", "removed", "sqlite"])
def test_runtime_review_detects_stale_sources(sources, tmp_path, change):
    from core.enterprise_preflight import review_runtime

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    if change == "content":
        atomic_write_json(sources["memory"], [{"texto": "Alterado"}])
    elif change == "added":
        atomic_write_json(sources["data"] / "new.json", {})
    elif change == "removed":
        sources["memory"].unlink()
    else:
        with connect(sources["data"] / "agent_tasks.db") as db:
            db.execute("UPDATE agent_tasks SET scope='changed'")
    report = review_runtime(sources, bundle, check_sources=True, writers_stopped=True)
    assert report["state"] == "needs_review"
    assert report["source_freshness"]["state"] == "diverged"
    assert not report["production_ready"]


def test_runtime_review_requires_stopped_writers_for_freshness(sources, tmp_path):
    from core.enterprise_preflight import review_runtime

    with pytest.raises(ValueError, match="escritores"):
        review_runtime(sources, tmp_path / "missing", check_sources=True)


def test_runtime_review_root_change_is_not_accepted(sources, tmp_path):
    from core.enterprise_preflight import review_runtime

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    changed = {**sources, "memory": tmp_path / "other.json"}
    report = review_runtime(changed, bundle)
    assert report["state"] == "needs_review" and not report["configured_roots_match"]
    assert report["source_freshness"]["state"] == "not_checked"


def test_runtime_review_integrity_corruption_is_not_accepted(sources, tmp_path):
    from core.enterprise_preflight import review_runtime

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    atomic_write_json(bundle / "candidate/data/users/forged.json", {})
    with pytest.raises(ValueError, match="manifesto"):
        review_runtime(sources, bundle)


def test_runtime_review_unknown_root_is_not_accepted(sources, tmp_path):
    from core.enterprise_preflight import review_runtime

    with pytest.raises(ValueError, match="origens"):
        review_runtime({**sources, "unknown": tmp_path / "unknown"}, tmp_path / "missing")


def test_runtime_review_cli_requires_quiescent_sources():
    from scripts.enterprise_migration import main

    with pytest.raises(SystemExit) as error:
        main(["review", "--bundle", "unused", "--check-sources"])
    assert error.value.code == 2


def test_runtime_review_cli_private_report_cannot_be_overwritten(
    sources, tmp_path, monkeypatch, capsys
):
    from scripts import enterprise_migration as cli

    bundle = tmp_path / "bundle"
    prepare_migration(sources, bundle, writers_stopped=True)
    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/enterprise_migration.py"))
    monkeypatch.setattr(cli, "sources_from_settings", lambda _: sources)
    output = tmp_path / "data/enterprise_baselines/review.json"
    args = ["review", "--bundle", str(bundle), "--output", str(output)]
    assert cli.main(args) == 0
    first = output.read_bytes()
    assert read_json(output)["bundle_integrity"] == "verified"
    assert cli.main(args) == 1
    assert output.read_bytes() == first
    assert "secret" not in capsys.readouterr().out


def test_migrated_runtime_http_login_access_and_download(sources, tmp_path, monkeypatch):
    import time

    from fastapi.testclient import TestClient
    from pypdf import PdfReader

    from core.chat_service import ChatCoordinator
    from core.enterprise_migration import _copy_files, _tree
    from core.enterprise_preflight import review_runtime
    from core.settings import Settings
    from core.web_api import EventHub, create_app

    bundle, runtime = tmp_path / "bundle", tmp_path / "runtime"
    prepare_migration(sources, bundle, writers_stopped=True)
    report = review_runtime(sources, bundle, check_sources=True, writers_stopped=True)
    before = _snapshot(sources)
    _copy_files(_tree(bundle / "candidate"), runtime)
    paths = {
        alias: runtime / item["candidate_relative_path"]
        for alias, item in report["runtime_files"].items()
    }
    settings = Settings(
        _env_file=None,
        base_dir=runtime,
        data_dir=paths["data"],
        logs_dir=runtime / "logs",
        inventory_file=paths["inventory"],
        memorias_file=paths["memory"],
        chats_file=runtime / "chats.json",
    )
    settings.agent.explicit_module_access = True
    settings.security.allowed_file_roots = [str(runtime)]
    settings.memory.auto_extract_facts = False
    settings.decision.enabled = False
    settings.telemetry.enabled = False
    settings.modules.set_enabled(["chat", "settings"])
    monkeypatch.setattr("core.settings._settings", settings)
    monkeypatch.setattr("core.inventory._inventory_service", None)
    monkeypatch.setattr("core.business_records._business_record_service", None)

    def forbidden(*args, **kwargs):
        raise AssertionError("A consulta direta não deve carregar modelo ou embeddings")

    monkeypatch.setattr("core.memory.create_sentence_transformer", forbidden)
    chat = ChatCoordinator(settings=settings, event_hub=EventHub(), ensure_model_ready=forbidden)
    app = create_app(settings=settings, chat_coordinator=chat, event_hub=chat.event_hub)
    users = app.state.user_service
    users.register("admin@synthetic.test", "synthetic-password")
    reader = users.register("reader@synthetic.test", "synthetic-password")
    other = users.register("other@synthetic.test", "synthetic-password")
    users.update_user(
        reader.id,
        module_permissions={"inventory": ["read"], "suppliers": [], "reports": ["read", "write"]},
    )
    try:
        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login", json={"email": reader.email, "password": "synthetic-password"}
            )
            assert login.status_code == 200
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}

            def submit(message, conversation=""):
                result = client.post(
                    "/api/v1/chat/messages",
                    headers=headers,
                    json={"message": message, "conversation_id": conversation, "work_mode": True},
                )
                assert result.status_code == 202
                job = result.json()["job"]
                deadline = time.monotonic() + 10
                while job["status"] not in {"completed", "failed", "cancelled"}:
                    assert time.monotonic() < deadline
                    time.sleep(0.02)
                    job = client.get(f"/api/v1/chat/jobs/{job['id']}", headers=headers).json()[
                        "job"
                    ]
                assert job["status"] == "completed", job["error"]
                assert job["timings"]["model_state"] == "not_used"
                return job

            assert "Sem permissão" in submit("liste meu estoque")["response"]
            assert "Sem permissão" in submit("acesse fornecedores e liste todos")["response"]
            job = submit("Acesse estoque e gere um relatório do estoque em PDF")
            assert job["access_modules"] == ["inventory"] and len(job["attachments"]) == 1
            attachment = job["attachments"][0]["id"]
            file = client.get(f"/api/v1/chat/attachments/{attachment}", headers=headers)
            assert file.status_code == 200 and file.content.startswith(b"%PDF")
            from io import BytesIO

            text = "\n".join(
                page.extract_text() or "" for page in PdfReader(BytesIO(file.content)).pages
            )
            assert "Papel" in text and "7 unidades" in text
            assert (
                "Sem permissão" in submit("liste meu estoque", job["conversation_id"])["response"]
            )
            foreign = {
                "Authorization": "Bearer "
                + users.authenticate(other.email, "synthetic-password").access_token
            }
            assert (
                client.get(f"/api/v1/chat/attachments/{attachment}", headers=foreign).status_code
                == 404
            )
            assert (
                client.post(
                    "/api/v1/inventory", headers=headers, json={"nome": "Bloqueado"}
                ).status_code
                == 403
            )
            users.update_user(reader.id, module_permissions={"inventory": []})
            assert "Sem permissão" in submit("acesse estoque e liste todos")["response"]
    finally:
        chat.shutdown()
        chat._executor.shutdown(wait=True, cancel_futures=True)
        app.state.document_service.shutdown()
        app.state.whatsapp_service.db.close()
    assert _snapshot(sources) == before
    assert verify_bundle(bundle)["state"] == "verified"
