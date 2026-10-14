"""ML.3.11: verified source bytes, physical PDF pages, tombstones and no migration.

Tests are offline and use only synthetic files under tmp_path.
"""

from __future__ import annotations

import hashlib
import io
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from ai.rag import RAGService
from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.module_access import decide_module_access, parse_module_access
from core.module_access_context import bind_module_access
from core.rag_source_provenance import SourceLedger, SourceReceipt, sha256, trusted_file_bytes
from core.resource_access import Principal, bind_principal
from core.settings import Settings
from core.vector_store import LocalVectorCollection


class DummyEncoder:
    def encode(self, strings, **kwargs):
        return np.asarray([[1.0, 0.0, 0.0, 0.0] for _ in strings], dtype=np.float32)


@contextmanager
def tenant(name):
    p = Principal(name, "user", (("knowledge", ("read", "write")),))
    decision = decide_module_access(
        parse_module_access("execute", selected_modules=("knowledge",)),
        permitted_modules=("knowledge",),
        scope=f"{name}:test",
    )
    with bind_principal(p), bind_module_access(decision):
        yield


@pytest.fixture
def environment(tmp_path):
    from core.circuit_breaker import get_circuit_breaker

    get_circuit_breaker("rag:index").reset()
    get_circuit_breaker("rag:search").reset()
    settings = Settings(
        _env_file=None,
        base_dir=tmp_path,
        data_dir=tmp_path / "data",
        resources_dir=tmp_path / "models",
        logs_dir=tmp_path / "logs",
    )
    settings.agent.explicit_module_access = True
    settings.rag.enable_reranking = False
    settings.decision.enabled = False
    with (
        patch.object(RAGService, "_get_model", lambda self: DummyEncoder()),
        patch("ai.rag.get_decision_client") as factory,
    ):
        factory.return_value.enabled = False
        rag = RAGService(settings=settings)
        records = BusinessRecordService(settings=settings)
        library = DocumentLibraryService(
            settings=settings,
            record_service=records,
            rag_service=rag,
            processor=lambda _name, **kwargs: "Conteúdo sintético com informação inventada.",
        )
        try:
            yield settings, records, library, rag
        finally:
            library.shutdown()
            rag.close()


