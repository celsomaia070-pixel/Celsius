"""Authentication endpoints for multi-user login, registration, and token management."""

from __future__ import annotations

from typing import Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from core.users import User, UserRole

router = APIRouter(prefix="/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str
    password: str
    display_name: str = ""
    module_permissions: dict[str, list[str]] | None = None


class LoginRequest(BaseModel):
    email: str
    password: str
    device_name: str = Field(default="Navegador", max_length=80)


class RefreshRequest(BaseModel):
    refresh_token: str = ""


class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str


class UpdateUserRequest(BaseModel):
    display_name: str | None = None
    role: str | None = None
    is_active: bool | None = None
    module_permissions: dict[str, list[str]] | None = None


class UpdateProfileRequest(BaseModel):
    display_name: str | None = None
    avatar_url: str | None = None


class DeviceNameRequest(BaseModel):
    label: str = Field(min_length=1, max_length=80)


class UserResponse(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    is_active: bool
    created_at: str
    updated_at: str
    last_login: str
    avatar_url: str
    module_permissions: dict[str, list[str]]
    module_permissions_version: int


def _user_to_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        role=user.role.value,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        last_login=user.last_login,
        avatar_url=user.avatar_url,
        module_permissions=user.module_permissions,
        module_permissions_version=user.module_permissions_version,
    )


async def get_current_user(request: Request) -> User:
    from core.web_api.auth import request_token

    token = request_token(request)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticacao nao fornecido.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    from core.web_api.auth import resolve_account

    user = await run_in_threadpool(resolve_account, request.app, token)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token invalido ou expirado.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return cast(User, user)


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != UserRole.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito a administradores.",
        )
    return user


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(body: RegisterRequest, request: Request) -> UserResponse:
    service = request.app.state.user_service
    if await run_in_threadpool(service.has_registered_users):
        await require_admin(await get_current_user(request))
    else:
        from core.web_api.auth import credential_is_valid, request_token

        if not credential_is_valid(
            request_token(request),
            access_token=request.app.state.access_token,
            sessions=request.app.state.browser_sessions,
        ):
            raise HTTPException(
                status_code=401, detail="Abra o Celsius neste computador ou use o pareamento."
            )
    try:
        user = await run_in_threadpool(
            service.register,
            email=body.email,
            password=body.password,
            display_name=body.display_name,
            module_permissions=body.module_permissions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _user_to_response(user)


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    service = request.app.state.user_service
    try:
        tokens = await run_in_threadpool(
            service.authenticate,
            email=body.email,
            password=body.password,
            client_key=request.client.host if request.client else "unknown",
            device_name=body.device_name,
        )
    except ValueError as exc:
        status_code = 429 if "Muitas tentativas" in str(exc) else 401
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc
    response.set_cookie(
        "access_token",
        tokens.access_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        max_age=tokens.expires_in,
        path="/",
    )
    response.set_cookie(
        "refresh_token",
        tokens.refresh_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        max_age=30 * 24 * 60 * 60,
        path=f"{request.app.state.api_prefix}/auth"
        if hasattr(request.app.state, "api_prefix")
        else "/api/v1/auth",
    )
    return {
        "access_token": tokens.access_token,
        "token_type": tokens.token_type,
        "expires_in": tokens.expires_in,
        "device_id": tokens.device_id,
    }


@router.post("/refresh")
async def refresh_token(
    request: Request, response: Response, body: RefreshRequest | None = None
) -> dict[str, Any]:
    service = request.app.state.user_service
    try:
        refresh_value = (body.refresh_token if body else "") or request.cookies.get(
            "refresh_token", ""
        )
        tokens = await run_in_threadpool(service.refresh, refresh_value)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    response.set_cookie(
        "access_token",
        tokens.access_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        max_age=tokens.expires_in,
        path="/",
    )
    response.set_cookie(
        "refresh_token",
        tokens.refresh_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="strict",
        max_age=30 * 24 * 60 * 60,
        path="/api/v1/auth",
    )
    return {
        "access_token": tokens.access_token,
        "token_type": tokens.token_type,
        "expires_in": tokens.expires_in,
        "device_id": tokens.device_id,
    }


@router.post("/logout")
async def logout(
    request: Request, response: Response, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    from core.web_api.auth import request_token

    token = request_token(request)
    if token:
        await run_in_threadpool(request.app.state.user_service.logout, token)
        await run_in_threadpool(request.app.state.browser_sessions.revoke, token)
    request.app.state.browser_sessions.revoke(request.cookies.get("celsius_session", ""))
    response.delete_cookie("access_token", path="/")
    response.delete_cookie("refresh_token", path="/api/v1/auth")
    response.delete_cookie("celsius_session", path="/")
    return {"ok": True}


@router.get("/me", response_model=UserResponse)
async def get_me(user: User = Depends(get_current_user)) -> UserResponse:
    return _user_to_response(user)


@router.put("/me/password")
async def change_my_password(
    body: ChangePasswordRequest, request: Request, user: User = Depends(get_current_user)
) -> dict[str, Any]:
    try:
        await run_in_threadpool(
            request.app.state.user_service.change_password,
            user.id,
            body.old_password,
            body.new_password,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.put("/me", response_model=UserResponse)
async def update_me(
    body: UpdateProfileRequest, request: Request, user: User = Depends(get_current_user)
) -> UserResponse:
    try:
        user = await run_in_threadpool(
            request.app.state.user_service.update_user,
            user.id,
            display_name=body.display_name,
            avatar_url=body.avatar_url,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _user_to_response(user)


@router.get("/users", response_model=list[UserResponse])
async def list_users(request: Request, admin: User = Depends(require_admin)) -> list[UserResponse]:
    users = await run_in_threadpool(request.app.state.user_service.list_users)
    return [_user_to_response(u) for u in users]


@router.get("/devices")
async def list_my_devices(
    request: Request, all_accounts: bool = False, user: User = Depends(get_current_user)
) -> dict:
    from core.web_api.auth import request_token

    service = request.app.state.user_service
    devices = await run_in_threadpool(
        service.device_store.list_devices, user.id, all_accounts=all_accounts
    )
    token = request_token(request)
    current = await run_in_threadpool(service.device_identifier, token)
    if not current:
        paired = await run_in_threadpool(
            service.device_store.validate_credential, token, purpose="browser"
        )
        current = paired["id"] if paired else ""
    for item in devices:
        item["current"] = item["id"] == current
    return {"ok": True, "items": devices}


@router.delete("/devices/{device_id}")
async def revoke_device(
    device_id: str, request: Request, response: Response, user: User = Depends(get_current_user)
) -> dict:
    from core.web_api.auth import request_token

    token = request_token(request)
    current = await run_in_threadpool(request.app.state.user_service.device_identifier, token)
    if not current:
        row = await run_in_threadpool(
            request.app.state.user_service.device_store.validate_credential,
            token,
            purpose="browser",
        )
        current = row["id"] if row else ""
    changed = await run_in_threadpool(
        request.app.state.user_service.device_store.revoke, device_id, user.id
    )
    if not changed:
        raise HTTPException(status_code=404, detail="Dispositivo não encontrado ou já revogado.")
    if current == device_id:
        response.delete_cookie("access_token", path="/")
        response.delete_cookie("refresh_token", path="/api/v1/auth")
        response.delete_cookie("celsius_session", path="/")
    return {"ok": True}


@router.patch("/devices/{device_id}")
async def rename_device(
    device_id: str,
    body: DeviceNameRequest,
    request: Request,
    user: User = Depends(get_current_user),
) -> dict:
    changed = await run_in_threadpool(
        request.app.state.user_service.device_store.rename, device_id, user.id, body.label
    )
    if not changed:
        raise HTTPException(status_code=404, detail="Dispositivo não encontrado.")
    return {"ok": True}


@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str, request: Request, admin: User = Depends(require_admin)
) -> UserResponse:
    user = await run_in_threadpool(request.app.state.user_service.get_user, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Usuario nao encontrado.")
    return _user_to_response(user)


@router.put("/users/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: str,
    body: UpdateUserRequest,
    request: Request,
    admin: User = Depends(require_admin),
) -> UserResponse:
    role = None
    if body.role:
        try:
            role = UserRole(body.role)
        except ValueError:
            raise HTTPException(status_code=400, detail="Role invalida.") from None
    try:
        user = await run_in_threadpool(
            request.app.state.user_service.update_user,
            user_id,
            display_name=body.display_name,
            role=role,
            is_active=body.is_active,
            module_permissions=body.module_permissions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _user_to_response(user)


@router.delete("/users/{user_id}")
async def delete_user(
    user_id: str, request: Request, admin: User = Depends(require_admin)
) -> dict[str, Any]:
    ok = await run_in_threadpool(request.app.state.user_service.delete_user, user_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Usuario nao encontrado.")
    return {"ok": True}
