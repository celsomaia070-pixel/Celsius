"""Non-destructive visibility of unconfirmed document jobs across server instances."""

import threading

from core.business_records import BusinessRecordService
from core.documents import DocumentLibraryService
from core.settings import Settings


class SyntheticRAG:
    def __init__(self):
        self.indexed = []

    def document_summaries(self):
        return []

    def index_document(self, text, name, _metadata=None):
        self.indexed.append((name, text))
        return 1


def test_live_job_is_confirmed_locally_but_unconfirmed_in_second_instance(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    entered, release = threading.Event(), threading.Event()
    rag = SyntheticRAG()

    def waiting_processor(path, **_kwargs):
        entered.set()
        assert release.wait(10), "synthetic extraction did not receive release"
        return "EXTRACAO TOTALMENTE FICTICIA E AUTORIZADA"

    primary = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
        processor=waiting_processor,
    )
    secondary = None
    try:
        job, doc = primary.submit_upload(
            "teste_de_recuperacao.txt", b"CONTEUDO FICTICIO PARA RECUPERACAO"
        )
        assert entered.wait(5), "synthetic extraction did not start"
        active = next(item for item in primary.list_documents() if item["id"] == doc["id"])
        assert active["status"] == "Processando"
        assert active["processing"]["id"] == job["id"]
        assert active["processing_unconfirmed"] is False

        secondary = DocumentLibraryService(
            settings=cfg,
            record_service=BusinessRecordService(settings=cfg),
            rag_service=rag,
            processor=lambda *_a, **_kw: (_ for _ in ()).throw(
                AssertionError("a second instance must not retry the job on read")
            ),
        )
        observer = next(item for item in secondary.list_documents() if item["id"] == doc["id"])
        assert observer["status"] == "Processando"
        assert observer["processing"] is None
        assert observer["processing_unconfirmed"] is True
        assert observer["file_available"] is True
        assert primary.resolve_file(doc["id"])[0].read_bytes() == (
            b"CONTEUDO FICTICIO PARA RECUPERACAO"
        )
        assert primary.record_service.get(doc["id"]).fields["status"] == "Processando"
        assert secondary._jobs == {}
        assert rag.indexed == []

        release.set()
        primary._executor.submit(lambda: None).result(timeout=10)
        recovered_view = next(
            item for item in secondary.list_documents() if item["id"] == doc["id"]
        )
        assert recovered_view["status"] == "Indexado"
        assert recovered_view["processing_unconfirmed"] is False
        assert len(rag.indexed) == 1
    finally:
        release.set()
        primary._executor.shutdown(wait=True)
        primary.shutdown()
        if secondary is not None:
            secondary.shutdown()


def test_pending_record_without_in_memory_job_is_flagged_not_mutated(tmp_path):
    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    rag = SyntheticRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
    )
    try:
        record = service._create_pending_record(
            "ficcao.txt", b"TEXTO FICTICIO PARA AVALIACAO DA INTERRUPCAO"
        )
        item = next(item for item in service.list_documents() if item["id"] == record.id)
        assert item["status"] == "Processando"
        assert item["processing"] is None
        assert item["processing_unconfirmed"] is True
        assert service.record_service.get(record.id).fields["status"] == "Processando"
        assert rag.indexed == []
    finally:
        service.shutdown()


def test_unconfirmed_document_metadata_is_not_visible_to_another_account(tmp_path):
    from core.resource_access import Principal, bind_principal

    cfg = Settings(_env_file=None, base_dir=tmp_path, data_dir=tmp_path / "data")
    rag = SyntheticRAG()
    service = DocumentLibraryService(
        settings=cfg,
        record_service=BusinessRecordService(settings=cfg),
        rag_service=rag,
    )
    try:
        with bind_principal(Principal("alpha", "admin", (("knowledge", ("read", "write")),))):
            record = service._create_pending_record(
                "privado.txt", b"FONTE FICTICIA PRIVADA PARA TESTAR ISOLAMENTO"
            )
            own = service.list_documents()
            assert len(own) == 1
            assert own[0]["id"] == record.id
            assert own[0]["processing_unconfirmed"] is True

        with bind_principal(Principal("beta", "user", (("knowledge", ("read", "write")),))):
            assert service.list_documents() == []
    finally:
        service.shutdown()
