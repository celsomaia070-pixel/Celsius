"""E4.4d.2 - simulação de descarte bloqueada, testes isolados e contrato HTTP."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.business_records import BusinessRecordService
from core.quote_retention_simulation import simulate_retention
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.workflows import BusinessWorkflowService


_NOW = datetime(2026, 10, 11, 14, 0, tzinfo=timezone.utc)


def _row(status="stale_revision", *, age=90, name="a", duplicate=False, timestamp=None):
    return {
        "export_id": name,
        "quote_id": "quote-ficticia",
        "format": "pdf",
        "owner_id": "synthetic",
        "status": status,
        "created_at": timestamp
        if timestamp is not None
        else (_NOW - timedelta(days=age)).isoformat(),
        "file_sha256": name * 64,
        **({"duplicate_of": "original"} if duplicate else {}),
    }


def _inventory(items, *, truncated=False, next_offset=None, offset=0):
    return {
        "items": items,
        "status_counts": {item["status"]: 1 for item in items},
        "scanned": len(items),
        "truncated": truncated,
        "offset": offset,
        "limit": 50,
        "next_offset": next_offset,
    }


@pytest.mark.parametrize("days", [0, -1, 36501, True, "60", 1.5])
def test_invalid_age_days_fail_closed(days):
    with pytest.raises(ValueError):
        simulate_retention(_inventory([]), min_age_days=days, now=_NOW)


def test_old_revision_and_orphan_are_review_only_not_deletions():
    result = simulate_retention(
        _inventory([_row(), _row("orphan_quote", age=200, name="b")]),
        min_age_days=60,
        now=_NOW,
    )
    assert result["mode"] == "simulation_only"
    assert result["execution_enabled"] is False
    assert result["can_apply"] is False
    assert result["destructive_actions"] == []
    assert result["counts"]["review_retention"] == 2
    assert len(result["missing_prerequisites"]) >= 6
    assert any("backup" in x for x in result["missing_prerequisites"])
    assert not result["truncated"]


def test_recent_and_current_never_become_discard_candidates():
    result = simulate_retention(
        _inventory(
            [
                _row("stale_revision", age=59),
                _row("current", age=999, name="b"),
                _row("stale_snapshot", age=999, name="c"),
            ]
        ),
        min_age_days=60,
        now=_NOW,
    )
    assert [item["decision"] for item in result["items"]] == [
        "hold",
        "hold",
        "manual_investigation",
    ]


def test_duplicate_review_requires_explicit_checkbox_and_age():
    items = [_row("current", age=800, duplicate=True)]
    hold = simulate_retention(_inventory(items), min_age_days=365, now=_NOW)
    review = simulate_retention(
        _inventory(items), min_age_days=365, include_duplicate_review=True, now=_NOW
    )
    assert hold["items"][0]["decision"] == "hold"
    assert review["items"][0]["decision"] == "review_duplicate"
    assert not review["can_apply"]


@pytest.mark.parametrize(
    "status",
    [
        "tampered",
        "missing_file",
        "invalid_manifest",
        "untracked_document",
        "unreadable_file",
        "unsafe_link",
        "unreconciled_source",
        "requires_manual_verification",
        "unsupported_policy",
        "stale_snapshot",
    ],
)
def test_untrusted_states_require_manual_investigation(status):
    result = simulate_retention(_inventory([_row(status, age=999)]), min_age_days=1, now=_NOW)
    assert result["items"][0]["decision"] == "manual_investigation"


def test_unknown_timestamp_clock_skew_and_short_lived_review():
    unknown = _row(timestamp="not a real date")
    ahead = _row(timestamp=(_NOW + timedelta(days=2)).isoformat(), name="b")
    result = simulate_retention(_inventory([unknown, ahead]), min_age_days=1, now=_NOW)
    assert result["items"][0]["decision"] == "manual_investigation"
    assert result["items"][1]["decision"] == "hold"
    assert result["items"][1]["age_days"] == 0


def test_truncated_inventory_or_next_page_must_never_be_called_complete():
    first = simulate_retention(_inventory([_row()], next_offset=50), min_age_days=1, now=_NOW)
    second = simulate_retention(_inventory([_row()], truncated=True), min_age_days=1, now=_NOW)
    assert first["truncated"] and second["truncated"]
    assert first["next_offset"] == 50
    assert first["can_apply"] is False


def test_simulation_digest_changes_with_manifest_and_parameters():
    inventory = _inventory([_row()])
    first = simulate_retention(inventory, min_age_days=30, now=_NOW)
    same = simulate_retention(inventory, min_age_days=30, now=_NOW)
    changed = simulate_retention(inventory, min_age_days=60, now=_NOW)
    assert first["preview_sha256"] == same["preview_sha256"]
    # Ticks de relógio dentro do dia não invalidam a impressão digital.
    later = simulate_retention(inventory, min_age_days=30, now=_NOW + timedelta(minutes=20))
    assert first["preview_sha256"] == later["preview_sha256"]
    assert first["preview_sha256"] != changed["preview_sha256"]
    inventory["items"][0]["file_sha256"] = "f" * 64
    assert (
        first["preview_sha256"]
        != simulate_retention(inventory, min_age_days=30, now=_NOW)["preview_sha256"]
    )


@pytest.fixture
def service_context(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "retention-test-token"
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    service = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=object(),
        relationship_service=object(),
    )
    quote = service.save_quote(
        {
            "titulo": "Proposta só sintética",
            "line_items": [{"description": "Serviço", "quantity": "1", "unit_price": "12,50"}],
        }
    )
    return settings, records, service, quote


def test_service_dry_run_does_not_mutate_exports(service_context):
    settings, _, service, quote = service_context
    created = service.export_quote(quote["id"], output_format="pdf", revision=quote["revision"])
    doc = service.quote_export_file(quote["id"], created["export_id"])
    before = doc.read_bytes()
    manifest = doc.with_suffix(".json")
    before_meta = manifest.read_bytes()
    simulated = service.simulate_quote_retention(min_age_days=1)
    assert simulated["counts"]["hold"] == 1
    assert not simulated["can_apply"]
    assert doc.read_bytes() == before
    assert manifest.read_bytes() == before_meta
    assert not list(settings.data_dir.rglob("*quarantine*"))


def test_service_admin_permission_and_grant_before_read(service_context):
    _, _, service, _ = service_context
    with (
        bind_principal(Principal("normal", "user", (("quotes", ("read", "write", "execute")),))),
        pytest.raises(PermissionError, match="administrador"),
    ):
        service.simulate_quote_retention(min_age_days=1)
    with (
        bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))),
        pytest.raises(PermissionError, match="administrador"),
    ):
        service.simulate_quote_retention(min_age_days=1)
    with (
        bind_principal(Principal("admin-limited", "admin", (("quotes", ()),))),
        pytest.raises(PermissionError, match="read"),
    ):
        service.simulate_quote_retention(min_age_days=1)


def test_api_is_preview_only_bounded_and_authenticated(service_context):
    settings, _, service, quote = service_context
    service.export_quote(quote["id"], output_format="pdf", revision=quote["revision"])
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    headers = {"Authorization": "Bearer retention-test-token"}
    with TestClient(app) as client:
        path = "/api/v1/quotes/exports/retention/preview"
        good = client.post(path, headers=headers, json={"min_age_days": 1})
        assert good.status_code == 200, good.text
        body = good.json()["preview"]
        assert body["mode"] == "simulation_only" and body["can_apply"] is False
        assert body["destructive_actions"] == []
        assert len(body["items"]) == 1
        for invalid in (0, -1, 36501):
            assert (
                client.post(path, headers=headers, json={"min_age_days": invalid}).status_code
                == 422
            )
        assert (
            client.post(path, headers=headers, json={"min_age_days": 1, "limit": 1000}).status_code
            == 422
        )
        assert (
            client.post(
                path, headers=headers, json={"min_age_days": 1, "execute": True}
            ).status_code
            == 422
        )
        assert client.get(path, headers=headers).status_code == 405
        assert client.delete(path, headers=headers).status_code == 405
        assert client.post(
            path + "/apply", headers=headers, json={"min_age_days": 1}
        ).status_code in (404, 405)
        assert client.post(path, json={"min_age_days": 1}).status_code in (401, 403)


def test_synthetic_backup_and_restore_rehearsal_is_hash_exact(tmp_path):
    """Exercício de backup/restauração só em diretório temporário fictício."""
    import hashlib
    import shutil

    folder = tmp_path / "synthetic"
    folder.mkdir()
    original = folder / "only-test.pdf"
    manifest = folder / "only-test.json"
    original.write_bytes(b"%PDF-1.4\nsynthetic e4d2\n")
    manifest.write_text('{"only":"synthetic"}', encoding="utf-8")
    before = {
        file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in (original, manifest)
    }
    backup = tmp_path / "backup"
    backup.mkdir()
    for file in (original, manifest):
        shutil.copy2(file, backup / file.name)
    assert all(
        hashlib.sha256((backup / name).read_bytes()).hexdigest() == sha
        for name, sha in before.items()
    )
    # Simula uma falha e restaura a cópia; não é operação do backend.
    original.write_bytes(b"synthetic corruption")
    manifest.unlink()
    for name in before:
        shutil.copy2(backup / name, folder / name)
    assert all(
        hashlib.sha256((folder / name).read_bytes()).hexdigest() == sha
        for name, sha in before.items()
    )


def test_unknown_status_never_becomes_safe_hold_or_discard_candidate():
    row = _row("unrecognized_future_status", age=900)
    result = simulate_retention(_inventory([row]), min_age_days=5, now=_NOW)
    assert result["items"][0]["decision"] == "manual_investigation"
    assert result["can_apply"] is False


def test_preview_digest_tracks_manifest_time_even_when_age_and_decision_stay_same():
    old = _row(age=90)
    inventory = _inventory([old])
    before = simulate_retention(inventory, min_age_days=30, now=_NOW)
    updated = (datetime.fromisoformat(old["created_at"]) - timedelta(minutes=1)).isoformat()
    old["created_at"] = updated
    after = simulate_retention(inventory, min_age_days=30, now=_NOW)
    assert before["items"][0]["age_days"] == after["items"][0]["age_days"]
    assert before["items"][0]["decision"] == after["items"][0]["decision"]
    assert before["preview_sha256"] != after["preview_sha256"]


def test_preview_api_rejects_boolean_instead_of_age_number(service_context):
    settings, _, service, _ = service_context
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/quotes/exports/retention/preview",
            headers={"Authorization": "Bearer retention-test-token"},
            json={"min_age_days": True},
        )
        assert response.status_code == 422
        for invalid in (
            {"min_age_days": "90"},
            {"min_age_days": 90, "include_duplicate_review": "true"},
            {"min_age_days": 90, "limit": True},
            {"min_age_days": 90, "offset": 1.5},
        ):
            rejected = client.post(
                "/api/v1/quotes/exports/retention/preview",
                headers={"Authorization": "Bearer retention-test-token"},
                json=invalid,
            )
            assert rejected.status_code == 422, (invalid, rejected.text)
