"""E4.4c — provas do PDF/DOCX derivadas da mesma revisão/total Decimal."""

import hashlib
import json

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfReader

from core.business_records import BusinessRecordService
from core.module_access_context import bind_module_access, preflight_access
from core.quote_exports import quote_export_text, snapshot_digest
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.web_api import EventHub, create_app
from core.workflows import BusinessWorkflowService, QuoteConflictError, WorkflowError


@pytest.fixture
def quotes(tmp_path):
    settings = Settings(
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "resources",
        logs_dir=tmp_path / "logs",
    )
    settings.mobile.pairing_token = "export-token"
    records = BusinessRecordService(data_file=tmp_path / "business_records.json", settings=settings)
    service = BusinessWorkflowService(
        settings=settings,
        record_service=records,
        operations_service=object(),
        relationship_service=object(),
    )
    lines = [
        {"description": "Instalação elétrica", "quantity": "3", "unit_price": "1.200,45"},
        {"description": "Peça nova", "quantity": "0,125", "unit_price": "10,10"},
    ]
    item = service.save_quote(
        {
            "titulo": "Orçamento de revisão",
            "cliente": "Cliente fictício",
            "line_items": lines,
            "status": "Aprovado",
        }
    )
    return settings, records, service, item


@pytest.mark.parametrize("output_format", ["pdf", "docx"])
def test_export_matches_current_reconciled_snapshot_and_hash(quotes, output_format):
    settings, records, service, item = quotes
    exported = service.export_quote(
        item["id"], output_format=output_format, revision=item["revision"]
    )
    path = service.quote_export_file(item["id"], exported["export_id"])
    assert path.suffix == f".{output_format}"
    assert path.resolve().is_relative_to((settings.data_dir / "quote_exports").resolve())
    assert hashlib.sha256(path.read_bytes()).hexdigest() == exported["sha256"]
    assert exported["snapshot_sha256"] == snapshot_digest(service.preview_quote(item["id"]))
    if output_format == "pdf":
        reader = PdfReader(str(path))
        doc_text = "\n".join(page.extract_text() for page in reader.pages)
        assert path.read_bytes().startswith(b"%PDF")
    else:
        doc = Document(str(path))
        doc_text = "\n".join(paragraph.text for paragraph in doc.paragraphs)
        assert path.read_bytes()[:2] == b"PK"
    assert "3602.61" in doc_text
    assert "3601.35" in doc_text
    assert "1.26" in doc_text
    assert str(item["revision"]) in doc_text
    assert exported["snapshot_sha256"] in doc_text
    assert "Cliente fict" in doc_text


def test_legacy_has_no_proven_reconciled_export(quotes):
    _, _, service, _ = quotes
    legacy = service.save_quote({"titulo": "Legado", "itens": "texto livre", "valor": "123,45"})
    with pytest.raises(WorkflowError, match="legado"):
        service.export_quote(legacy["id"], output_format="pdf", revision=legacy["revision"])


def test_file_corruption_and_revision_change_block_download(quotes):
    settings, records, service, item = quotes
    exported = service.export_quote(item["id"], output_format="pdf", revision=item["revision"])
    path = service.quote_export_file(item["id"], exported["export_id"])
    path.write_bytes(path.read_bytes() + b"tampered")
    with pytest.raises(WorkflowError, match="alterado"):
        service.quote_export_file(item["id"], exported["export_id"])
    exported2 = service.export_quote(item["id"], output_format="pdf", revision=item["revision"])
    service.save_quote(
        {
            "titulo": "Editado",
            "revision": item["revision"],
            "valor": item["value"],
            "status": "Enviado",
        },
        item["id"],
    )
    with pytest.raises(WorkflowError, match="revisao"):
        service.quote_export_file(item["id"], exported2["export_id"])
    with pytest.raises(QuoteConflictError, match="alterado"):
        service.export_quote(item["id"], output_format="pdf", revision=item["revision"])


def test_export_checks_revision_again_after_render_before_publication(quotes, monkeypatch):
    from processors.report import GeradorRelatorio

    settings, records, service, item = quotes
    real = GeradorRelatorio.exportar_pdf

    def racing(*args, **kwargs):
        result = real(*args, **kwargs)
        service.save_quote(
            {
                "titulo": "Modificado enquanto exportava",
                "status": "Enviado",
                "valor": item["value"],
                "revision": item["revision"],
            },
            item["id"],
        )
        return result

    monkeypatch.setattr(GeradorRelatorio, "exportar_pdf", racing)
    with pytest.raises(QuoteConflictError, match="alterado"):
        service.export_quote(item["id"], output_format="pdf", revision=item["revision"])
    folder = settings.data_dir / "quote_exports"
    assert not list(folder.rglob("*.pdf"))
    assert not list(folder.rglob("*.json"))


