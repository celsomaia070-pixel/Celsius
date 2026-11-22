"""HTTP contracts for local chat, conversations and attachments."""

from __future__ import annotations

from typing import Annotated, Literal
from urllib.parse import quote, unquote

from fastapi import APIRouter, Header, HTTPException, Request, Response, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, field_validator
from starlette.concurrency import run_in_threadpool

from core.chat_attachments import AttachmentError
from core.chat_service import ChatBusyError, ChatNotFoundError
from core.response_budget import ReasoningEffort

router = APIRouter(prefix="/chat", tags=["chat"])


class MessageFeedbackRequest(BaseModel):
    rating: Literal["up", "down"] | None


class ChatMessageRequest(BaseModel):
    message: str = Field(min_length=1, max_length=20_000)
    conversation_id: str = ""
    attachment_ids: list[str] = Field(default_factory=list, max_length=10)
    model_id: str = ""
    reasoning_effort: ReasoningEffort = "medium"
    agent_mode: str = ""
    work_agents: list[str] = Field(default_factory=list)
    work_mode: bool = False
    work_approval_mode: Literal["ask", "approve_for_me", "full_access"] = "ask"
    request_id: str = Field(default="", max_length=80, pattern=r"^(?:[A-Za-z0-9_-]{12,80})?$")
    access_modules: list[str] = Field(default_factory=list, max_length=12)

    @field_validator("access_modules")
    @classmethod
    def validate_access_modules(cls, values: list[str]) -> list[str]:
        from core.module_access import ALL_ACCESS_NAMES

        if any(value not in ALL_ACCESS_NAMES for value in values):
            raise ValueError("Módulo de acesso não reconhecido.")
        return list(dict.fromkeys(values))


@router.get("/access-modules")
async def access_modules(request: Request) -> dict:
    from core.module_access_context import module_access_choices

    # Work manages permissions per request, even without the legacy
    # explicit-module-access rollout flag used by traditional chat.
    settings = request.app.state.settings
    workspace = request.query_params.get("workspace", "business")
    if workspace not in {"business", "education"}:
        raise HTTPException(status_code=422, detail="Espaço de trabalho inválido.")
    return {
        "ok": True,
        "enabled": True,
        "items": module_access_choices(settings, workspace=workspace),
    }


@router.get("/conversations")
async def list_conversations(
    request: Request, workspace: Literal["business", "education"] = "business"
) -> dict:
    items = await run_in_threadpool(
        request.app.state.chat_coordinator.list_conversations, workspace or ""
    )
    return {"ok": True, "items": items}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    request: Request,
    workspace: Literal["business", "education"] = "business",
) -> dict:
    try:
        conversation = await run_in_threadpool(
            request.app.state.chat_coordinator.get_conversation,
            conversation_id,
            workspace or "",
        )
    except ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "conversation": conversation}


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    request: Request,
    workspace: Literal["business", "education"] = "business",
) -> dict:
    try:
        deleted = await run_in_threadpool(
            request.app.state.chat_coordinator.delete_conversation, conversation_id, workspace
        )
    except ChatBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "deleted": conversation_id if deleted else ""}


@router.post("/attachments", status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    request: Request,
    filename: Annotated[str, Header(alias="X-Celsius-Filename")],
) -> dict:
    store = request.app.state.chat_coordinator.attachments
    clean_filename = unquote(filename)
    limit = store.max_bytes_for(clean_filename)
    declared_length = request.headers.get("Content-Length", "")
    if declared_length.isdigit() and int(declared_length) > limit:
        raise HTTPException(status_code=413, detail="Arquivo maior que o limite configurado.")

    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > limit:
            raise HTTPException(status_code=413, detail="Arquivo maior que o limite configurado.")
    try:
        attachment = store.save(clean_filename, bytes(content))
    except AttachmentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "attachment": attachment.public_dict()}


