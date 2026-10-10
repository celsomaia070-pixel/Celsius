"""HTTP contracts for local customers and suppliers."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status
from pydantic import BaseModel, Field

from core.query_page import QueryPage
from core.relationships import RelationshipError
from core.web_api.read_control import controlled_read

router = APIRouter(tags=["customers and suppliers"])


class CustomerCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    customer_type: str = Field(default="Outro", max_length=60)
    document: str = Field(default="", max_length=80)
    contact: str = Field(default="", max_length=180)
    phone: str = Field(default="", max_length=60)
    email: str = Field(default="", max_length=180)
    address: str = Field(default="", max_length=300)
    segment: str = Field(default="", max_length=120)
    responsible: str = Field(default="", max_length=180)
    status: str = Field(default="Ativo", max_length=40)
    notes: str = Field(default="", max_length=5_000)


class CustomerUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    customer_type: str | None = Field(default=None, max_length=60)
    document: str | None = Field(default=None, max_length=80)
    contact: str | None = Field(default=None, max_length=180)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=180)
    address: str | None = Field(default=None, max_length=300)
    segment: str | None = Field(default=None, max_length=120)
    responsible: str | None = Field(default=None, max_length=180)
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=5_000)


class SupplierCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    contact: str = Field(default="", max_length=180)
    phone: str = Field(default="", max_length=60)
    email: str = Field(default="", max_length=180)
    category: str = Field(default="", max_length=120)
    document: str = Field(default="", max_length=80)
    products: str = Field(default="", max_length=1_000)
    payment_terms: str = Field(default="", max_length=180)
    lead_time_days: str = Field(default="", max_length=20)
    status: str = Field(default="Ativo", max_length=40)
    notes: str = Field(default="", max_length=5_000)


class SupplierUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=180)
    contact: str | None = Field(default=None, max_length=180)
    phone: str | None = Field(default=None, max_length=60)
    email: str | None = Field(default=None, max_length=180)
    category: str | None = Field(default=None, max_length=120)
    document: str | None = Field(default=None, max_length=80)
    products: str | None = Field(default=None, max_length=1_000)
    payment_terms: str | None = Field(default=None, max_length=180)
    lead_time_days: str | None = Field(default=None, max_length=20)
    status: str | None = Field(default=None, max_length=40)
    notes: str | None = Field(default=None, max_length=5_000)


CUSTOMER_FIELD_MAP = {
    "name": "nome",
    "customer_type": "tipo",
    "document": "documento",
    "contact": "contato",
    "phone": "telefone",
    "email": "email",
    "address": "endereco",
    "segment": "segmento",
    "responsible": "responsavel",
    "status": "status",
    "notes": "observacoes",
}
SUPPLIER_FIELD_MAP = {
    "name": "nome",
    "contact": "contato",
    "phone": "telefone",
    "email": "email",
    "category": "categoria",
    "document": "documento",
    "products": "produtos",
    "payment_terms": "prazo_pagamento",
    "lead_time_days": "lead_time_dias",
    "status": "status",
    "notes": "observacoes",
}


def _mapped_values(payload: BaseModel, mapping: dict[str, str]) -> dict[str, str]:
    values = payload.model_dump(exclude_none=True)
    return {target: values[source] for source, target in mapping.items() if source in values}


def _relationship_error(exc: RelationshipError, *, not_found: bool = False) -> HTTPException:
    return HTTPException(status_code=404 if not_found else 400, detail=str(exc))


def _page_response(page: QueryPage) -> dict:
    return {
        "ok": True,
        "items": page.items,
        "count": len(page.items),
        "offset": page.offset,
        "limit": page.limit,
        "has_more": page.has_more,
        "next_offset": page.offset + len(page.items) if page.has_more else None,
    }


def _view_response(view) -> dict:
    return {
        **_page_response(view.page),
        "metrics": view.metrics,
        "filtered_count": view.filtered_count,
    }


@router.get("/customers/view")
async def customer_view(
    request: Request,
    search: str = "",
    status: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    count_matches: bool = False,
) -> dict:
    """Indicadores globais e página; filtros reproduzem a visualização web existente."""
    view = await controlled_read(
        request,
        lambda: request.app.state.relationship_service.list_customers_view(
            search,
            status=status,
            limit=limit,
            offset=offset,
            count_matches=count_matches,
        ),
    )
    return _view_response(view)


@router.get("/suppliers/view")
async def supplier_view(
    request: Request,
    search: str = "",
    status: str = "",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    count_matches: bool = False,
) -> dict:
    """Mesma transação de leitura para contagens e fornecedores da página."""
    view = await controlled_read(
        request,
        lambda: request.app.state.relationship_service.list_suppliers_view(
            search,
            status=status,
            limit=limit,
            offset=offset,
            count_matches=count_matches,
        ),
    )
    return _view_response(view)


@router.get("/customers")
def list_customers(
    request: Request,
    search: str = "",
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    status: str = "",
    customer_type: str = "",
    segment: str = "",
) -> dict:
    """Sem paginação explícita mantém a lista completa; count conta só itens retornados."""
    if limit is not None or "offset" in request.query_params or status or customer_type or segment:
        page = request.app.state.relationship_service.list_customers_page(
            search,
            limit=limit or 50,
            offset=offset,
            status=status,
            customer_type=customer_type,
            segment=segment,
        )
        return _page_response(page)
    items = request.app.state.relationship_service.list_customers(search)
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/customers", status_code=status.HTTP_201_CREATED)
def create_customer(payload: CustomerCreateRequest, request: Request) -> dict:
    try:
        item = request.app.state.relationship_service.save_customer(
            _mapped_values(payload, CUSTOMER_FIELD_MAP)
        )
    except RelationshipError as exc:
        raise _relationship_error(exc) from exc
    return {"ok": True, "item": item}


@router.patch("/customers/{customer_id}")
def update_customer(customer_id: str, payload: CustomerUpdateRequest, request: Request) -> dict:
    try:
        item = request.app.state.relationship_service.save_customer(
            _mapped_values(payload, CUSTOMER_FIELD_MAP),
            customer_id,
        )
    except RelationshipError as exc:
        raise _relationship_error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "item": item}


@router.delete("/customers/{customer_id}")
def delete_customer(customer_id: str, request: Request) -> dict:
    try:
        request.app.state.relationship_service.delete_customer(customer_id)
    except RelationshipError as exc:
        raise _relationship_error(exc, not_found=True) from exc
    return {"ok": True, "deleted": customer_id}


@router.get("/suppliers")
def list_suppliers(
    request: Request,
    search: str = "",
    limit: int | None = Query(default=None, ge=1, le=200),
    offset: int = Query(default=0, ge=0, le=2**31 - 1),
    status: str = "",
    category: str = "",
) -> dict:
    """Filtros ou limite optam pela página; consumidores antigos mantêm a lista completa."""
    if limit is not None or "offset" in request.query_params or status or category:
        page = request.app.state.relationship_service.list_suppliers_page(
            search, limit=limit or 50, offset=offset, status=status, category=category
        )
        return _page_response(page)
    items = request.app.state.relationship_service.list_suppliers(search)
    return {"ok": True, "items": items, "count": len(items)}


@router.post("/suppliers", status_code=status.HTTP_201_CREATED)
def create_supplier(payload: SupplierCreateRequest, request: Request) -> dict:
    try:
        item = request.app.state.relationship_service.save_supplier(
            _mapped_values(payload, SUPPLIER_FIELD_MAP)
        )
    except RelationshipError as exc:
        raise _relationship_error(exc) from exc
    return {"ok": True, "item": item}


@router.patch("/suppliers/{supplier_id}")
def update_supplier(supplier_id: str, payload: SupplierUpdateRequest, request: Request) -> dict:
    try:
        item = request.app.state.relationship_service.save_supplier(
            _mapped_values(payload, SUPPLIER_FIELD_MAP),
            supplier_id,
        )
    except RelationshipError as exc:
        raise _relationship_error(exc, not_found="nao encontrado" in str(exc).lower()) from exc
    return {"ok": True, "item": item}


@router.delete("/suppliers/{supplier_id}")
def delete_supplier(supplier_id: str, request: Request) -> dict:
    try:
        request.app.state.relationship_service.delete_supplier(supplier_id)
    except RelationshipError as exc:
        raise _relationship_error(exc, not_found=True) from exc
    return {"ok": True, "deleted": supplier_id}
