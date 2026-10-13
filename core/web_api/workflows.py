"""HTTP contracts for quotes, reports, cases and deadlines."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from core.workflows import QuoteConflictError, WorkflowError

router = APIRouter(tags=["business workflows"])
logger = logging.getLogger(__name__)


class QuoteLineInput(BaseModel):
    description: str = Field(min_length=1, max_length=180)
    quantity: str = Field(max_length=24)
    unit_price: str = Field(max_length=60)


class QuoteRequest(BaseModel):
    number: str = Field(default="", max_length=80)
    title: str = Field(min_length=1, max_length=180)
    customer: str = Field(default="", max_length=180)
    valid_until: str = Field(default="", max_length=20)
    value: str = Field(default="", max_length=60)
    margin: str = Field(default="", max_length=60)
    responsible: str = Field(default="", max_length=180)
    status: str = Field(default="Rascunho", max_length=40)
    items: str = Field(default="", max_length=10_000)
    line_items: list[QuoteLineInput] | None = Field(default=None, max_length=100)
    revision: int | None = Field(default=None, ge=0, le=2147483647)
    notes: str = Field(default="", max_length=5_000)


class QuoteExportRequest(BaseModel):
    output_format: str = Field(pattern="^(pdf|docx)$")
    revision: int = Field(ge=0, le=2147483647)


class QuoteRetentionPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_age_days: int = Field(strict=True, ge=1, le=36500)
    include_duplicate_review: bool = Field(default=False, strict=True)
    limit: int = Field(default=50, strict=True, ge=1, le=100)
    offset: int = Field(default=0, strict=True, ge=0, le=10000)


class CaseRequest(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    customer: str = Field(default="", max_length=180)
    case_type: str = Field(default="", max_length=120)
    deadline: str = Field(default="", max_length=20)
    priority: str = Field(default="Normal", max_length=40)
    responsible: str = Field(default="", max_length=180)
    status: str = Field(default="Novo", max_length=60)
    next_step: str = Field(default="", max_length=500)
    notes: str = Field(default="", max_length=5_000)


class ReportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=180)
    report_type: str = Field(default="Executivo", max_length=60)
    period: str = Field(default="Atual", max_length=120)
    source: str = Field(default="Executivo", max_length=80)
    indicator: str = Field(default="", max_length=180)
    periodicity: str = Field(default="Sob demanda", max_length=40)
    responsible: str = Field(default="", max_length=180)
    output_format: str = Field(default="pdf", pattern="^(pdf|docx|xlsx|md)$")
    notes: str = Field(default="", max_length=5_000)


QUOTE_MAP = {
    "number": "numero",
    "title": "titulo",
    "customer": "cliente",
    "valid_until": "validade",
    "value": "valor",
    "margin": "margem",
    "responsible": "responsavel",
    "status": "status",
    "items": "itens",
    "notes": "observacoes",
}
CASE_MAP = {
    "title": "processo",
    "customer": "cliente",
    "case_type": "tipo",
    "deadline": "prazo",
    "priority": "prioridade",
    "responsible": "responsavel",
    "status": "status",
    "next_step": "proximo_passo",
    "notes": "observacoes",
}
REPORT_MAP = {
    "title": "titulo",
    "report_type": "tipo",
    "period": "periodo",
    "source": "fonte_dados",
    "indicator": "indicador",
    "periodicity": "periodicidade",
    "responsible": "responsavel",
    "output_format": "formato",
    "notes": "observacoes",
}


def _mapped(payload: BaseModel, mapping: dict[str, str]) -> dict[str, str]:
    values = payload.model_dump()
    return {target: values[source] for source, target in mapping.items()}


def _quote_values(payload: QuoteRequest) -> dict:
    data: dict[str, Any] = _mapped(payload, QUOTE_MAP)
    if payload.line_items is not None:
        data["line_items"] = [line.model_dump() for line in payload.line_items]
    if payload.revision is not None:
        data["revision"] = payload.revision
    return data


def _error(exc: WorkflowError, *, not_found: bool = False) -> HTTPException:
    return HTTPException(status_code=404 if not_found else 400, detail=str(exc))


@router.get("/quotes")
def list_quotes(request: Request, search: str = "") -> dict:
    items = request.app.state.workflow_service.list_quotes(search)
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/quotes", status_code=status.HTTP_201_CREATED)
def create_quote(payload: QuoteRequest, request: Request) -> dict:
    try:
        item = request.app.state.workflow_service.save_quote(_quote_values(payload))
    except WorkflowError as exc:
        raise _error(exc) from exc
    return {"ok": True, "item": item}


@router.patch("/quotes/{quote_id}")
def update_quote(quote_id: str, payload: QuoteRequest, request: Request) -> dict:
    try:
        item = request.app.state.workflow_service.save_quote(_quote_values(payload), quote_id)
    except QuoteConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise _error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "item": item}


@router.get("/quotes/{quote_id}/preview")
def preview_quote(quote_id: str, request: Request) -> dict:
    try:
        preview = request.app.state.workflow_service.preview_quote(quote_id)
    except WorkflowError as exc:
        raise _error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "preview": preview, "local_only": True}


@router.post("/quotes/{quote_id}/export", status_code=status.HTTP_201_CREATED)
def export_quote(quote_id: str, payload: QuoteExportRequest, request: Request) -> dict:
    try:
        result = request.app.state.workflow_service.export_quote(
            quote_id,
            output_format=payload.output_format,
            revision=payload.revision,
        )
    except QuoteConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except WorkflowError as exc:
        raise _error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "export": result, "local_only": True}


@router.post("/quotes/exports/retention/preview")
def preview_quote_retention(payload: QuoteRetentionPreviewRequest, request: Request) -> dict:
    """Retorna apenas uma simulacao, sem comando de execucao ou descarte."""
    try:
        preview = request.app.state.workflow_service.simulate_quote_retention(
            min_age_days=payload.min_age_days,
            include_duplicate_review=payload.include_duplicate_review,
            limit=payload.limit,
            offset=payload.offset,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"ok": True, "preview": preview, "local_only": True}


@router.get("/quotes/exports/audit")
def audit_quote_export_inventory(
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
) -> dict:
    try:
        inventory = request.app.state.workflow_service.audit_quote_export_inventory(
            limit=limit, offset=offset
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    return {"ok": True, "inventory": inventory, "local_only": True}


@router.get("/quotes/{quote_id}/exports/history")
def quote_export_history(
    quote_id: str,
    request: Request,
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
) -> dict:
    try:
        history = request.app.state.workflow_service.quote_export_history(
            quote_id, limit=limit, offset=offset
        )
    except WorkflowError as exc:
        raise _error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "history": history, "local_only": True}


@router.get("/quotes/{quote_id}/exports/{export_id}")
def download_quote_export(quote_id: str, export_id: str, request: Request):
    try:
        path = request.app.state.workflow_service.quote_export_file(quote_id, export_id)
    except WorkflowError as exc:
        raise _error(exc, not_found=True) from exc
    media_type = (
        "application/pdf"
        if path.suffix == ".pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    return FileResponse(path, media_type=media_type, filename=path.name)


@router.delete("/quotes/{quote_id}")
def delete_quote(quote_id: str, request: Request) -> dict:
    try:
        request.app.state.workflow_service.delete_quote(quote_id)
    except WorkflowError as exc:
        raise _error(exc, not_found=True) from exc
    return {"ok": True, "deleted": quote_id}


@router.get("/cases-deadlines")
def list_cases(request: Request, search: str = "") -> dict:
    items = request.app.state.workflow_service.list_cases(search)
    return {"ok": True, "items": items, "count": len(items), "local_only": True}


@router.post("/cases-deadlines", status_code=status.HTTP_201_CREATED)
def create_case(payload: CaseRequest, request: Request) -> dict:
    try:
        item = request.app.state.workflow_service.save_case(_mapped(payload, CASE_MAP))
    except WorkflowError as exc:
        raise _error(exc) from exc
    return {"ok": True, "item": item, "local_only": True}


@router.patch("/cases-deadlines/{case_id}")
def update_case(case_id: str, payload: CaseRequest, request: Request) -> dict:
    try:
        item = request.app.state.workflow_service.save_case(_mapped(payload, CASE_MAP), case_id)
    except WorkflowError as exc:
        raise _error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "item": item, "local_only": True}


@router.delete("/cases-deadlines/{case_id}")
def delete_case(case_id: str, request: Request) -> dict:
    try:
        request.app.state.workflow_service.delete_case(case_id)
    except WorkflowError as exc:
        raise _error(exc, not_found=True) from exc
    return {"ok": True, "deleted": case_id}


@router.get("/reports")
def list_reports(request: Request, search: str = "") -> dict:
    items = request.app.state.workflow_service.list_reports(search)
    return {"ok": True, "items": items, "count": len(items), "local_only": True}


@router.post("/reports/generate", status_code=status.HTTP_201_CREATED)
def generate_report(payload: ReportRequest, request: Request) -> dict:
    try:
        item = request.app.state.workflow_service.generate_report(_mapped(payload, REPORT_MAP))
    except WorkflowError as exc:
        raise _error(exc) from exc
    except Exception as exc:
        logger.exception("Failed to generate %s report", payload.output_format)
        raise HTTPException(
            status_code=500,
            detail=(
                "Nao foi possivel gerar o arquivo do relatorio. "
                "Consulte os logs do Celsius para obter o diagnostico tecnico."
            ),
        ) from exc
    return {"ok": True, "item": item, "local_only": True}


@router.get("/reports/{report_id}/download")
def download_report(report_id: str, request: Request):
    try:
        path = request.app.state.workflow_service.report_file(report_id)
    except WorkflowError as exc:
        raise _error(exc, not_found=True) from exc
    return FileResponse(path, filename=path.name, media_type="application/octet-stream")


@router.delete("/reports/{report_id}")
def delete_report(report_id: str, request: Request) -> dict:
    try:
        request.app.state.workflow_service.delete_report(report_id)
    except WorkflowError as exc:
        raise _error(exc, not_found=True) from exc
    return {"ok": True, "deleted": report_id}