@router.get("/attachments/{attachment_id}")
async def download_attachment(attachment_id: str, request: Request) -> FileResponse:
    """Serve a file the assistant produced so the user can save it."""
    try:
        stored = request.app.state.chat_coordinator.outputs.get(attachment_id)
    except AttachmentError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    # The name comes from our own record, not the request, so it cannot be used
    # to inject headers; quoting keeps non-ASCII names readable to the browser.
    filename = quote(stored.name)
    return FileResponse(
        stored.path,
        media_type="application/octet-stream",
        filename=stored.name,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )


@router.get("/attachments/{attachment_id}/preview")
async def preview_attachment(attachment_id: str, request: Request, response: Response) -> dict:
    """Show a small, read-only Excel preview with the same owner check as download."""
    from core.web_api.spreadsheet_preview import (
        SpreadsheetPreviewError,
        preview_spreadsheet,
    )

    try:
        stored = request.app.state.chat_coordinator.outputs.get(attachment_id)
    except AttachmentError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if stored.path.suffix.lower() != ".xlsx":
        raise HTTPException(status_code=415, detail="Prévia disponível apenas para Excel.")
    try:
        result = await run_in_threadpool(preview_spreadsheet, stored.path, stored.name)
    except SpreadsheetPreviewError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    response.headers["Cache-Control"] = "private, no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return result


@router.post("/messages", status_code=status.HTTP_202_ACCEPTED)
async def send_message(payload: ChatMessageRequest, request: Request) -> dict:
    user = getattr(request.state, "current_user", None)
    if not payload.work_mode and (payload.access_modules or payload.work_approval_mode != "ask"):
        raise HTTPException(
            status_code=400,
            detail="A autonomia e os modulos da tela so valem no Work. No chat tradicional, use acesse seguido do modulo.",
        )
    try:
        job = await run_in_threadpool(
            request.app.state.chat_coordinator.submit,
            message=payload.message,
            conversation_id=payload.conversation_id,
            attachment_ids=payload.attachment_ids,
            model_id=payload.model_id,
            reasoning_effort=payload.reasoning_effort,
            agent_mode=payload.agent_mode,
            work_agents=payload.work_agents,
            work_mode=payload.work_mode,
            work_approval_mode=payload.work_approval_mode,
            access_modules=payload.access_modules,
            request_id=payload.request_id,
            access_identity=str(getattr(user, "id", "") or ""),
        )
    except ChatBusyError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (AttachmentError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "job": job}


@router.post("/conversations/{conversation_id}/messages/{message_id}/feedback")
async def rate_message(
    conversation_id: str,
    message_id: str,
    payload: MessageFeedbackRequest,
    request: Request,
    workspace: Literal["business", "education"] = "business",
) -> dict:
    """Voto privado no histórico local; não envia resposta nem dados a terceiros."""
    coordinator = request.app.state.chat_coordinator
    try:
        conversation = await run_in_threadpool(
            coordinator.get_conversation, conversation_id, workspace
        )
        if not any(message.get("id") == message_id for message in conversation.get("messages", [])):
            raise HTTPException(status_code=404, detail="Resposta não encontrada nesta conta.")
        # As verificações de proprietário ocorrem no ConversationManager.
        message = await run_in_threadpool(
            coordinator.conversations.rate_assistant_message,
            conversation_id,
            message_id,
            payload.rating,
        )
    except (ChatNotFoundError, ValueError, PermissionError) as exc:
        raise HTTPException(status_code=404, detail="Resposta não encontrada nesta conta.") from exc
    if message is None:
        raise HTTPException(status_code=404, detail="Resposta não encontrada nesta conta.")
    return {
        "ok": True,
        "message_id": message["id"],
        "rating": message["metadata"].get("user_rating"),
    }


@router.get("/jobs/{job_id}")
async def get_job(job_id: str, request: Request) -> dict:
    try:
        job = await run_in_threadpool(request.app.state.chat_coordinator.get_job, job_id)
    except ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "job": job}


@router.post("/jobs/{job_id}/cancel")
async def cancel_job(job_id: str, request: Request) -> dict:
    try:
        job = await run_in_threadpool(request.app.state.chat_coordinator.cancel, job_id)
    except ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"ok": True, "job": job}
