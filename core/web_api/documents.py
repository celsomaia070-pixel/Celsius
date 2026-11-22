"""HTTP contracts for the local document library and knowledge search."""

from __future__ import annotations

from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt
from starlette.concurrency import run_in_threadpool

from core.documents import DocumentJobStartedError, DocumentLibraryError

router = APIRouter(prefix="/documents", tags=["documents"])


class DocumentRecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    expected_source_claim_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    expected_filename_claim_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    confirmed: StrictBool = False


class DocumentCompletionRequest(DocumentRecoveryRequest):
    expected_ledger_revision: StrictInt = Field(gt=0)
    expected_index_digest: str = Field(pattern=r"^[0-9a-f]{64}$")


def _recovery_service(request: Request):
    service = request.app.state.document_service
    if not getattr(service, "_durable_reindex_ownership", False):
        raise HTTPException(status_code=404, detail="Recuperação indisponível nesta instalação.")
    return service


@router.get("")
def list_documents(request: Request) -> dict:
    from core.resource_access import current_principal

    items = request.app.state.document_service.list_documents()
    return {
        "ok": True,
        "items": items,
        "count": len(items),
        "recovery_enabled": bool(
            getattr(request.app.state.document_service, "_durable_reindex_ownership", False)
            and current_principal().allows("knowledge", "write")
        ),
        "completion_reconciliation_enabled": bool(
            getattr(request.app.state.document_service, "_durable_reindex_ownership", False)
            and current_principal().allows("knowledge", "write")
        ),
    }


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_document(
    request: Request,
    filename: Annotated[str, Header(alias="X-Celsius-Filename")],
    title: Annotated[str, Header(alias="X-Celsius-Title")] = "",
    document_type: Annotated[str, Header(alias="X-Celsius-Document-Type")] = "Outro",
    category: Annotated[str, Header(alias="X-Celsius-Category")] = "",
    origin: Annotated[str, Header(alias="X-Celsius-Origin")] = "",
    responsible: Annotated[str, Header(alias="X-Celsius-Responsible")] = "",
) -> dict:
    service = request.app.state.document_service
    clean_filename = unquote(filename)
    max_bytes = service.max_bytes_for(clean_filename)
    declared_length = request.headers.get("Content-Length", "")
    if declared_length.isdigit() and int(declared_length) > max_bytes:
        raise HTTPException(status_code=413, detail="Arquivo maior que o limite configurado.")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > max_bytes:
            raise HTTPException(status_code=413, detail="Arquivo maior que o limite configurado.")
    try:
        job, document = await run_in_threadpool(
            service.submit_upload,
            clean_filename,
            bytes(content),
            title=unquote(title),
            document_type=unquote(document_type),
            category=unquote(category),
            origin=unquote(origin),
            responsible=unquote(responsible),
        )
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "job": job, "document": document}


@router.get("/jobs/{job_id}")
def get_document_job(job_id: str, request: Request) -> dict:
    try:
        job = request.app.state.document_service.get_job(job_id)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "job": job}


@router.post("/jobs/{job_id}/cancel")
def cancel_document_job(job_id: str, request: Request, response: Response) -> dict:
    try:
        job = request.app.state.document_service.cancel_job(job_id)
    except DocumentJobStartedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if job["status"] == "cancelling":
        response.status_code = status.HTTP_202_ACCEPTED
    return {"ok": True, "job": job}


@router.get("/search")
def search_documents(query: str, request: Request, top_k: int = 5) -> dict:
    try:
        items = request.app.state.document_service.search(query, top_k=top_k)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "query": query, "items": items, "count": len(items)}


@router.post("/{document_id}/reindex", status_code=status.HTTP_202_ACCEPTED)
def reindex_document(document_id: str, request: Request) -> dict:
    try:
        job = request.app.state.document_service.submit_reindex(document_id)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "job": job}


@router.get("/{document_id}/recovery")
def inspect_document_recovery(document_id: str, request: Request) -> dict:
    service = _recovery_service(request)
    try:
        checkpoint = service.inspect_recovery(document_id)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "checkpoint": checkpoint}


@router.post("/{document_id}/recovery", status_code=status.HTTP_202_ACCEPTED)
def recover_document(document_id: str, body: DocumentRecoveryRequest, request: Request) -> dict:
    service = _recovery_service(request)
    try:
        job = service.recover_document_explicit(document_id, **body.model_dump())
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {
        "ok": True,
        "job": job,
        "message": "Recuperação solicitada. Acompanhe o processamento do documento.",
    }


@router.get("/{document_id}/completion")
def inspect_document_completion(document_id: str, request: Request) -> dict:
    service = _recovery_service(request)
    try:
        checkpoint = service.inspect_completed_document(document_id)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "checkpoint": checkpoint}


@router.post("/{document_id}/completion")
def reconcile_document_completion(
    document_id: str, body: DocumentCompletionRequest, request: Request
) -> dict:
    service = _recovery_service(request)
    try:
        completion = service.reconcile_completed_document(document_id, **body.model_dump())
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"ok": True, "completion": completion}


@router.get("/{document_id}/file")
def download_document(document_id: str, request: Request):
    try:
        path, filename = request.app.state.document_service.resolve_file(document_id)
    except DocumentLibraryError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, filename=filename, media_type="application/octet-stream")


@router.delete("/{document_id}")
def delete_document(document_id: str, request: Request) -> dict:
    if not request.app.state.document_service.delete(document_id):
        raise HTTPException(status_code=404, detail="Documento nao encontrado.")
    return {"ok": True, "deleted": document_id}
