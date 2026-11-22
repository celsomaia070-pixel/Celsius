"""Local document library shared by the web UI, desktop tools and RAG."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic
from typing import Any

from core.business_records import BusinessRecord, BusinessRecordService, get_business_record_service
from core.file_security import restrict_private_file
from core.file_validation import UnsafeFileContentError, validate_file_content
from core.module_tool_access import protect_service, protect_source
from core.modules import MODULE_KNOWLEDGE
from core.operation_control import OperationCancelled, bind_control, check_control
from core.rag_source_provenance import SourceLedger, sha256, trusted_file_bytes
from core.resource_access import current_principal, owns
from core.settings import get_settings


class DocumentLibraryError(ValueError):
    """Raised when a document cannot be accepted or managed safely."""


class DocumentJobStartedError(DocumentLibraryError):
    """Index persistence has started and cannot be interrupted safely."""


class DocumentReplacedError(DocumentLibraryError):
    """Work refers to a source file replaced by a newer library upload."""


@dataclass
class DocumentJob:
    id: str
    document_id: str
    status: str = "queued"
    error: str = ""
    owner_id: str = "local"
    phase: str = "queued"
    revision: int = 0
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    started_at: str = ""
    finished_at: str = ""
    _queued_clock: float = field(default_factory=monotonic, init=False, repr=False)
    _started_clock: float | None = field(default=None, init=False, repr=False)
    _finished_clock: float | None = field(default=None, init=False, repr=False)
    _source_filename: str = field(default="", init=False, repr=False)
    _cancel_event: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    _committing: bool = field(default=False, init=False, repr=False)

    def public_dict(self) -> dict[str, Any]:
        observed = self._finished_clock if self._finished_clock is not None else monotonic()
        started = self._started_clock if self._started_clock is not None else observed
        return {
            "id": self.id,
            "document_id": self.document_id,
            "status": self.status,
            "error": self.error,
            "owner_id": self.owner_id,
            "phase": self.phase,
            "revision": self.revision,
            "can_cancel": self.status == "queued",
            "can_interrupt": self.status == "processing" and not self._committing,
            "created_at": self.created_at,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "timings": {
                "queue_ms": round(max(0, started - self._queued_clock) * 1000, 3),
                "processing_ms": round(max(0, observed - started) * 1000, 3),
                "total_ms": round(max(0, observed - self._queued_clock) * 1000, 3),
            },
        }


@protect_service("knowledge")
class DocumentLibraryService:
    """Persist source files and coordinate extraction plus local RAG indexing."""

    TERMINAL_JOB_STATUSES = {"completed", "failed", "cancelled", "superseded"}

    def __init__(
        self,
        *,
        settings=None,
        record_service: BusinessRecordService | None = None,
        rag_service=None,
        event_hub=None,
        processor: Callable | None = None,
        durable_reindex_ownership: bool = False,
    ):
        self.settings = settings or get_settings()
        self.record_service = record_service or (
            get_business_record_service()
            if self.settings is get_settings()
            else BusinessRecordService(settings=self.settings)
        )
        self._rag_service = rag_service
        self.event_hub = event_hub
        self._processor = processor
        self.storage_dir = (Path(self.settings.data_dir) / "documents" / "files").resolve()
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self.allowed_extensions = {extension.lower() for extension in self.settings.doc_extensions}
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="CelsiusDocuments")
        self._jobs: dict[str, DocumentJob] = {}
        self._latest_jobs: dict[str, str] = {}
        # Opt-in gate for synthetic W19.2 evaluation; normal installs are unchanged.
        self._durable_reindex_ownership = durable_reindex_ownership
        self._durable_claims: dict[str, Any] = {}
        self._durable_name_claims: dict[str, Any] = {}
        self._lock = threading.RLock()
        self._lifecycle_lock = threading.Lock()
        self._closed = False

    @property
    def rag_service(self):
        if self._rag_service is None:
            from ai.rag import RAGService, get_rag_service

            self._rag_service = (
                get_rag_service()
                if self.settings is get_settings()
                else RAGService(settings=self.settings)
            )
        return self._rag_service

    def max_bytes_for(self, filename: str) -> int:
        suffix = Path(filename).suffix.lower()
        limit_mb = (
            self.settings.file.max_pdf_size_mb
            if suffix == ".pdf"
            else self.settings.max_file_size_mb
        )
        return max(1, int(limit_mb)) * 1024 * 1024

    def _validate_upload(self, filename: str, content: bytes) -> tuple[str, str]:
        clean_name = Path(filename or "").name.strip()
        if not clean_name or clean_name in {".", ".."}:
            raise DocumentLibraryError("Nome de arquivo invalido.")
        suffix = Path(clean_name).suffix.lower()
        if suffix not in self.allowed_extensions:
            raise DocumentLibraryError(f"Formato '{suffix or 'sem extensao'}' nao suportado.")
        if not content:
            raise DocumentLibraryError("O arquivo enviado esta vazio.")
        if len(content) > self.max_bytes_for(clean_name):
            limit = self.max_bytes_for(clean_name) // (1024 * 1024)
            raise DocumentLibraryError(f"O arquivo excede o limite local de {limit} MB.")
        try:
            validate_file_content(clean_name, content)
        except UnsafeFileContentError as exc:
            raise DocumentLibraryError(str(exc)) from exc
        return clean_name, suffix

    def _create_pending_record(
        self,
        filename: str,
        content: bytes,
        *,
        title: str = "",
        document_type: str = "Outro",
        category: str = "",
        origin: str = "",
        responsible: str = "",
    ) -> BusinessRecord:
        clean_name, suffix = self._validate_upload(filename, content)
        stored_path = (self.storage_dir / f"{uuid.uuid4().hex}{suffix}").resolve()
        if stored_path.parent != self.storage_dir:
            raise DocumentLibraryError("Destino do documento invalido.")
        temporary_path = stored_path.with_suffix(f"{stored_path.suffix}.tmp")
        temporary_path.write_bytes(content)
        os.replace(temporary_path, stored_path)
        restrict_private_file(stored_path)
        fields = {
            "titulo": (title or Path(clean_name).stem).strip(),
            "tipo": document_type.strip() or "Outro",
            "origem": origin.strip(),
            "categoria": category.strip(),
            "responsavel": responsible.strip(),
            "status": "Processando",
            "observacoes": "",
            "nome_arquivo": clean_name,
            "arquivo_local": stored_path.name,
            "owner_id": current_principal().id,
            "tamanho_bytes": str(len(content)),
            "criado_em": datetime.now().isoformat(timespec="minutes"),
        }
        existing = next(
            (
                record
                for record in self.record_service.list_by_module(MODULE_KNOWLEDGE)
                if self._owns_record(record)
                and record.fields.get("nome_arquivo", "").casefold() == clean_name.casefold()
            ),
            None,
        )
        old_path = self._record_path(existing) if existing is not None else None
        try:
            record = self.record_service.save_record(
                MODULE_KNOWLEDGE,
                fields["titulo"],
                fields,
                record_id=existing.id if existing is not None else "",
            )
            try:
                SourceLedger(self.settings.data_dir).enroll(record.id, clean_name, stored_path.name)
            except Exception:
                # Never leave an account-visible record claiming an unenrolled
                # source. Restore an older record if an upload replacement fails.
                if existing is not None:
                    self.record_service.save_record(
                        MODULE_KNOWLEDGE,
                        existing.title,
                        existing.fields,
                        record_id=existing.id,
                    )
                else:
                    self.record_service.delete(record.id)
                raise
            if old_path is not None and old_path != stored_path:
                old_path.unlink(missing_ok=True)
            return record
        except Exception:
            stored_path.unlink(missing_ok=True)
            raise

    def _claim_source(self, document_id: str, digest: str):
        from core.document_job_ownership import (
            DocumentOwnership,
            DocumentOwnershipBusyError,
            DocumentOwnershipReviewRequiredError,
        )

        ownership = DocumentOwnership(self.settings.data_dir, document_id)
        try:
            ownership.claim(owner_id=current_principal().id, source_sha256=digest)
        except (DocumentOwnershipBusyError, DocumentOwnershipReviewRequiredError) as exc:
            raise DocumentLibraryError(
                "Processamento sem posse exclusiva confirmada. "
                "Verifique o trabalho ativo ou solicite revisão da recuperação."
            ) from exc
        return ownership

    def _claim_filename(self, filename: str, digest: str):
        # Same account + case-insensitive source filename share one admission gate.
        principal_id = current_principal().id
        filename_id = hashlib.sha256(f"{principal_id}\0{filename.casefold()}".encode()).hexdigest()
        return self._claim_source(f"filename_{filename_id}", digest)

    def submit_upload(self, filename: str, content: bytes, **metadata) -> tuple[dict, dict]:
        with self._lock:
            if self._closed:
                raise DocumentLibraryError("A biblioteca está encerrando; tente após reiniciar.")
            record = None
            job = None
            source_ownership = None
            name_ownership = None
            try:
                if self._durable_reindex_ownership:
                    clean_filename, _ = self._validate_upload(filename, content)
                    digest = sha256(content)
                    name_ownership = self._claim_filename(clean_filename, digest)
                    previous = next(
                        (
                            item
                            for item in self.record_service.list_by_module(MODULE_KNOWLEDGE)
                            if self._owns_record(item)
                            and item.fields.get("nome_arquivo", "").casefold()
                            == clean_filename.casefold()
                        ),
                        None,
                    )
                    if previous is not None:
                        source_ownership = self._claim_source(previous.id, digest)
                record = self._create_pending_record(filename, content, **metadata)
                if self._durable_reindex_ownership and source_ownership is None:
                    source_ownership = self._claim_source(record.id, sha256(content))
                pending = self._item(record)
                job = DocumentJob(
                    id=uuid.uuid4().hex,
                    document_id=record.id,
                    owner_id=current_principal().id,
                )
                self._jobs[job.id] = job
                job._source_filename = record.fields.get("arquivo_local", "")
                self._latest_jobs[record.id] = job.id
                if source_ownership is not None:
                    self._durable_claims[job.id] = source_ownership
                if name_ownership is not None:
                    self._durable_name_claims[job.id] = name_ownership
                self._executor.submit(copy_context().run, self._run_job, job.id)
            except Exception:
                if job is not None:
                    self._durable_claims.pop(job.id, None)
                    self._durable_name_claims.pop(job.id, None)
                    self._jobs.pop(job.id, None)
                    if self._latest_jobs.get(job.document_id) == job.id:
                        self._latest_jobs.pop(job.document_id, None)
                if record is not None and self._durable_reindex_ownership:
                    self._mark_failed(
                        record.id,
                        "Falha antes do despacho do processamento protegido.",
                        source_filename=record.fields.get("arquivo_local", ""),
                    )
                if source_ownership is not None:
                    source_ownership.release(outcome="failed")
                if name_ownership is not None:
                    name_ownership.release(outcome="failed")
                raise
            self._publish("documents.changed", {"action": "created", "document": pending})
            return job.public_dict(), pending

    def import_path(self, path: Path, **metadata) -> dict:
        path = Path(path).resolve()
        if self._durable_reindex_ownership:
            # Experimental: use the same admission/commit contract as uploads,
            # preserving the synchronous import result for the caller.
            if threading.current_thread().name.startswith("CelsiusDocuments"):
                raise DocumentLibraryError(
                    "Importação protegida não pode aguardar sua própria fila de trabalho."
                )
            job, _pending = self.submit_upload(path.name, path.read_bytes(), **metadata)
            self._executor.submit(lambda: None).result()
            finished = self.get_job(job["id"])
            if finished["status"] != "completed":
                raise DocumentLibraryError(
                    finished.get("error") or "Importação protegida não foi concluída."
                )
            from core.document_job_ownership import DocumentOwnership

            durable = DocumentOwnership(self.settings.data_dir, job["document_id"])._snapshot()
            if durable.get("state") != "completed":
                raise DocumentLibraryError(
                    "Importação concluída sem confirmação do fechamento durável."
                )
            record = self._managed_record(job["document_id"])
            return self._item(record)
        with self._lock:
            record = self._create_pending_record(path.name, path.read_bytes(), **metadata)
        source_filename = record.fields.get("arquivo_local", "")
        try:
            self._process_record(record.id, source_filename=source_filename)
        except Exception as exc:
            self._mark_failed(record.id, str(exc), source_filename=source_filename)
            raise
        refreshed = self.record_service.get(record.id)
        return self._item(refreshed or record)

    def submit_reindex(self, document_id: str) -> dict:
        with self._lock:
            if self._closed:
                raise DocumentLibraryError("A biblioteca está encerrando; tente após reiniciar.")
            record = self._managed_record(document_id)
            path = self._record_path(record)
            if path is None or not path.is_file():
                raise DocumentLibraryError("O arquivo local deste documento nao esta disponivel.")

            ownership = None
            name_ownership = None
            if self._durable_reindex_ownership:
                digest = sha256(trusted_file_bytes(self.storage_dir, path.name))
                name_ownership = self._claim_filename(
                    record.fields.get("nome_arquivo", record.title), digest
                )
                try:
                    ownership = self._claim_source(record.id, digest)
                except Exception:
                    name_ownership.release(outcome="failed")
                    raise

            job = None
            try:
                fields = dict(record.fields)
                fields["status"] = "Processando"
                fields.pop("erro_indexacao", None)
                self.record_service.save_record(
                    MODULE_KNOWLEDGE,
                    record.title,
                    fields,
                    record_id=record.id,
                )
                job = DocumentJob(
                    id=uuid.uuid4().hex,
                    document_id=record.id,
                    owner_id=current_principal().id,
                )
                self._jobs[job.id] = job
                job._source_filename = record.fields.get("arquivo_local", "")
                self._latest_jobs[record.id] = job.id
                if ownership is not None:
                    self._durable_claims[job.id] = ownership
                if name_ownership is not None:
                    self._durable_name_claims[job.id] = name_ownership
                self._executor.submit(copy_context().run, self._run_job, job.id)
            except Exception:
                if job is not None:
                    self._durable_claims.pop(job.id, None)
                    self._durable_name_claims.pop(job.id, None)
                    self._jobs.pop(job.id, None)
                    if self._latest_jobs.get(job.document_id) == job.id:
                        self._latest_jobs.pop(job.document_id, None)
                if ownership is not None:
                    ownership.release(outcome="failed")
                if name_ownership is not None:
                    name_ownership.release(outcome="failed")
                raise
            self._publish("documents.changed", {"action": "reindexing", "document_id": record.id})
            return job.public_dict()

    def inspect_recovery(self, document_id: str) -> dict:
        """Read-only owner-scoped recovery checkpoint; not exposed through HTTP."""
        from core.document_job_ownership import DocumentOwnership
        from core.module_tool_access import require_sources
        from core.resource_access import require_module

        if not self._durable_reindex_ownership:
            raise DocumentLibraryError("Recuperação desativada nesta instalação.")
        require_module("knowledge", "write")
        require_sources("knowledge")
        with self._lock:
            record = self._managed_record(document_id)
            path = self._record_path(record)
            if path is None or not path.is_file():
                raise DocumentLibraryError("Arquivo gerenciado indisponível.")
            if record.fields.get("status") != "Processando":
                raise DocumentLibraryError("Documento não está pendente de recuperação.")
            receipt = SourceLedger(self.settings.data_dir).current_receipt(
                record.id, record.fields.get("arquivo_local", "")
            )
            digest = sha256(trusted_file_bytes(self.storage_dir, path.name))
            if receipt.sha256 != digest:
                raise DocumentLibraryError("Origem alterada desde sua versão confiável.")
            name = record.fields.get("nome_arquivo", record.title)
            principal = current_principal()
            name_key = hashlib.sha256(f"{principal.id}\0{name.casefold()}".encode()).hexdigest()
            source_claim = DocumentOwnership(self.settings.data_dir, record.id)._snapshot()
            filename_claim = DocumentOwnership(
                self.settings.data_dir, f"filename_{name_key}"
            )._snapshot()
            if any(
                claim.get("state") != "active"
                or claim.get("owner_id") != principal.id
                or claim.get("source_sha256") != digest
                or not claim.get("claim_id")
                for claim in (source_claim, filename_claim)
            ):
                raise DocumentLibraryError(
                    "Par de checkpoints anteriores não está íntegro para recuperação."
                )
            return {
                "document_id": record.id,
                "sha256": digest,
                "source_claim_id": source_claim["claim_id"],
                "filename_claim_id": filename_claim["claim_id"],
                "ledger_revision": receipt.revision,
                "status": "requires_explicit_confirmation",
            }

    def recover_document_explicit(
        self,
        document_id: str,
        *,
        expected_sha256: str,
        expected_source_claim_id: str,
        expected_filename_claim_id: str,
        confirmed: bool = False,
    ) -> dict:
        """Opt-in recovery requiring exact checkpoints and two idle kernel locks."""
        from core.document_job_ownership import (
            DocumentOwnership,
            DocumentOwnershipBusyError,
            DocumentOwnershipReviewRequiredError,
        )
        from core.module_tool_access import require_sources
        from core.resource_access import require_module

        if not self._durable_reindex_ownership:
            raise DocumentLibraryError("Recuperação desativada nesta instalação.")
        if confirmed is not True:
            raise DocumentLibraryError("Confirmação explícita obrigatória.")
        require_module("knowledge", "write")
        require_sources("knowledge")
        with self._lock:
            if self._closed:
                raise DocumentLibraryError("Biblioteca encerrada.")
            checkpoint = self.inspect_recovery(document_id)
            if (
                checkpoint["sha256"] != expected_sha256
                or checkpoint["source_claim_id"] != expected_source_claim_id
                or checkpoint["filename_claim_id"] != expected_filename_claim_id
            ):
                raise DocumentLibraryError("Checkpoints mudaram; revise antes de recuperar.")
            if any(
                job.document_id == document_id and job.status not in self.TERMINAL_JOB_STATUSES
                for job in self._jobs.values()
            ):
                raise DocumentLibraryError("Já existe processamento ativo nesta instância.")
            record = self._managed_record(document_id)
            name = record.fields.get("nome_arquivo", record.title)
            owner_id = current_principal().id
            filename_key = hashlib.sha256(f"{owner_id}\0{name.casefold()}".encode()).hexdigest()
            filename = DocumentOwnership(self.settings.data_dir, f"filename_{filename_key}")
            source = DocumentOwnership(self.settings.data_dir, record.id)
            job = None
            submitted = False
            try:
                filename.reserve_abandoned(
                    owner_id=owner_id,
                    source_sha256=expected_sha256,
                    expected_claim_id=expected_filename_claim_id,
                )
                source.reserve_abandoned(
                    owner_id=owner_id,
                    source_sha256=expected_sha256,
                    expected_claim_id=expected_source_claim_id,
                )
                # Re-read status, immutable origin bytes, permissions and ledger
                # under both kernel locks. No new upload/record/ledger enrollment.
                current = self._managed_record(document_id)
                self._require_same_source(current, record.fields.get("arquivo_local", ""))
                if current.fields.get("status") != "Processando":
                    raise DocumentLibraryError("Estado alterado desde a revisão.")
                receipt = SourceLedger(self.settings.data_dir).current_receipt(
                    current.id, current.fields.get("arquivo_local", "")
                )
                if receipt.revision != checkpoint["ledger_revision"]:
                    raise DocumentLibraryError("Versão da origem alterada.")
                if (
                    sha256(trusted_file_bytes(self.storage_dir, current.fields["arquivo_local"]))
                    != expected_sha256
                ):
                    raise DocumentLibraryError("Arquivo alterado desde a revisão.")
                from core.store_audit import record_write

                if not record_write(
                    self.settings,
                    "knowledge",
                    "recover_document_explicit",
                    "authorized",
                    value={
                        "id": current.id,
                        "source_claim_id": expected_source_claim_id,
                        "filename_claim_id": expected_filename_claim_id,
                        "ledger_revision": receipt.revision,
                        "sha256": expected_sha256,
                    },
                ):
                    raise DocumentLibraryError(
                        "Auditoria indisponível; recuperação não autorizada."
                    )
                filename.activate_reserved_recovery()
                source.activate_reserved_recovery()
                job = DocumentJob(
                    id=uuid.uuid4().hex,
                    document_id=current.id,
                    owner_id=owner_id,
                )
                job._source_filename = current.fields["arquivo_local"]
                self._jobs[job.id] = job
                self._latest_jobs[current.id] = job.id
                self._durable_claims[job.id] = source
                self._durable_name_claims[job.id] = filename
                self._executor.submit(copy_context().run, self._run_job, job.id)
                submitted = True
                self._publish(
                    "documents.changed",
                    {"action": "recovery_requested", "document_id": current.id},
                )
                return job.public_dict()
            except (DocumentOwnershipBusyError, DocumentOwnershipReviewRequiredError) as exc:
                raise DocumentLibraryError(
                    "Recuperação recusada: processo ativo ou posse alterada."
                ) from exc
            finally:
                if not submitted:
                    if job is not None:
                        self._jobs.pop(job.id, None)
                        self._durable_claims.pop(job.id, None)
                        self._durable_name_claims.pop(job.id, None)
                        if self._latest_jobs.get(job.document_id) == job.id:
                            self._latest_jobs.pop(job.document_id, None)
                    for ownership in (source, filename):
                        if ownership._claim is not None:
                            ownership.release(outcome="failed")
                        else:
                            ownership.abandon_reservation()

    def _completion_checkpoint(self, document_id: str) -> dict:
        from core.document_job_ownership import DocumentOwnership
        from core.module_tool_access import require_sources
        from core.resource_access import require_module

        if not self._durable_reindex_ownership:
            raise DocumentLibraryError("Reconciliação desativada nesta instalação.")
        require_module("knowledge", "write")
        require_sources("knowledge")
        record = self._managed_record(document_id)
        if record.fields.get("status") != "Indexado":
            raise DocumentLibraryError("O catálogo não confirma a conclusão do índice.")
        ledger = SourceLedger(self.settings.data_dir)
        receipt = ledger.current_receipt(record.id, record.fields.get("arquivo_local", ""))
        name = record.fields.get("nome_arquivo", record.title)
        owner = current_principal().id
        key = hashlib.sha256(f"{owner}\0{name.casefold()}".encode()).hexdigest()
        claims = (
            DocumentOwnership(self.settings.data_dir, record.id)._snapshot(),
            DocumentOwnership(self.settings.data_dir, "filename_" + key)._snapshot(),
        )
        if any(
            claim.get("state") not in {"active", "completed"}
            or claim.get("owner_id") != owner
            or claim.get("source_sha256") != receipt.sha256
            or not claim.get("claim_id")
            for claim in claims
        ):
            raise DocumentLibraryError("Posse anterior incompatível com a conclusão revisada.")
        from ai.rag import RAGService

        if not isinstance(self.rag_service, RAGService):
            raise DocumentLibraryError("O índice não permite verificar a conclusão com segurança.")
        saved = self.rag_service.collection.get(where={"source_record_id": record.id})
        identifiers = saved["ids"]
        try:
            expected_count = int(record.fields.get("quantidade_trechos", "0"))
        except (TypeError, ValueError) as exc:
            raise DocumentLibraryError("Contagem de trechos inválida no catálogo.") from exc
        if (
            not identifiers
            or expected_count != len(identifiers)
            or set(ledger.passage_ids(receipt)) != set(identifiers)
            or len(identifiers) != len(set(identifiers))
            or any(
                not ledger.valid_passage(identifier, text, metadata)
                or metadata.get("nome_doc") != name
                for identifier, text, metadata in zip(
                    identifiers, saved["documents"], saved["metadatas"], strict=True
                )
            )
        ):
            raise DocumentLibraryError("Catálogo, vetores e recibos não confirmam o mesmo índice.")
        fingerprint = json.dumps(saved, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return {
            "document_id": record.id,
            "sha256": receipt.sha256,
            "source_claim_id": claims[0]["claim_id"],
            "filename_claim_id": claims[1]["claim_id"],
            "ledger_revision": receipt.revision,
            "index_digest": sha256(fingerprint.encode()),
            "chunk_count": len(identifiers),
            "pending": any(claim["state"] == "active" for claim in claims),
        }

    def inspect_completed_document(self, document_id: str) -> dict:
        with self._lock:
            return self._completion_checkpoint(document_id)

    def reconcile_completed_document(
        self,
        document_id: str,
        *,
        expected_sha256: str,
        expected_source_claim_id: str,
        expected_filename_claim_id: str,
        expected_ledger_revision: int,
        expected_index_digest: str,
        confirmed: bool = False,
    ) -> dict:
        """Close reviewed claims without extraction, encoding or catalog rewriting."""
        from core.document_job_ownership import (
            DocumentOwnership,
            DocumentOwnershipBusyError,
            DocumentOwnershipReviewRequiredError,
        )

        if confirmed is not True:
            raise DocumentLibraryError("Confirmação explícita obrigatória.")
        if type(expected_ledger_revision) is not int or expected_ledger_revision < 1:
            raise DocumentLibraryError("Versão revisada da origem inválida.")
        expected = {
            "sha256": expected_sha256,
            "source_claim_id": expected_source_claim_id,
            "filename_claim_id": expected_filename_claim_id,
            "ledger_revision": expected_ledger_revision,
            "index_digest": expected_index_digest,
        }

        def check(checkpoint):
            if any(checkpoint[key] != value for key, value in expected.items()):
                raise DocumentLibraryError("Checkpoints mudaram; revise a conclusão novamente.")

        with self._lock:
            if self._closed:
                raise DocumentLibraryError("Biblioteca encerrada.")
            check(self._completion_checkpoint(document_id))
            record = self._managed_record(document_id)
            owner = current_principal().id
            name = record.fields.get("nome_arquivo", record.title)
            key = hashlib.sha256(f"{owner}\0{name.casefold()}".encode()).hexdigest()
            source = DocumentOwnership(self.settings.data_dir, record.id)
            filename = DocumentOwnership(self.settings.data_dir, "filename_" + key)
            try:
                filename.reserve_completion(
                    owner_id=owner,
                    source_sha256=expected_sha256,
                    expected_claim_id=expected_filename_claim_id,
                )
                source.reserve_completion(
                    owner_id=owner,
                    source_sha256=expected_sha256,
                    expected_claim_id=expected_source_claim_id,
                )
                checkpoint = self._completion_checkpoint(document_id)
                check(checkpoint)
                if checkpoint["pending"]:
                    from core.store_audit import record_write

                    if not record_write(
                        self.settings,
                        "knowledge",
                        "reconcile_completed_document",
                        "authorized",
                        value={"id": document_id, **expected},
                    ):
                        raise DocumentLibraryError(
                            "Auditoria indisponível; reconciliação recusada."
                        )
                    check(self._completion_checkpoint(document_id))
                    # Keep filename active until source completion is durable.
                    source.complete_reserved()
                    filename.complete_reserved()
                return {"document_id": document_id, "status": "completed", "reindexed": False}
            except (DocumentOwnershipBusyError, DocumentOwnershipReviewRequiredError) as exc:
                raise DocumentLibraryError(
                    "Reconciliação recusada: processo ativo ou posse alterada."
                ) from exc
            finally:
                try:
                    source.abandon_reservation()
                finally:
                    filename.abandon_reservation()

    def _run_job(self, job_id: str) -> None:
        # Identity and grants are copied, but accepted jobs own their stop signal.
        with bind_control(None, inherit=False):
            try:
                self._run_job_controlled(job_id)
            finally:
                with self._lock:
                    ownership = self._durable_claims.pop(job_id, None)
                    name_ownership = self._durable_name_claims.pop(job_id, None)
                    job = self._jobs[job_id]
                    outcome = job.status
                if outcome in self.TERMINAL_JOB_STATUSES:
                    if ownership is not None:
                        ownership.release(outcome=outcome)
                    if name_ownership is not None:
                        name_ownership.release(outcome=outcome)

    def _run_job_controlled(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs[job_id]
            if job.status == "cancelled":
                return
            job.status = "processing"
            job.phase = "extracting"
            job.revision += 1
            job.started_at = datetime.now(timezone.utc).isoformat()
            job._started_clock = monotonic()
        self._publish("documents.job", {"job": job.public_dict()})
        try:
            with bind_control(job._cancel_event.is_set, inherit=False):
                check_control()
                self._process_record(job.document_id, job_id=job.id)
        except OperationCancelled:
            status, error = "cancelled", ""
            try:
                with self._lock:
                    self._mark_interrupted(job)
            except DocumentReplacedError as replaced:
                status, error = "superseded", str(replaced)
            except Exception:
                error = "Processamento interrompido; não foi possível salvar o estado do documento."
            finally:
                with self._lock:
                    job.status = job.phase = status
                    job.revision += 1
                    job.error = error
                    job.finished_at = datetime.now(timezone.utc).isoformat()
                    job._finished_clock = monotonic()
        except Exception as exc:
            status, error = "failed", str(exc)
            try:
                if isinstance(exc, DocumentReplacedError):
                    raise exc
                self._mark_failed(job.document_id, str(exc), source_filename=job._source_filename)
            except DocumentReplacedError as replaced:
                status, error = "superseded", str(replaced)
            finally:
                with self._lock:
                    job.status = job.phase = status
                    job.revision += 1
                    job.error = error
                    job.finished_at = datetime.now(timezone.utc).isoformat()
                    job._finished_clock = monotonic()
        else:
            with self._lock:
                job.status = "completed"
                job.phase = "completed"
                job.revision += 1
                job.finished_at = datetime.now(timezone.utc).isoformat()
                job._finished_clock = monotonic()
        self._publish("documents.job", {"job": job.public_dict()})
        record = self.record_service.get(job.document_id)
        if record and self._owns_record(record):
            self._publish(
                "documents.changed", {"action": job.status, "document": self._item(record)}
            )

    def _set_job_phase(self, job_id: str | None, phase: str) -> None:
        if job_id is None:
            return
        with self._lock:
            job = self._jobs[job_id]
            if job.status == "cancelling" or job.phase == phase:
                return
            job.phase = phase
            job.revision += 1
            payload = job.public_dict()
        self._publish("documents.job", {"job": payload})

    def _begin_job_commit(self, job_id: str | None) -> None:
        check_control()
        if job_id is None:
            return
        with self._lock:
            job = self._jobs[job_id]
            check_control()
            ownership = self._durable_claims.get(job_id)
            name_ownership = self._durable_name_claims.get(job_id)
            if name_ownership is not None:
                name_ownership.verify_persisted_claim()
            if ownership is not None:
                from core.module_tool_access import require_sources
                from core.resource_access import require_module

                require_module("knowledge", "write")
                require_sources("knowledge")
                record = self._managed_record(job.document_id)
                self._require_same_source(record, job._source_filename)
                source_path = self._record_path(record)
                if source_path is None or not source_path.is_file():
                    raise DocumentLibraryError("Arquivo gerenciado indisponível antes do índice.")
                ownership.verify_persisted_claim()
                ownership.verify_source_digest(
                    sha256(trusted_file_bytes(self.storage_dir, source_path.name))
                )
                receipt = SourceLedger(self.settings.data_dir).current_receipt(
                    record.id, job._source_filename
                )
                ownership.verify_source_digest(receipt.sha256)
            job._committing = True
            job.phase = "persisting"
            job.revision += 1
            payload = job.public_dict()
        self._publish("documents.job", {"job": payload})

    def _mark_interrupted(self, job: DocumentJob) -> None:
        record = self.record_service.get(job.document_id)
        if record is None or not self._owns_record(record):
            return
        self._require_same_source(record, job._source_filename)
        if self._latest_jobs.get(record.id) != job.id:
            return
        fields = dict(record.fields)
        fields["status"] = "Interrompido"
        fields["erro_indexacao"] = ""
        self.record_service.save_record(MODULE_KNOWLEDGE, record.title, fields, record_id=record.id)

    @staticmethod
    def _require_same_source(record: BusinessRecord, source_filename: str) -> None:
        if record.fields.get("arquivo_local", "") != source_filename:
            raise DocumentReplacedError(
                "Esta versão do documento foi substituída por um envio mais recente."
            )

    def _process_record(
        self, document_id: str, *, job_id: str | None = None, source_filename: str = ""
    ) -> None:
        with self._lock:
            record = self._managed_record(document_id)
            source_filename = (
                self._jobs[job_id]._source_filename if job_id else source_filename
            ) or record.fields.get("arquivo_local", "")
            self._require_same_source(record, source_filename)
        path = self._record_path(record)
        if path is None or not path.is_file():
            raise DocumentLibraryError("Arquivo local nao encontrado.")
        if self._processor is None:
            from processors import processar_arquivo

            processor = processar_arquivo
        else:
            processor = self._processor
        before_digest = sha256(trusted_file_bytes(self.storage_dir, path.name))
        if job_id is not None:
            ownership = self._durable_claims.get(job_id)
            if ownership is not None:
                ownership.verify_source_digest(before_digest)
        check_control()
        text = str(processor(str(path), base_dir=path.parent)).strip()
        check_control()
        after_digest = sha256(trusted_file_bytes(self.storage_dir, path.name))
        if after_digest != before_digest:
            raise DocumentLibraryError(
                "Arquivo modificado durante a extração; reenvie o documento."
            )
        if len(text) < 10 or text.lower().startswith(("erro", "formato '")):
            raise DocumentLibraryError(text or "Nenhum texto util foi extraido do documento.")
        self._set_job_phase(job_id, "indexing")
        fields = dict(record.fields)
        original_name = fields.get("nome_arquivo", record.title)
        metadata = {
            "record_id": record.id,
            "category": fields.get("categoria", ""),
            "document_type": fields.get("tipo", "Outro"),
            "origin": fields.get("origem", ""),
        }
        # The managed-file ledger is independent of caller-provided metadata.
        check_control()
        from ai.rag import RAGService

        if isinstance(self.rag_service, RAGService):
            receipt = SourceLedger(self.settings.data_dir).enroll(
                record.id, original_name, path.name
            )
            if receipt.sha256 != before_digest:
                raise DocumentLibraryError("Arquivo de origem mudou após a extração.")
            commit_options = {}
            if self._durable_reindex_ownership and job_id is not None:
                commit_options["_atomic_managed_commit"] = True
            chunks = self.rag_service.index_document(
                text,
                original_name,
                metadata,
                _source_receipt=receipt,
                _before_commit=lambda: self._begin_job_commit(job_id),
                **commit_options,
            )
        else:
            self._begin_job_commit(job_id)
            chunks = self.rag_service.index_document(text, original_name, metadata)
        if chunks <= 0:
            raise DocumentLibraryError("Nao foi possivel criar trechos pesquisaveis.")
        self._set_job_phase(job_id, "persisting")
        with self._lock:
            current = self._managed_record(document_id)
            self._require_same_source(current, source_filename)
            fields = dict(current.fields)
            fields.update(
                {
                    "status": "Indexado",
                    "quantidade_trechos": str(chunks),
                    "caracteres_extraidos": str(len(text)),
                    "indexado_em": datetime.now().isoformat(timespec="minutes"),
                    "erro_indexacao": "",
                }
            )
            self.record_service.save_record(
                MODULE_KNOWLEDGE, current.title, fields, record_id=current.id
            )

    def _mark_failed(self, document_id: str, error: str, *, source_filename: str = "") -> None:
        with self._lock:
            record = self.record_service.get(document_id)
            if record is None or not self._owns_record(record):
                return
            if source_filename:
                self._require_same_source(record, source_filename)
            fields = dict(record.fields)
            fields["status"] = "Revisar"
            fields["erro_indexacao"] = error[:500]
            self.record_service.save_record(
                MODULE_KNOWLEDGE, record.title, fields, record_id=record.id
            )

    def get_job(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or not owns(job.owner_id):
                raise DocumentLibraryError("Processamento de documento nao encontrado.")
            return job.public_dict()

    def cancel_job(self, job_id: str) -> dict:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None or not owns(job.owner_id):
                raise DocumentLibraryError("Processamento de documento nao encontrado.")
            if job.status in self.TERMINAL_JOB_STATUSES:
                return job.public_dict()
            if job.status == "cancelling":
                return job.public_dict()
            if job.status == "processing":
                if job._committing:
                    raise DocumentJobStartedError(
                        "Este processamento está finalizando a gravação; aguarde a conclusão."
                    )
                job._cancel_event.set()
                job.status = job.phase = "cancelling"
                job.revision += 1
                payload = job.public_dict()
                self._publish("documents.job", {"job": payload})
                return payload
            record = self.record_service.get(job.document_id)
            if (
                record is not None
                and self._latest_jobs.get(job.document_id) == job.id
                and record.module_id == MODULE_KNOWLEDGE
                and self._owns_record(record)
            ):
                fields = dict(record.fields)
                fields["status"] = "Interrompido"
                fields["erro_indexacao"] = ""
                self.record_service.save_record(
                    MODULE_KNOWLEDGE, record.title, fields, record_id=record.id
                )
            job.status = job.phase = "cancelled"
            job.revision += 1
            job.finished_at = datetime.now(timezone.utc).isoformat()
            job._finished_clock = monotonic()
            ownership = self._durable_claims.pop(job.id, None)
            name_ownership = self._durable_name_claims.pop(job.id, None)
            if ownership is not None:
                ownership.release(outcome="cancelled")
            if name_ownership is not None:
                name_ownership.release(outcome="cancelled")
            payload = job.public_dict()
        self._publish("documents.job", {"job": payload})
        self._publish("documents.changed", {"action": "cancelled", "document_id": job.document_id})
        return payload

    def list_documents(self) -> list[dict[str, Any]]:
        if self._rag_service is None:
            from core.rag_catalog import document_summaries

            raw_summaries = document_summaries(self.settings)
        else:
            raw_summaries = self._rag_service.document_summaries()
        summaries = {item["name"]: item for item in raw_summaries}
        items = []
        managed_names = set()
        owner = current_principal().id
        ledger = None
        for record in self.record_service.list_by_module(MODULE_KNOWLEDGE):
            if record.fields.get("owner_id", "local") != owner:
                continue
            if owner != "local" and ledger is None:
                ledger = SourceLedger(self.settings.data_dir)
            if not self._owns_record(record, ledger=ledger):
                continue
            name = record.fields.get("nome_arquivo", record.title)
            managed_names.add(name)
            items.append(self._item(record, summaries.get(name)))
        for name, summary in summaries.items():
            if name in managed_names:
                continue
            items.append(
                {
                    "id": self._rag_id(name),
                    "title": name,
                    "filename": name,
                    "document_type": summary["metadata"].get("document_type", "Outro"),
                    "category": summary["metadata"].get("category", ""),
                    "origin": summary["metadata"].get("origin", "Indice local"),
                    "responsible": "",
                    "status": "Indexado",
                    "chunk_count": summary["chunk_count"],
                    "char_count": summary["char_count"],
                    "size": 0,
                    "updated_at": "",
                    "error": "",
                    "managed": False,
                    "file_available": False,
                }
            )
        return sorted(
            items, key=lambda item: (item["status"] != "Processando", item["title"].casefold())
        )

    def _item(self, record: BusinessRecord, summary: dict | None = None) -> dict[str, Any]:
        fields = record.fields
        path = self._record_path(record)
        with self._lock:
            job = self._jobs.get(self._latest_jobs.get(record.id, ""))
            processing = (
                job.public_dict()
                if job is not None
                and owns(job.owner_id)
                and (
                    not job._source_filename or job._source_filename == fields.get("arquivo_local")
                )
                else None
            )
            interrupted = (
                processing is not None
                and job is not None
                and job.status == "cancelled"
                and job._source_filename == fields.get("arquivo_local")
                and fields.get("status") == "Processando"
            )
        return {
            "id": record.id,
            "title": record.title,
            "filename": fields.get("nome_arquivo", record.title),
            "document_type": fields.get("tipo", "Outro"),
            "category": fields.get("categoria", ""),
            "origin": fields.get("origem", ""),
            "responsible": fields.get("responsavel", ""),
            "status": "Interrompido" if interrupted else fields.get("status", "Pendente"),
            "chunk_count": int(fields.get("quantidade_trechos", "0") or 0)
            or int((summary or {}).get("chunk_count", 0)),
            "char_count": int(fields.get("caracteres_extraidos", "0") or 0)
            or int((summary or {}).get("char_count", 0)),
            "size": int(fields.get("tamanho_bytes", "0") or 0),
            "updated_at": fields.get("indexado_em", record.updated_at),
            "error": fields.get("erro_indexacao", ""),
            "managed": True,
            "file_available": bool(path and path.is_file()),
            "processing": processing,
            "processing_unconfirmed": fields.get("status") == "Processando" and processing is None,
        }

    def search(self, query: str, *, top_k: int = 5) -> list[str]:
        clean_query = query.strip()
        if not clean_query:
            raise DocumentLibraryError("Informe o que deseja pesquisar.")
        return self.rag_service.search_context(clean_query, top_k=max(1, min(top_k, 12)))

    def delete(self, document_id: str) -> bool:
        record = self.record_service.get(document_id)
        if record is not None and record.module_id == MODULE_KNOWLEDGE:
            if not self._owns_record(record):
                raise DocumentLibraryError("Documento não pertence à conta autorizada.")
            name = record.fields.get("nome_arquivo", record.title)
            # Tombstone before vector/file deletion: interrupted deletes fail closed.
            SourceLedger(self.settings.data_dir).revoke(record.id)
            self.rag_service.remove_document(name)
            path = self._record_path(record)
            if path:
                path.unlink(missing_ok=True)
            self.record_service.delete(record.id)
            self._publish("documents.changed", {"action": "deleted", "document_id": document_id})
            return True
        for summary in self.rag_service.document_summaries():
            if self._rag_id(summary["name"]) == document_id:
                self.rag_service.remove_document(summary["name"])
                self._publish(
                    "documents.changed", {"action": "deleted", "document_id": document_id}
                )
                return True
        return False

    def delete_by_name(self, document_name: str) -> bool:
        wanted = document_name.strip().casefold()
        for item in self.list_documents():
            if item["filename"].casefold() == wanted or item["title"].casefold() == wanted:
                return self.delete(item["id"])
        return False

    def resolve_file(self, document_id: str) -> tuple[Path, str]:
        record = self._managed_record(document_id)
        path = self._record_path(record)
        if path is None or not path.is_file():
            raise DocumentLibraryError("Arquivo local nao disponivel.")
        return path, record.fields.get("nome_arquivo", record.title)

    def list_text(self) -> str:
        items = self.list_documents()
        if not items:
            return "Nenhum documento indexado."
        lines = [f"Documentos locais ({len(items)}):"]
        for item in items:
            line = f"- {item['title']} | {item['status']} | {item['chunk_count']} trechos"
            if item.get("file_available"):
                path, filename = self.resolve_file(item["id"])
                line += f" | arquivo: {filename} | caminho: {path}"
            lines.append(line)
        return "\n".join(lines)

    def list_students(self) -> str:
        from core.document_students import list_library_students

        return list_library_students(self)

    def resolve_filename(self, filename: str) -> Path | None:
        """Resolve an exact catalog filename, never a guessed filesystem location."""
        import unicodedata

        def key(value: str) -> str:
            return unicodedata.normalize("NFKC", value).casefold()

        name = key(filename)
        matches = set()
        for record in self.record_service.list_by_module(MODULE_KNOWLEDGE):
            if not self._owns_record(record):
                continue
            path = self._record_path(record)
            if path is None or not path.is_file():
                continue
            if name in {key(path.name), key(record.fields.get("nome_arquivo", ""))}:
                matches.add(path)
        if len(matches) > 1:
            raise DocumentLibraryError(
                "Há mais de um documento com esse nome. Informe qual documento deseja usar."
            )
        return next(iter(matches), None)

    def referenced_files(self, question: str) -> list[Path]:
        """Resolve explicit title/name references using stored records, not guessed paths."""
        from core.document_forms import _normalized

        tokens = _normalized(question).split()
        phrases = {" ".join(tokens[i : i + 3]) for i in range(max(0, len(tokens) - 2))}
        hits = []
        for record in self.record_service.list_by_module(MODULE_KNOWLEDGE):
            if not self._owns_record(record):
                continue
            path = self._record_path(record)
            if path is None or not path.is_file():
                continue
            names = [_normalized(record.title), _normalized(record.fields.get("nome_arquivo", ""))]
            if any(
                re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", name)
                for phrase in phrases
                for name in names
            ):
                hits.append(path)
        return hits

    def _owns_record(self, record: BusinessRecord, *, ledger: SourceLedger | None = None) -> bool:
        owner = record.fields.get("owner_id", "local")
        if owner != current_principal().id:
            return False
        if owner == "local":
            return True  # Preserve backward-compatible single-user records.
        stored_filename = record.fields.get("arquivo_local", "")
        return (ledger or SourceLedger(self.settings.data_dir)).owns_record(
            record.id, stored_filename
        )

    def _managed_record(self, document_id: str) -> BusinessRecord:
        record = self.record_service.get(document_id)
        if record is None or record.module_id != MODULE_KNOWLEDGE or not self._owns_record(record):
            raise DocumentLibraryError("Documento nao encontrado na conta autorizada.")
        return record

    def _record_path(self, record: BusinessRecord) -> Path | None:
        filename = record.fields.get("arquivo_local", "")
        if not filename or Path(filename).name != filename:
            return None
        file_candidate = self.storage_dir / filename
        if file_candidate.is_symlink():
            return None
        path = file_candidate.resolve()
        return path if path.parent == self.storage_dir else None

    @staticmethod
    def _rag_id(name: str) -> str:
        return f"rag-{hashlib.sha256(name.encode('utf-8')).hexdigest()[:12]}"

    def _publish(self, event_type: str, payload: dict) -> None:
        if self.event_hub is not None:
            self.event_hub.publish(event_type, payload)

    def shutdown(self) -> None:
        with self._lifecycle_lock:
            with self._lock:
                self._closed = True
            self._executor.shutdown(wait=False, cancel_futures=False)

    def _resume(self) -> None:
        with self._lifecycle_lock:
            with self._lock:
                if not self._closed:
                    return
                if any(job.status not in self.TERMINAL_JOB_STATUSES for job in self._jobs.values()):
                    raise RuntimeError("Aguarde o processamento dos documentos antes de reiniciar.")
            self._executor.shutdown(wait=True, cancel_futures=False)
            with self._lock:
                self._executor = ThreadPoolExecutor(
                    max_workers=1, thread_name_prefix="CelsiusDocuments"
                )
                self._closed = False


_document_library_service: DocumentLibraryService | None = None
_document_library_lock = threading.Lock()


@protect_source("knowledge")
def get_document_library_service() -> DocumentLibraryService:
    global _document_library_service
    if _document_library_service is None:
        with _document_library_lock:
            if _document_library_service is None:
                _document_library_service = DocumentLibraryService()
    return _document_library_service


def reset_document_library_service() -> None:
    global _document_library_service
    if _document_library_service is not None:
        _document_library_service.shutdown()
    _document_library_service = None