def test_export_permission_and_owner_binding(quotes):
    settings, _, service, item = quotes
    with bind_principal(Principal("owner", "user", (("quotes", ("read", "write", "execute")),))):
        denied = preflight_access("exporte", settings=settings, scope="quote")
        with bind_module_access(denied), pytest.raises(PermissionError):
            service.export_quote(item["id"], output_format="pdf", revision=item["revision"])
        allowed = preflight_access("acesse orcamentos e exporte", settings=settings, scope="quote")
        with bind_module_access(allowed):
            generated = service.export_quote(
                item["id"], output_format="pdf", revision=item["revision"]
            )
            assert service.quote_export_file(item["id"], generated["export_id"]).exists()
    with (
        bind_principal(Principal("other", "user", (("quotes", ("read", "write", "execute")),))),
        pytest.raises(WorkflowError, match="conta"),
    ):
        service.quote_export_file(item["id"], generated["export_id"])
    with (
        bind_principal(Principal("viewer", "viewer", (("quotes", ("read",)),))),
        pytest.raises(PermissionError),
    ):
        service.export_quote(item["id"], output_format="pdf", revision=item["revision"])


def test_http_export_and_authenticated_download_and_validation(quotes):
    settings, _, service, item = quotes
    app = create_app(settings=settings, workflow_service=service, event_hub=EventHub())
    headers = {"Authorization": "Bearer export-token"}
    with TestClient(app) as client:
        posted = client.post(
            f"/api/v1/quotes/{item['id']}/export",
            headers=headers,
            json={"output_format": "pdf", "revision": item["revision"]},
        )
        assert posted.status_code == 201, posted.text
        payload = posted.json()["export"]
        assert payload["revision"] == item["revision"]
        downloaded = client.get(payload["download_url"], headers=headers)
        assert downloaded.status_code == 200
        assert downloaded.content.startswith(b"%PDF")
        invalid = client.post(
            f"/api/v1/quotes/{item['id']}/export",
            headers=headers,
            json={"output_format": "txt", "revision": item["revision"]},
        )
        assert invalid.status_code == 422
        stale = client.post(
            f"/api/v1/quotes/{item['id']}/export",
            headers=headers,
            json={"output_format": "docx", "revision": item["revision"] + 1},
        )
        assert stale.status_code == 409


def test_multiple_pages_for_hundred_structured_lines(quotes):
    _, _, service, item = quotes
    long_lines = [
        {
            "description": f"Serviço técnico {i:03d} com descrição detalhada de instalação",
            "quantity": "1",
            "unit_price": "1.01",
        }
        for i in range(100)
    ]
    updated = service.save_quote(
        {"titulo": "Cem itens", "line_items": long_lines, "revision": item["revision"]}, item["id"]
    )
    output = service.export_quote(item["id"], output_format="pdf", revision=updated["revision"])
    path = service.quote_export_file(item["id"], output["export_id"])
    reader = PdfReader(str(path))
    assert len(reader.pages) >= 2
    all_text = "\n".join(p.extract_text() for p in reader.pages)
    assert "100." in all_text
    assert "101.00" in all_text


def test_current_snapshot_digest_required_even_when_revision_unchanged(quotes):
    _, records, service, item = quotes
    exported = service.export_quote(item["id"], output_format="pdf", revision=item["revision"])
    fields = dict(records.get(item["id"]).fields)
    fields["cliente"] = "Mudança por integração legada"
    # Reproduz um gravador externo antigo que não envia revision.
    records.save_record("quotes", "Orçamento de revisão", fields, record_id=item["id"])
    assert service.preview_quote(item["id"])["revision"] == item["revision"]
    with pytest.raises(WorkflowError, match="revisao"):
        service.quote_export_file(item["id"], exported["export_id"])


def test_export_id_is_restricted_and_missing_record_blocks_download(quotes):
    _, records, service, item = quotes
    exported = service.export_quote(item["id"], output_format="docx", revision=item["revision"])
    with pytest.raises(WorkflowError, match="nao encontrada"):
        service.quote_export_file(item["id"], "../outside")
    assert records.delete(item["id"]) is True
    with pytest.raises(WorkflowError, match="nao encontrado"):
        service.quote_export_file(item["id"], exported["export_id"])