def make_pdf(*lines: str) -> bytes:
    """Real self-contained PDF pages with selectable text, no downloading."""
    writer = PdfWriter()
    for line in lines:
        page = writer.add_blank_page(width=320, height=250)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        font_ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 12 Tf 18 160 Td ({line}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_trusted_source_receipt_is_tied_to_real_original_bytes(environment, tmp_path):
    config, records, library, rag = environment
    path = tmp_path / "invented.txt"
    data = b"FATO_SINTETICO_REAL_ORIGEM_001"
    path.write_bytes(data)
    with tenant("A"):
        item = library.import_path(path)
        assert item["managed"]
        stored, _ = library.resolve_file(item["id"])
        chunks = rag.collection.get()
        assert len(chunks["ids"]) == 1
        meta = chunks["metadatas"][0]
        assert meta["source_record_id"] == item["id"]
        assert meta["source_file_sha256"] == sha256(data)
        assert meta["source_revision"] == 1
        assert meta["source_file_verified"] is True
        assert meta["page_verified"] is False
        assert meta["provenance_mode"] == "managed"
        assert meta["source_page"] is None
        assert "página" not in str(rag.search_context("informação inventada"))
        assert stored.read_bytes() == data


def test_modifying_original_file_invalidates_all_derived_vectors(environment, tmp_path):
    config, records, library, rag = environment
    path = tmp_path / "sample.txt"
    path.write_bytes(b"ORIGINAL_BYTES")
    with tenant("A"):
        item = library.import_path(path)
        stored, _ = library.resolve_file(item["id"])
        assert rag.search_context("sintético")
        stored.write_bytes(b"CHANGED_SOURCE_BYTES")
        assert rag.search_context("sintético") == []
        assert rag.document_summaries() == []


def test_source_reindex_increments_revision_and_invalidates_old_receipts(environment, tmp_path):
    config, records, library, rag = environment
    path = tmp_path / "revision.txt"
    path.write_bytes(b"REVISION_ONE")
    with tenant("A"):
        item = library.import_path(path)
        first = rag.collection.get()["metadatas"][0]
        path.write_bytes(b"REVISION_TWO")
        second_item = library.import_path(path)
        second = rag.collection.get()["metadatas"][0]
        assert item["id"] == second_item["id"]
        assert first["source_file_sha256"] != second["source_file_sha256"]
        assert second["source_revision"] == first["source_revision"] + 1
        assert rag.search_context("sintético")
        assert not SourceLedger(config.data_dir).valid_passage(
            rag.collection.get()["ids"][0],
            rag.collection.get()["documents"][0],
            first,
        )


def test_delete_sets_permanent_tombstone_even_if_vectors_are_reintroduced(environment, tmp_path):
    config, records, library, rag = environment
    path = tmp_path / "delete.txt"
    path.write_bytes(b"REVOCATION_TEST")
    with tenant("A"):
        item = library.import_path(path)
        original = rag.collection.get()
        record = records.get(item["id"])
        assert library.delete(item["id"])
        ledger = SourceLedger(config.data_dir)
        assert ledger.source_is_revoked(item["id"])
        assert rag.search_context("sintético") == []
        # Even if old vector rows reappear after cache restore they are not trusted.
        rag.collection.add(
            ids=original["ids"],
            embeddings=[[1, 0, 0, 0]],
            documents=original["documents"],
            metadatas=original["metadatas"],
        )
        rag._bm25_dirty = True
        assert rag.search_context("sintético") == []
        assert rag.list_documents() == "Documentos indexados (0):\n"
        with pytest.raises(PermissionError):
            ledger.enroll(item["id"], "delete.txt", record.fields["arquivo_local"])


def test_revoke_pending_before_enroll_blocks_stale_worker(tmp_path):
    root = tmp_path / "data" / "documents" / "files"
    root.mkdir(parents=True)
    (root / "doc.txt").write_bytes(b"pending")
    with tenant("A"):
        ledger = SourceLedger(tmp_path / "data")
        ledger.revoke("pending-id")
        with pytest.raises(PermissionError, match="revogado"):
            ledger.enroll("pending-id", "doc.txt", "doc.txt")


def test_cross_account_document_catalog_is_scoped_and_deletion_denied(environment, tmp_path):
    config, records, library, rag = environment
    src = tmp_path / "duplicate.txt"
    src.write_bytes(b"FIRST_TENANT_ONLY")
    with tenant("A"):
        one = library.import_path(src)
        source_a, _ = library.resolve_file(one["id"])
        assert len(library.list_documents()) == 1
    src.write_bytes(b"SECOND_TENANT_ONLY")
    with tenant("B"):
        two = library.import_path(src)
        assert two["id"] != one["id"]
        assert len(library.list_documents()) == 1
        assert library.list_documents()[0]["id"] == two["id"]
        with pytest.raises(DocumentLibraryError):
            library.resolve_file(one["id"])
        with pytest.raises(DocumentLibraryError):
            library.delete(one["id"])
        assert library.referenced_files("duplicate") == []
    with tenant("A"):
        assert source_a.is_file()
        assert library.list_documents()[0]["id"] == one["id"]
        assert len(rag.document_summaries()) == 1


def test_plain_rag_metadata_cannot_fake_managed_provenance(environment):
    config, records, library, rag = environment
    with tenant("A"):
        assert (
            rag.index_document(
                "Unverified raw text content",
                "fake.pdf",
                {
                    "provenance_mode": "managed",
                    "source_page": 55,
                    "page_verified": True,
                    "source_file_verified": True,
                    "source_file_sha256": "f" * 64,
                    "source_record_id": "fake",
                    "stored_filename": "fake.pdf",
                    "source_revision": 200,
                },
            )
            == 1
        )
        meta = rag.collection.get()["metadatas"][0]
        assert meta["page_verified"] is False
        assert meta["source_file_verified"] is False
        assert meta.get("provenance_mode") != "managed"
        assert "página 55" not in str(rag.search_context("raw"))


def test_pdf_page_numbers_are_derived_from_real_pdf_bytes(environment, tmp_path):
    config, records, library, rag = environment
    doc = tmp_path / "pages.pdf"
    doc.write_bytes(
        make_pdf(
            "ONLY_ON_FIRST_PHYSICAL_PAGE",
            "ONLY_ON_SECOND_PHYSICAL_PAGE",
        )
    )
    with tenant("A"):
        item = library.import_path(doc)
        retrieved = rag.collection.get()
        meta = retrieved["metadatas"]
        assert len(meta) == 2
        assert [m["source_page"] for m in meta] == [1, 2]
        assert all(m["page_verified"] is True for m in meta)
        assert all(m["page_text_sha256"] for m in meta)
        found = rag.search_context("SECOND_PHYSICAL_PAGE")
        assert any("página 2" in s for s in found)
        assert all("página 0" not in s for s in found)


def test_pdf_with_no_selectable_page_text_never_claims_page(environment, tmp_path):
    config, records, library, rag = environment
    writer = PdfWriter()
    writer.add_blank_page(width=240, height=300)
    data = io.BytesIO()
    writer.write(data)
    source = tmp_path / "blank.pdf"
    source.write_bytes(data.getvalue())
    with tenant("A"):
        library.import_path(source)
        metadata = rag.collection.get()["metadatas"]
        assert metadata and all(m["page_verified"] is False for m in metadata)
        assert all(m["source_file_verified"] is True for m in metadata)


def test_symlink_and_traversal_never_grant_trusted_file_receipt(tmp_path):
    folder = tmp_path / "documents" / "files"
    folder.mkdir(parents=True)
    (folder / "okay.txt").write_bytes(b"allowed")
    assert trusted_file_bytes(folder, "okay.txt") == b"allowed"
    for bad in ("../okay.txt", "/abs.txt", "..", ""):
        with pytest.raises(ValueError):
            trusted_file_bytes(folder, bad)
    outside = tmp_path / "other.txt"
    outside.write_bytes(b"secret")
    link = folder / "link.txt"
    try:
        link.symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Creating symbolic links is unsupported for this test account")
    with pytest.raises(ValueError):
        trusted_file_bytes(folder, "link.txt")


def test_read_only_inventory_preserves_legacy_without_auto_attribution(tmp_path):
    db_path = tmp_path / "legacy.sqlite3"
    db = LocalVectorCollection(db_path)
    db.add(
        ids=["old"],
        embeddings=[[1, 0, 0, 0]],
        documents=["INVENTED_LEGACY"],
        metadatas=[{"nome_doc": "before"}],
    )
    before = db_path.read_bytes()
    with tenant("A"):
        ledger = SourceLedger(tmp_path / "newdata")
        info = ledger.legacy_inventory(db_path)
        assert info == {
            "present": True,
            "chunks": 1,
            "unattributed": 1,
            "auto_migrated": False,
        }
        assert ledger.legacy_inventory(tmp_path / "missing.sqlite3")["present"] is False
    assert db_path.read_bytes() == before
    assert not (tmp_path / "missing.sqlite3").exists()


def test_unverified_raw_text_cannot_overwrite_a_managed_source(environment, tmp_path):
    _config, _records, library, rag = environment
    src = tmp_path / "owned.txt"
    src.write_text("TRUSTED_SOURCE_BYTES", encoding="utf-8")
    with tenant("A"):
        library.import_path(src)
        original = rag.collection.get()
        with pytest.raises(PermissionError, match="fonte gerenciada"):
            rag.index_document(
                "untrusted replacement text",
                "owned.txt",
                metadata={"owner_id": "A", "source_file_verified": True},
            )
        assert rag.collection.get() == original


def test_processor_cannot_change_source_during_extraction(environment, tmp_path):
    _config, records, library, rag = environment
    src = tmp_path / "changing.txt"
    src.write_bytes(b"synthetic-original-file-contents")

    def changed_while_processing(path, **_kwargs):
        Path(path).write_bytes(b"synthetic-modified-by-processor")
        return "outdated content that cannot be linked to current file bytes"

    library._processor = changed_while_processing
    with tenant("A"), pytest.raises(DocumentLibraryError, match="modificado durante"):
        library.import_path(src)
    with tenant("A"):
        assert rag.collection.count() == 0
        assert rag.document_summaries() == []


def test_benchmark_cli_default_is_inert_restricts_paths_and_no_overwrite(tmp_path, monkeypatch):
    from scripts import benchmark_ml311_provenance as benchmark

    monkeypatch.setattr(benchmark, "ROOT", tmp_path)
    assert benchmark.main([]) == 0
    with pytest.raises(PermissionError):
        benchmark.main(["--run", "--output", "C:/outside.json"])
    folder = tmp_path / ".tmp/ml311"
    folder.mkdir(parents=True)
    output = folder / "previous.json"
    output.write_text("old", encoding="utf-8")
    with pytest.raises(SystemExit):
        benchmark.main(["--run", "--output", ".tmp/ml311/previous.json"])
    assert output.read_text(encoding="utf-8") == "old"
