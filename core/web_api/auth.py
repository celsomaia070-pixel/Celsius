"""Authentication helpers shared by HTTP and WebSocket endpoints."""

from __future__ import annotations

import contextlib
import secrets
import threading
import time

from fastapi import Request, WebSocket

from core.mobile_access import rotate_mobile_token


class BrowserSessionStore:
    """Short-lived browser sessions bootstrapped by one-time pairing codes."""

    def __init__(
        self,
        *,
        pairing_ttl_seconds: int = 120,
        session_ttl_seconds: int = 12 * 60 * 60,
        max_sessions: int = 32,
        device_store=None,
    ) -> None:
        self.pairing_ttl_seconds = max(30, pairing_ttl_seconds)
        self.session_ttl_seconds = max(300, session_ttl_seconds)
        self.max_sessions = max(1, max_sessions)
        self._pairing_codes: dict[str, float] = {}
        self._sessions: dict[str, float] = {}
        self._lock = threading.RLock()
        self.device_store = device_store

    def issue_pairing_code(self, *, owner_id="local", auth_version=0) -> str:
        if self.device_store is not None:
            return self.device_store.issue_pairing(
                owner_id,
                auth_version,
                purpose="browser",
                ttl=self.pairing_ttl_seconds,
                session_ttl=self.session_ttl_seconds,
                label="Navegador pareado",
            )
        with self._lock:
            self._purge()
            code = secrets.token_urlsafe(24)
            self._pairing_codes[code] = time.monotonic() + self.pairing_ttl_seconds
            return code

    def exchange_pairing_code(self, code: str) -> str | None:
        if self.device_store is not None:
            return self.device_store.exchange_pairing(code, purpose="browser") or None
        with self._lock:
            self._purge()
            expires_at = self._pairing_codes.pop(code, None)
            if expires_at is None or expires_at <= time.monotonic():
                return None
            return self.issue_session()

    def issue_session(self, *, owner_id="local", auth_version=0) -> str:
        if self.device_store is not None:
            return (
                self.exchange_pairing_code(
                    self.issue_pairing_code(owner_id=owner_id, auth_version=auth_version)
                )
                or ""
            )
        with self._lock:
            self._purge()
            while len(self._sessions) >= self.max_sessions:
                oldest = min(self._sessions, key=lambda token: self._sessions[token])
                self._sessions.pop(oldest, None)
            token = secrets.token_urlsafe(32)
            self._sessions[token] = time.monotonic() + self.session_ttl_seconds
            return token

    def is_valid(self, token: str) -> bool:
        if self.device_store is not None:
            return bool(self.device_store.validate_credential(token, purpose="browser"))
        if not token:
            return False
        with self._lock:
            self._purge()
            expires_at = self._sessions.get(token)
            return bool(expires_at and expires_at > time.monotonic())

    def revoke(self, token: str) -> None:
        if self.device_store is not None:
            self.device_store.revoke_credential(token, purpose="browser")
            return
        with self._lock:
            self._sessions.pop(token, None)

    def revoke_all(self) -> None:
        if self.device_store is not None:
            self.device_store.revoke_pairing_devices()
            return
        with self._lock:
            self._sessions.clear()
            self._pairing_codes.clear()

    def _purge(self) -> None:
        now = time.monotonic()
        self._pairing_codes = {
            code: expires for code, expires in self._pairing_codes.items() if expires > now
        }
        self._sessions = {
            token: expires for token, expires in self._sessions.items() if expires > now
        }


def resolve_access_token(settings) -> str:
    """Reuse the pairing identity, rotating it when stale or absent."""

    existing_token = (settings.mobile.pairing_token or "").strip()
    token = rotate_mobile_token(settings, current=existing_token)
    changed = token != existing_token
    if changed:
        settings.mobile.pairing_token = token
        with contextlib.suppress(OSError):
            settings.save_local_preferences()
    return token


def request_token(request: Request) -> str:
    authorization = request.headers.get("Authorization", "")
    if authorization:
        scheme, _, value = authorization.partition(" ")
        return value.strip() if scheme.casefold() == "bearer" else ""
    return (
        request.cookies.get("access_token", "") or request.cookies.get("celsius_session", "")
    ).strip()


def websocket_token(websocket: WebSocket) -> str:
    authorization = websocket.headers.get("Authorization", "")
    if authorization:
        scheme, _, value = authorization.partition(" ")
        return value.strip() if scheme.casefold() == "bearer" else ""
    return (
        websocket.cookies.get("access_token", "") or websocket.cookies.get("celsius_session", "")
    ).strip()


def resolve_account(app, token):
    user = app.state.user_service.validate_token(token) if token else None
    if user:
        return user
    store = app.state.user_service.device_store
    record = store.validate_credential(token, purpose="browser") if token else None
    if record and record["owner_id"] != "local":
        return app.state.user_service.get_user(record["owner_id"])
    return None


def device_guard_for_token(app, token):
    guard = app.state.user_service.device_guard(token)
    if guard is not None:
        return guard
    return lambda: bool(
        app.state.user_service.device_store.validate_credential(token, purpose="browser")
    )


def token_matches(candidate: str, expected: str) -> bool:
    return bool(candidate and expected and secrets.compare_digest(candidate, expected))


def credential_is_valid(
    candidate: str,
    *,
    access_token: str,
    sessions: BrowserSessionStore,
) -> bool:
    return token_matches(candidate, access_token) or sessions.is_valid(candidate)
