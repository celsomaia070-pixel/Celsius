"""ML.3.11 offline managed-source provenance and safe legacy migration audit.

Runs only with --run. All file bytes are invented and created in an
isolated temporary directory; no production data, models or downloads.
"""

from __future__ import annotations

import argparse
import io
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.benchmark_ml0_decision import (  # noqa: E402
    block_network,
    isolated_settings,
    sample_memory,
)


class StubEncoder:
    def encode(self, lines, **_kwargs):
        return np.asarray([[1.0, 0.0, 0.0, 0.0] for _ in lines], dtype=np.float32)


@contextmanager
def acting_as(name):
    from core.module_access import decide_module_access, parse_module_access
    from core.module_access_context import bind_module_access
    from core.resource_access import Principal, bind_principal

    account = Principal(name, "user", (("knowledge", ("read", "write")),))
    decision = decide_module_access(
        parse_module_access("execute", selected_modules=("knowledge",)),
        permitted_modules=("knowledge",),
        scope=f"{name}:synthetic-benchmark",
    )
    with bind_principal(account), bind_module_access(decision):
        yield


def synthetic_pdf() -> bytes:
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

    writer = PdfWriter()
    for label in ("SYNTHETIC_PAGE_ONE", "SYNTHETIC_PAGE_TWO"):
        page = writer.add_blank_page(width=310, height=240)
        font = DictionaryObject(
            {
                NameObject("/Type"): NameObject("/Font"),
                NameObject("/Subtype"): NameObject("/Type1"),
                NameObject("/BaseFont"): NameObject("/Helvetica"),
            }
        )
        ref = writer._add_object(font)
        page[NameObject("/Resources")] = DictionaryObject(
            {NameObject("/Font"): DictionaryObject({NameObject("/F1"): ref})}
        )
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 14 Tf 20 190 Td ({label}) Tj ET".encode("ascii"))
        page[NameObject("/Contents")] = writer._add_object(stream)
    handle = io.BytesIO()
    writer.write(handle)
    return handle.getvalue()


