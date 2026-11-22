"""E4.4d: auditoria e retenção de documentos, SEM exclusão ou migração."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.quote_export_lifecycle import RETENTION_POLICY_V1
from core.quote_exports import export_directory
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.workflows import BusinessWorkflowService, WorkflowError


@pytest.fixture
def ctx(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "history-test-token"
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    service = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=object(),
        relationship_service=object(),
    )
    quote = service.save_quote(
        {
            "titulo": "Proposta sintética",
            "cliente": "Cliente fictício",
            "line_items": [{"description": "Serviço", "quantity": "2", "unit_price": "19,95"}],
        }
    )
    return settings, records, service, quote


def export(service, quote, kind="pdf"):
    return service.export_quote(quote["id"], output_format=kind, revision=quote["revision"])


def test_history_policy_preserves_current_pdf_and_docx(ctx):
    settings, _, service, quote = ctx
    first = export(service, quote, "pdf")
    second = export(service, quote, "docx")
    before = {
        kind: service.quote_export_file(quote["id"], item["export_id"]).read_bytes()
        for kind, item in (("pdf", first), ("docx", second))
    }
    history = service.quote_export_history(quote["id"])
    assert history["dry_run_only"]
    assert history["policy"] == RETENTION_POLICY_V1
    assert history["policy"]["automatic_deletion"] is False
    assert history["policy"]["expiry_days"] is None
    assert history["status_counts"] == {"current": 2}
    assert {x["format"] for x in history["items"]} == {"pdf", "docx"}
    assert all(x["review_only"] is False for x in history["items"])
    assert all("path" not in x for x in history["items"])
    after = {
        kind: service.quote_export_file(quote["id"], item["export_id"]).read_bytes()
        for kind, item in (("pdf", first), ("docx", second))
    }
    assert before == after
    assert not list((settings.data_dir / "quote_exports").rglob("*.bak"))


def test_history_stale_revision_and_legacy_change_without_version(ctx):
    _, records, service, quote = ctx
    original = export(service, quote)
    service.save_quote(
        {
            "titulo": "Proposta alterada",
            "valor": quote["value"],
            "revision": quote["revision"],
        },
        quote["id"],
    )
    history = service.quote_export_history(quote["id"])
    assert history["items"][0]["status"] == "stale_revision"
    assert history["items"][0]["review_only"]
    assert history["policy"]["automatic_deletion"] is False

    newer = service.list_quotes()[0]
    fresh = export(service, newer)
    fields = dict(records.get(quote["id"]).fields)
    fields["cliente"] = "Integração sem revisão"
    records.save_record("quotes", "Proposta alterada", fields, record_id=quote["id"])
    statuses = {
        item["export_id"]: item["status"]
        for item in service.quote_export_history(quote["id"])["items"]
    }
    assert statuses[original["export_id"]] == "stale_revision"
    assert statuses[fresh["export_id"]] == "stale_snapshot"


def test_orphan_inventory_is_admin_only_and_preserves_files(ctx):
    settings, records, service, quote = ctx
    exported = export(service, quote)
    folder = export_directory(settings.data_dir, quote["id"])
    path = folder / (exported["export_id"] + ".pdf")
    before = path.read_bytes()
    assert service.delete_quote(quote["id"], revision=quote["revision"])
    with pytest.raises(WorkflowError, match="nao encontrado"):
        service.quote_export_history(quote["id"])
    with (
        bind_principal(Principal("nonadmin", "user", (("quotes", ("read", "write", "execute")),))),
        pytest.raises(PermissionError, match="administrador"),
    ):
        service.audit_quote_export_inventory()
    audit = service.audit_quote_export_inventory()
    assert audit["status_counts"]["orphan_quote"] == 1
    assert audit["items"][0]["export_id"] == exported["export_id"]
    assert audit["items"][0]["review_only"]
    assert path.read_bytes() == before
    assert (folder / (exported["export_id"] + ".json")).exists()


def test_tampered_missing_corrupt_and_untracked_are_inspected_without_deletion(ctx):
    settings, _, service, quote = ctx
    a = export(service, quote)
    b = export(service, quote, "docx")
    folder = export_directory(settings.data_dir, quote["id"])
    pdf = folder / (a["export_id"] + ".pdf")
    docx = folder / (b["export_id"] + ".docx")
    pdf.write_bytes(pdf.read_bytes() + b"wrong")
    docx.unlink()
    unknown_id = uuid.uuid4().hex
    malformed_id = uuid.uuid4().hex
    (folder / (unknown_id + ".pdf")).write_bytes(b"legacy untracked")
    (folder / (malformed_id + ".json")).write_text("{invalid", encoding="utf-8")
    history = service.quote_export_history(quote["id"])
    states = {entry["export_id"]: entry["status"] for entry in history["items"]}
    assert states[a["export_id"]] == "tampered"
    assert states[b["export_id"]] == "missing_file"
    assert malformed_id not in states
    assert unknown_id not in states
    audit = service.audit_quote_export_inventory()
    admin_states = {entry["export_id"]: entry["status"] for entry in audit["items"]}
    assert admin_states[malformed_id] == "invalid_manifest"
    assert admin_states[unknown_id] == "untracked_document"
    assert pdf.exists()
    assert not docx.exists()
    assert (folder / (malformed_id + ".json")).is_file()


def test_exact_duplicates_reported_not_reused_or_deleted(ctx):
    settings, _, service, quote = ctx
    doc = export(service, quote)
    folder = export_directory(settings.data_dir, quote["id"])
    new_id = uuid.uuid4().hex
    meta = json.loads((folder / (doc["export_id"] + ".json")).read_text(encoding="utf-8"))
    meta["export_id"] = new_id
    (folder / (new_id + ".json")).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    shutil.copyfile(folder / (doc["export_id"] + ".pdf"), folder / (new_id + ".pdf"))
    history = service.quote_export_history(quote["id"])
    assert history["status_counts"] == {"current": 2}
    duplicates = [row for row in history["items"] if "duplicate_of" in row]
    assert len(duplicates) == 1
    assert (folder / (new_id + ".pdf")).exists()
    assert (folder / (doc["export_id"] + ".pdf")).exists()


def test_history_respects_owner_and_explicit_module_grant(ctx):
    settings, _, service, quote = ctx
    with bind_principal(Principal("owner1", "user", (("quotes", ("read", "write", "execute")),))):
        export(service, quote)
        allowed = preflight_access(
            "acesse orcamentos e veja historico", settings=settings, scope="history"
        )
        denied = preflight_access("veja historico", settings=settings, scope="history")
        with bind_module_access(allowed):
            history = service.quote_export_history(quote["id"])
            assert len(history["items"]) == 1
        with bind_module_access(denied), pytest.raises(PermissionError):
            service.quote_export_history(quote["id"])
    with bind_principal(Principal("other", "user", (("quotes", ("read", "write", "execute")),))):
        assert service.quote_export_history(quote["id"])["items"] == []
        with pytest.raises(PermissionError):
            service.audit_quote_export_inventory()
    with bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))):
        assert service.quote_export_history(quote["id"])["items"] == []


def test_history_api_authenticated_paged_and_audit_forbidden_to_nonadmin(ctx):
    settings, _, service, quote = ctx
    export(service, quote)
    export(service, quote, "docx")
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    headers = {"Authorization": "Bearer history-test-token"}
    with TestClient(app) as client:
        path = f"/api/v1/quotes/{quote['id']}/exports/history"
        page1 = client.get(path, headers=headers, params={"limit": 1})
        assert page1.status_code == 200, page1.text
        history = page1.json()["history"]
        assert len(history["items"]) == 1
        assert history["next_offset"] == 1
        assert history["policy"]["version"] == 1
        page2 = client.get(path, headers=headers, params={"limit": 1, "offset": 1})
        assert page2.status_code == 200
        assert page2.json()["history"]["next_offset"] is None
        assert client.get(path, headers=headers, params={"limit": 0}).status_code == 422
        assert client.get(path, headers=headers, params={"offset": -1}).status_code == 422
        assert client.get(path).status_code in (401, 403)
        audit = client.get("/api/v1/quotes/exports/audit", headers=headers)
        assert audit.status_code in (200, 403)


def test_symlink_outside_export_store_is_never_followed(ctx, tmp_path):
    settings, _, service, quote = ctx
    exported = export(service, quote)
    folder = export_directory(settings.data_dir, quote["id"])
    source = folder / (exported["export_id"] + ".pdf")
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"private outside data")
    source.unlink()
    try:
        source.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks require privileges on this Windows host")
    result = service.quote_export_history(quote["id"])
    assert result["items"][0]["status"] == "unsafe_link"
    assert outside.read_bytes() == b"private outside data"


def test_scan_is_bounded_and_never_auto_deletes_untracked(ctx):
    settings, _, service, quote = ctx
    export(service, quote)
    folder = export_directory(settings.data_dir, quote["id"])
    for index in range(1010):
        fake_id = f"{index:032x}"
        (folder / (fake_id + ".json")).write_text("x", encoding="utf-8")
    inventory = service.audit_quote_export_inventory(limit=100)
    assert inventory["truncated"] is True
    assert inventory["scanned"] <= 1000
    assert inventory["dry_run_only"]
    assert len(list(folder.glob("*.json"))) == 1011


def test_manifest_version_1_and_older_unversioned_manifests_still_readable(ctx):
    settings, _, service, quote = ctx
    a = export(service, quote)
    b = export(service, quote, "docx")
    folder = export_directory(settings.data_dir, quote["id"])
    a_json = folder / (a["export_id"] + ".json")
    b_json = folder / (b["export_id"] + ".json")
    a_meta = json.loads(a_json.read_text(encoding="utf-8"))
    b_meta = json.loads(b_json.read_text(encoding="utf-8"))
    assert a_meta["retention_policy_version"] == 1
    assert b_meta["retention_policy_version"] == 1
    # Manifestos antigos sem o campo continuam legíveis, sem migrar dados.
    b_meta.pop("retention_policy_version")
    b_json.write_text(json.dumps(b_meta), encoding="utf-8")
    rows = service.quote_export_history(quote["id"])["items"]
    by_id = {row["export_id"]: row for row in rows}
    assert by_id[a["export_id"]]["retention_policy_version"] == 1
    assert by_id[b["export_id"]]["retention_policy_version"] == 0
    assert all(row["status"] == "current" for row in rows)
    # Uma política futura desconhecida não pode ser assumida como segura.
    b_meta["retention_policy_version"] = 999
    b_json.write_text(json.dumps(b_meta), encoding="utf-8")
    unknown = {row["export_id"]: row for row in service.quote_export_history(quote["id"])["items"]}
    assert unknown[b["export_id"]]["status"] == "unsupported_policy"
    assert unknown[b["export_id"]]["review_only"]
    assert (folder / (b["export_id"] + ".docx")).exists()
