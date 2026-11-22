"""Late work for an older upload must never overwrite the current document source."""

import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryError, DocumentLibraryService
from core.modules import MODULE_KNOWLEDGE
from core.resource_access import Principal, bind_principal
from core.settings import Settings


@pytest.fixture
def replacement(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    cfg.features.memory = False
    old_index, release_old = threading.Event(), threading.Event()
    new_extract, release_new = threading.Event(), threading.Event()
    extracted = []

    def processor(path, **_kwargs):
        text = Path(path).read_text(encoding="utf-8")
        extracted.append(text)
        if "NOVO" in text:
            new_extract.set()
            assert release_new.wait(30)
        return text

    class SyntheticRAG:
        fail_old = False

        def index_document(self, text, *_args):
            if "ANTIGO" in text:
                old_index.set()
                assert release_old.wait(30)
                if self.fail_old:
                    raise ValueError("FALHA FICTICIA DA VERSAO ANTERIOR")
            return 1

        def document_summaries(self):
            return []

        def remove_document(self, _name):
            return "removido"

    rag = SyntheticRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        processor=processor,
        rag_service=rag,
    )
    try:
        yield service, rag, old_index, release_old, new_extract, release_new, extracted
    finally:
        release_old.set()
        release_new.set()
        service._executor.shutdown(wait=True)
        service.shutdown()


def terminal(service, job_id):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        job = service.get_job(job_id)
        if job["status"] in service.TERMINAL_JOB_STATUSES:
            return job
        time.sleep(0.01)
    pytest.fail("Synthetic replacement job did not finish")


def test_late_result_cannot_restore_old_source_or_hide_replacement(replacement):
    service, _, old_index, release_old, _, release_new, _ = replacement
    old, original = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    new, uploaded = service.submit_upload(
        "contrato.txt", b"CONTEUDO FICTICIO NOVO", title="Contrato novo"
    )
    assert original["id"] == uploaded["id"]
    expected_file = service.record_service.get(uploaded["id"]).fields["arquivo_local"]
    release_old.set()
    old_terminal = terminal(service, old["id"])
    record = service.record_service.get(uploaded["id"])
    print(
        json.dumps(
            {
                "old_job": old_terminal["status"],
                "current_source_preserved": record.fields["arquivo_local"] == expected_file,
                "current_file_exists": (
                    service.storage_dir / record.fields["arquivo_local"]
                ).is_file(),
            }
        )
    )
    assert old_terminal["status"] == "superseded"
    assert record.fields["arquivo_local"] == expected_file
    assert record.fields["status"] == "Processando"
    assert service.resolve_file(uploaded["id"])[0].read_bytes() == b"CONTEUDO FICTICIO NOVO"
    release_new.set()
    assert terminal(service, new["id"])["status"] == "completed"
    assert service.list_documents()[0]["title"] == "Contrato novo"


def test_late_failure_cannot_mark_new_version_for_review(replacement):
    service, rag, old_index, release_old, new_extract, release_new, _ = replacement
    rag.fail_old = True
    old, _ = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    new, uploaded = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO NOVO")
    release_old.set()
    old_terminal = terminal(service, old["id"])
    assert new_extract.wait(5)
    assert service.record_service.get(uploaded["id"]).fields["status"] == "Processando"
    assert old_terminal["status"] == "superseded"
    release_new.set()
    assert terminal(service, new["id"])["status"] == "completed"


def test_queued_replaced_source_is_skipped_instead_of_indexing_latest_twice(replacement):
    service, _, old_index, release_old, _, release_new, extracted = replacement
    blocker, _ = service.submit_upload("bloqueador.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    middle, _ = service.submit_upload("contrato.txt", b"VERSAO FICTICIA INTERMEDIARIA")
    latest, _ = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO NOVO")
    release_old.set()
    release_new.set()
    terminal(service, blocker["id"])
    assert terminal(service, middle["id"])["status"] == "superseded"
    assert terminal(service, latest["id"])["status"] == "completed"
    assert extracted.count("CONTEUDO FICTICIO NOVO") == 1
    assert "VERSAO FICTICIA INTERMEDIARIA" not in extracted


def test_metadata_edited_during_index_is_preserved(replacement):
    service, _, old_index, release_old, _, _, _ = replacement
    job, document = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    record = service.record_service.get(document["id"])
    fields = dict(record.fields)
    fields["categoria"] = "Setor atualizado"
    fields["titulo"] = "Titulo atualizado"
    service.record_service.save_record(
        MODULE_KNOWLEDGE, "Titulo atualizado", fields, record_id=record.id
    )
    release_old.set()
    assert terminal(service, job["id"])["status"] == "completed"
    refreshed = service.record_service.get(record.id)
    assert refreshed.title == "Titulo atualizado"
    assert refreshed.fields["categoria"] == "Setor atualizado"


def test_sync_import_cannot_restore_replaced_file(replacement, tmp_path):
    service, _, old_index, release_old, _, release_new, _ = replacement
    path = tmp_path / "contrato.txt"
    path.write_bytes(b"CONTEUDO FICTICIO ANTIGO")
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(service.import_path, path)
        try:
            assert old_index.wait(15)
            new, document = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO NOVO")
            release_old.set()
            with pytest.raises(DocumentLibraryError, match="substitu"):
                future.result(timeout=5)
            assert service.resolve_file(document["id"])[0].read_bytes() == b"CONTEUDO FICTICIO NOVO"
            release_new.set()
            assert terminal(service, new["id"])["status"] == "completed"
        finally:
            release_old.set()
            release_new.set()


def test_same_filename_in_other_account_does_not_supersede(replacement):
    service, _, old_index, release_old, _, release_new, _ = replacement
    with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
        first, alpha_document = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    with bind_principal(Principal("beta", "user", (("knowledge", ("read", "write")),))):
        second, beta_document = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO NOVO")
    assert alpha_document["id"] != beta_document["id"]
    release_old.set()
    release_new.set()
    with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
        assert terminal(service, first["id"])["status"] == "completed"
        assert (
            service.resolve_file(alpha_document["id"])[0].read_bytes()
            == b"CONTEUDO FICTICIO ANTIGO"
        )
    with bind_principal(Principal("beta", "user", (("knowledge", ("read", "write")),))):
        assert terminal(service, second["id"])["status"] == "completed"
        assert (
            service.resolve_file(beta_document["id"])[0].read_bytes() == b"CONTEUDO FICTICIO NOVO"
        )


def test_deletion_before_final_result_does_not_resurrect_record(replacement):
    service, _, old_index, release_old, _, _, _ = replacement
    job, document = service.submit_upload("contrato.txt", b"CONTEUDO FICTICIO ANTIGO")
    assert old_index.wait(15)
    assert service.delete(document["id"])
    release_old.set()
    assert terminal(service, job["id"])["status"] == "failed"
    assert service.record_service.get(document["id"]) is None
    assert service.list_documents() == []