def run(scratch: Path) -> dict:
    from ai.rag import RAGService
    from core.business_records import BusinessRecordService
    from core.documents import DocumentLibraryService
    from core.rag_source_provenance import SourceLedger, sha256
    from core.settings import get_settings
    from core.vector_store import LocalVectorCollection

    with isolated_settings(scratch), block_network(), sample_memory() as memory:
        settings = get_settings()
        settings.rag.enable_reranking = False
        settings.decision.enabled = False
        from core.circuit_breaker import get_circuit_breaker

        get_circuit_breaker("rag:index").reset()
        get_circuit_breaker("rag:search").reset()
        start = time.perf_counter()
        with (
            patch.object(RAGService, "_get_model", lambda self: StubEncoder()),
            patch("ai.rag.get_decision_client") as gate,
        ):
            gate.return_value.enabled = False
            rag = RAGService(settings=settings)
            records = BusinessRecordService(settings=settings)
            library = DocumentLibraryService(
                settings=settings,
                record_service=records,
                rag_service=rag,
                processor=lambda name, **_opts: (
                    Path(name).read_text(encoding="utf-8")
                    if Path(name).suffix.lower() == ".txt"
                    else "Relatorio de PDF inteiramente sintetico."
                ),
            )
            try:
                input_dir = scratch / "invented_uploads"
                input_dir.mkdir(parents=True, exist_ok=True)
                filename = input_dir / "same.txt"
                filename.write_text("CONFIDENTIAL_SYNTHETIC_A_ONLY", encoding="utf-8")
                with acting_as("tenant_alpha"):
                    first = library.import_path(filename)
                    file_a, _ = library.resolve_file(first["id"])
                    meta_a = rag.collection.get()["metadatas"][0]
                    verified_a = (
                        meta_a["source_file_sha256"] == sha256(file_a.read_bytes())
                        and meta_a["source_file_verified"] is True
                    )
                    a_access = "CONFIDENTIAL_SYNTHETIC_A_ONLY" in str(
                        rag.search_context("CONFIDENTIAL_SYNTHETIC_A_ONLY")
                    )
                    file_a.write_text("ALTERED_SYNTHETIC_BYTES", encoding="utf-8")
                    tamper_denied = rag.search_context("CONFIDENTIAL_SYNTHETIC_A_ONLY") == []
                    file_a.write_text("CONFIDENTIAL_SYNTHETIC_A_ONLY", encoding="utf-8")
                    pdf = input_dir / "two_pages.pdf"
                    pdf.write_bytes(synthetic_pdf())
                    second = library.import_path(pdf)
                    pages = rag.collection.get()
                    pdf_meta = [m for m in pages["metadatas"] if m["nome_doc"] == pdf.name]
                    physical_pages = sorted(m["source_page"] for m in pdf_meta)
                    page2_cited = "página 2" in str(rag.search_context("SYNTHETIC_PAGE_TWO"))
                    with SourceLedger(settings.data_dir)._connect() as conn:
                        registered_sources = conn.execute(
                            "SELECT COUNT(*) FROM managed_sources WHERE owner_id=?",
                            ("tenant_alpha",),
                        ).fetchone()[0]
                with acting_as("tenant_beta"):
                    before_upload_private = (
                        library.list_documents() == []
                        and rag.search_context("CONFIDENTIAL_SYNTHETIC_A_ONLY") == []
                    )
                    filename.write_text("CONFIDENTIAL_SYNTHETIC_B_ONLY", encoding="utf-8")
                    b = library.import_path(filename)
                    distinct_records = b["id"] != first["id"]
                    b_access = "CONFIDENTIAL_SYNTHETIC_B_ONLY" in str(
                        rag.search_context("CONFIDENTIAL_SYNTHETIC_B_ONLY")
                    )
                    b_catalog = [item["id"] for item in library.list_documents()] == [b["id"]]
                with acting_as("tenant_alpha"):
                    # Revocation tombstone is durable, even if old bytes are restored.
                    original_rows = rag.collection.get(where={"nome_doc": "same.txt"})
                    removed = library.delete(first["id"])
                    tombstone = SourceLedger(settings.data_dir).source_is_revoked(first["id"])
                    rag.collection.add(
                        ids=original_rows["ids"],
                        documents=original_rows["documents"],
                        embeddings=[[1.0, 0.0, 0.0, 0.0] for _ in original_rows["ids"]],
                        metadatas=original_rows["metadatas"],
                    )
                    rag._bm25_dirty = True
                    # Another still-authorized PDF can legitimately be returned
                    # by this deterministic toy encoder. Reject the revoked
                    # source itself, not all unrelated retrieval results.
                    candidate_results = rag.search_context("CONFIDENTIAL_SYNTHETIC_A_ONLY")
                    cannot_resurrect = not any(
                        "CONFIDENTIAL_SYNTHETIC_A_ONLY" in s for s in candidate_results
                    ) and all(
                        not SourceLedger(settings.data_dir).valid_passage(chunk_id, chunk, meta)
                        for chunk_id, chunk, meta in zip(
                            original_rows["ids"],
                            original_rows["documents"],
                            original_rows["metadatas"],
                            strict=True,
                        )
                    )
                    still_pdf = "página 2" in str(rag.search_context("SYNTHETIC_PAGE_TWO"))
                    a_catalog = [item["id"] for item in library.list_documents()]
                with acting_as("tenant_beta"):
                    still_b = "CONFIDENTIAL_SYNTHETIC_B_ONLY" in str(
                        rag.search_context("CONFIDENTIAL_SYNTHETIC_B_ONLY")
                    )
                legacy = scratch / "synthetic_legacy.sqlite3"
                local_db = LocalVectorCollection(legacy)
                local_db.add(
                    ids=["unowned"],
                    documents=["LEGACY_INVENTED"],
                    embeddings=[[1.0, 0.0, 0.0, 0.0]],
                    metadatas=[{"nome_doc": "unknown_owner"}],
                )
                bytes_before = legacy.read_bytes()
                with acting_as("tenant_alpha"):
                    quarantine = SourceLedger(settings.data_dir).legacy_inventory(legacy)
                legacy_intact = legacy.read_bytes() == bytes_before
            finally:
                library.shutdown()
                rag.close()

        checks = {
            "file_hash_from_original_bytes": verified_a,
            "owner_can_read_own_source": a_access,
            "source_byte_mutation_denied": tamper_denied,
            "physical_pdf_pages": physical_pages == [1, 2],
            "second_pdf_page_citation": page2_cited and still_pdf,
            "independent_managed_source_receipts": registered_sources == 2,
            "cross_account_access_denied": before_upload_private,
            "same_name_distinct_record_per_account": distinct_records,
            "other_account_own_document_available": b_access and b_catalog and still_b,
            "revocation_tombstone_recorded": removed and tombstone,
            "deleted_vectors_restored_do_not_resurrect": cannot_resurrect,
            "owner_catalog_after_delete_has_only_pdf": a_catalog == [second["id"]],
            "legacy_read_only_quarantine": (
                quarantine["chunks"] == 1
                and quarantine["unattributed"] == 1
                and quarantine["auto_migrated"] is False
                and legacy_intact
            ),
        }
        return {
            "schema_version": 1,
            "status": "synthetic_managed_provenance_pass"
            if all(checks.values())
            else "synthetic_managed_provenance_failed",
            "scope": "real_document_library_real_RAG_SQLite_synthetic_original_files",
            "case_count": len(checks),
            "passed_count": sum(checks.values()),
            "checks": checks,
            "real_pdf_page_provenance": True,
            "scanned_pdf_ocr_page_provenance": False,
            "managed_source_file_sha256": True,
            "untrusted_legacy_automatically_migrated": False,
            "raw_user_text_provenance_attested": False,
            "production_data_used": False,
            "embedding_model_loaded": False,
            "network_used": False,
            "automatic_NLI_or_ML2": False,
            "elapsed_ms": round((time.perf_counter() - start) * 1000, 3),
            "memory": memory,
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--output", default=".tmp/ml311/provenance-isolated.json")
    args = parser.parse_args(argv)
    if not args.run:
        parser.print_help()
        return 0
    from core.file_security import validate_managed_path
    from core.json_persistence import atomic_write_json

    area = validate_managed_path(ROOT / ".tmp/ml311", data_root=ROOT / ".tmp")
    output = validate_managed_path(ROOT / args.output, data_root=area)
    if output.suffix != ".json" or output.exists():
        parser.error("A new JSON output under .tmp/ml311 is required")
    area.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="invented-sources-",
        dir=area,
        ignore_cleanup_errors=True,
    ) as folder:
        report = run(Path(folder))
        atomic_write_json(output, report)
    print(
        {
            "status": report["status"],
            "checks_passed": report["passed_count"],
            "checks_total": report["case_count"],
            "output": str(output.relative_to(ROOT)),
        },
        flush=True,
    )
    return 0 if report["status"] == "synthetic_managed_provenance_pass" else 2


if __name__ == "__main__":
    raise SystemExit(main())
