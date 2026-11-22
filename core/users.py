"""Multi-user authentication and authorization for Celsius."""

from __future__ import annotations

import hashlib
import logging
import secrets
import threading
import time
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.account_permissions import (
    PERMISSIONS_VERSION,
    decode_permissions_record,
    full_local_permissions,
    validate_permissions,
)
from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json, locked_path, read_json
from core.legacy_storage import legacy_signature

logger = logging.getLogger(__name__)

_HASH_ITERATIONS = 260_000
_SALT_BYTES = 16
_TOKEN_EXPIRY_HOURS = 24
_REFRESH_EXPIRY_DAYS = 30
_TOKEN_KEY_PREFIX = "sha256:"
_LOGIN_WINDOW_SECONDS = 5 * 60
_LOGIN_MAX_FAILURES = 5


class UserRole(str, Enum):
    ADMIN = "admin"
    MANAGER = "manager"
    USER = "user"
    VIEWER = "viewer"


@dataclass
class User:
    id: str
    email: str
    display_name: str
    password_hash: str
    salt: str
    role: UserRole = UserRole.USER
    is_active: bool = True
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    last_login: str = ""
    avatar_url: str = ""
    sidebar_preferences: dict[str, Any] = field(default_factory=dict)
    module_permissions: dict[str, list[str]] = field(default_factory=dict)
    auth_version: int = 0
    module_permissions_version: int = PERMISSIONS_VERSION

    def to_public_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("password_hash", None)
        d.pop("salt", None)
        d.pop("auth_version", None)
        return d


@dataclass(frozen=True)
class AuthToken:
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = _TOKEN_EXPIRY_HOURS * 3600
    device_id: str = ""


def _hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    if salt is None:
        salt = secrets.token_hex(_SALT_BYTES)
    key = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        bytes.fromhex(salt),
        _HASH_ITERATIONS,
    )
    return key.hex(), salt


def _generate_id() -> str:
    return secrets.token_hex(12)


def _generate_token() -> str:
    return secrets.token_urlsafe(48)


def _token_key(token: str) -> str:
    """Return the non-reversible key persisted for a bearer token."""
    digest = hashlib.sha256(str(token).encode("utf-8")).hexdigest()
    return f"{_TOKEN_KEY_PREFIX}{digest}"


class UserService:
    """Manages user registration, authentication, and session tokens."""

    def __init__(self, data_dir: Path | None = None):
        from core.settings import get_settings

        self._data_dir = Path(data_dir or get_settings().data_dir)
        self._users_dir = self._data_dir / "users"
        self._users_dir.mkdir(parents=True, exist_ok=True)
        self._tokens_file = self._data_dir / "auth_tokens.json"
        self._lock = threading.RLock()
        self._persisted_tokens: dict[str, dict[str, Any]] = {}
        self._users_cache: dict[str, User] = {}
        self._tokens_cache: dict[str, dict[str, Any]] = {}
        self._login_failures: dict[str, list[float]] = {}
        from core.device_access import DeviceAccessStore

        self.device_store = DeviceAccessStore(
            self._data_dir,
            owner_resolver=self.get_user,
            local_allowed=lambda: not self.has_registered_users(),
        )
        self._load_all()

    def _users_file(self, user_id: str) -> Path:
        return validate_managed_path(self._users_dir / f"{user_id}.json", data_root=self._users_dir)

    def _load_all(self) -> None:
        with self._lock:
            self._users_cache.clear()
            for f in self._users_dir.glob("*.json"):
                try:
                    data = read_json(f, None)
                    if data and not data.get("_deleted"):
                        data.pop("_audit", None)
                        data = decode_permissions_record(data)
                        data["role"] = UserRole(data.get("role", "user"))
                        self._users_cache[data["id"]] = User(**data)
                except Exception as exc:
                    logger.warning("Falha ao carregar conta %s (%s)", f.stem, type(exc).__name__)
            raw_tokens = read_json(self._tokens_file, {})
            if isinstance(raw_tokens, dict):
                migrated = False
                protected: dict[str, dict[str, Any]] = {}
                for token, metadata in raw_tokens.items():
                    key = token if token.startswith(_TOKEN_KEY_PREFIX) else _token_key(token)
                    migrated = migrated or key != token
                    if isinstance(metadata, dict):
                        protected[key] = metadata
                self._tokens_cache = protected
                self._persisted_tokens = deepcopy(raw_tokens)
                if migrated:
                    self._save_tokens()
            self._token_signature = legacy_signature(self._tokens_file)

    def _save_user(
        self,
        user: User,
        *,
        authorization_change: bool = False,
        password_change: bool = False,
        already_locked: bool = False,
        operation: str = "save_profile",
    ) -> None:
        path = self._users_file(user.id)
        # O lock de arquivo do Windows não é reentrante, mesmo com RLock em Python.
        with nullcontext() if already_locked else locked_path(path):
            previous = read_json(path, None)
            if previous and previous.get("_deleted"):
                raise ValueError("Conta removida; não é permitido restaurar um perfil antigo.")
            # Um login/ajuste de perfil antigo não pode restaurar permissões revogadas.
            if previous and not authorization_change:
                user.role = UserRole(previous["role"])
                user.is_active = previous["is_active"]
                user.module_permissions = deepcopy(previous.get("module_permissions", {}))
                user.module_permissions_version = previous.get("module_permissions_version", 0)
            if previous and not password_change:
                user.password_hash = previous["password_hash"]
                user.salt = previous["salt"]
            previous_version = (previous or {}).get("auth_version", 0)
            revoke_sessions = password_change or (
                authorization_change
                and previous is not None
                and user.is_active != previous["is_active"]
            )
            user.auth_version = previous_version + int(revoke_sessions)
            from core.transaction_audit import account_event

            payload = {**asdict(user), "_audit": account_event(previous, operation)}
            atomic_write_json(path, payload)

    def _save_tokens(self) -> None:
        with locked_path(self._tokens_file):
            merged = read_json(self._tokens_file, {})
            for key in self._persisted_tokens.keys() - self._tokens_cache.keys():
                merged.pop(key, None)
            for key, value in self._tokens_cache.items():
                if self._persisted_tokens.get(key) != value:
                    merged[key] = value
            atomic_write_json(self._tokens_file, merged)
            self._tokens_cache = merged
            self._persisted_tokens = deepcopy(merged)
            self._token_signature = legacy_signature(self._tokens_file)

    def _refresh_tokens(self) -> None:
        signature = legacy_signature(self._tokens_file)
        if signature != self._token_signature:
            self._tokens_cache = read_json(self._tokens_file, {})
            self._persisted_tokens = deepcopy(self._tokens_cache)
            self._token_signature = signature

    def register(
        self,
        email: str,
        password: str,
        display_name: str = "",
        role: UserRole = UserRole.USER,
        module_permissions: dict[str, list[str]] | None = None,
    ) -> User:
        email = email.strip().lower()
        if not email or not password:
            raise ValueError("Email e senha sao obrigatorios.")
        if len(password) < 8:
            raise ValueError("A senha deve ter no minimo 8 caracteres.")
        with self._lock, locked_path(self._users_dir / "registry"):
            self._load_all()
            if self.has_registered_users() and not self._users_cache:
                raise ValueError("Cadastro de contas ilegível; restaure a base antes de registrar.")
            for u in self._users_cache.values():
                if u.email == email:
                    raise ValueError("Ja existe um usuario com este email.")
            is_first_user = not self._users_cache
            effective_role = UserRole.ADMIN if is_first_user else role
            grants = validate_permissions(
                module_permissions
                if module_permissions is not None
                else full_local_permissions()
                if is_first_user
                else {}
            )
            password_hash, salt = _hash_password(password)
            user = User(
                id=_generate_id(),
                email=email,
                display_name=display_name or email.split("@")[0],
                password_hash=password_hash,
                salt=salt,
                role=effective_role,
                module_permissions=grants,
            )
            self._save_user(user, operation="register")
            self._users_cache[user.id] = user
        logger.info("Conta registrada: %s", user.id)
        self._audit_user_change(user, "register")
        return user

    def authenticate(
        self, email: str, password: str, *, client_key: str = "", device_name: str = "Navegador"
    ) -> AuthToken:
        email = email.strip().lower()
        attempt_key = f"{client_key.strip()}:{email}"
        with self._lock:
            self._load_all()
            now_monotonic = time.monotonic()
            failures = [
                value
                for value in self._login_failures.get(attempt_key, ())
                if now_monotonic - value < _LOGIN_WINDOW_SECONDS
            ]
            self._login_failures[attempt_key] = failures
            if len(failures) >= _LOGIN_MAX_FAILURES:
                raise ValueError("Muitas tentativas. Aguarde alguns minutos e tente novamente.")
            user = None
            for u in self._users_cache.values():
                if u.email == email:
                    user = u
                    break
            if user is None or not user.is_active:
                failures.append(now_monotonic)
                raise ValueError("Credenciais invalidas.")
            computed_hash, _ = _hash_password(password, user.salt)
            if not secrets.compare_digest(computed_hash, user.password_hash):
                failures.append(now_monotonic)
                raise ValueError("Credenciais invalidas.")
            self._login_failures.pop(attempt_key, None)
            user.last_login = datetime.now(timezone.utc).isoformat()
            user.updated_at = user.last_login
            # Uma rotação concorrente não pode emitir sessão válida com a senha antiga.
            verified_hash = user.password_hash
            self._save_user(user, operation="login")
            if user.password_hash != verified_hash or not user.is_active:
                raise ValueError("Credenciais alteradas; autentique novamente.")
            access = _generate_token()
            refresh = _generate_token()
            session_id = self.device_store.register_account(user, refresh, label=device_name)
            now = datetime.now(timezone.utc)
            self._tokens_cache[_token_key(access)] = {
                "user_id": user.id,
                "auth_version": user.auth_version,
                "type": "access",
                "session_id": session_id,
                "device_version": 1,
                "expires_at": (now + timedelta(hours=_TOKEN_EXPIRY_HOURS)).isoformat(),
            }
            self._tokens_cache[_token_key(refresh)] = {
                "user_id": user.id,
                "auth_version": user.auth_version,
                "type": "refresh",
                "session_id": session_id,
                "device_version": 1,
                "expires_at": (now + timedelta(days=_REFRESH_EXPIRY_DAYS)).isoformat(),
            }
            self._save_tokens()
        return AuthToken(access_token=access, refresh_token=refresh, device_id=session_id)

    def refresh(self, refresh_token: str) -> AuthToken:
        with self._lock:
            self._refresh_tokens()
            refresh_key = _token_key(refresh_token)
            token_data = self._tokens_cache.get(refresh_key)
            if not token_data or token_data.get("type") != "refresh":
                raise ValueError("Refresh token invalido.")
            expires_at = datetime.fromisoformat(token_data["expires_at"])
            if datetime.now(timezone.utc) > expires_at:
                self._tokens_cache.pop(refresh_key, None)
                self._save_tokens()
                raise ValueError("Refresh token expirado.")
            user = self.get_user(token_data["user_id"])
            if not user or not user.is_active:
                raise ValueError("Usuario invalido ou inativo.")
            if token_data.get("auth_version", 0) != user.auth_version:
                raise ValueError("Refresh token invalido; autentique novamente.")
            session_id = str(token_data.get("session_id") or "")
            if (
                type(token_data.get("device_version")) is not int
                or token_data.get("device_version") != 1
                or not self.device_store.validate_account(session_id, user)
            ):
                raise ValueError("Dispositivo não registrado, revogado ou expirado.")
            access = _generate_token()
            new_refresh = _generate_token()
            self.device_store.rotate_refresh(session_id, user, refresh_token, new_refresh)
            for key, item in list(self._tokens_cache.items()):
                same_user = item.get("user_id") == user.id
                same_session = session_id and item.get("session_id") == session_id
                legacy_session = not session_id and same_user and not item.get("session_id")
                if same_session or legacy_session:
                    self._tokens_cache.pop(key, None)
            now = datetime.now(timezone.utc)
            self._tokens_cache[_token_key(access)] = {
                "user_id": user.id,
                "auth_version": user.auth_version,
                "type": "access",
                "session_id": session_id,
                "device_version": 1,
                "expires_at": (now + timedelta(hours=_TOKEN_EXPIRY_HOURS)).isoformat(),
            }
            self._tokens_cache[_token_key(new_refresh)] = {
                "user_id": user.id,
                "auth_version": user.auth_version,
                "type": "refresh",
                "session_id": session_id,
                "device_version": 1,
                "expires_at": (now + timedelta(days=_REFRESH_EXPIRY_DAYS)).isoformat(),
            }
            self._save_tokens()
        return AuthToken(access_token=access, refresh_token=new_refresh, device_id=session_id)

    def validate_token(self, token: str) -> User | None:
        with self._lock:
            self._refresh_tokens()
            token_key = _token_key(token)
            token_data = self._tokens_cache.get(token_key)
            if not token_data or token_data.get("type") != "access":
                return None
            expires_at = datetime.fromisoformat(token_data["expires_at"])
            if datetime.now(timezone.utc) > expires_at:
                self._tokens_cache.pop(token_key, None)
                return None
            user = self.get_user(token_data["user_id"])
            if (
                user
                and user.is_active
                and token_data.get("auth_version", 0) == user.auth_version
                and type(token_data.get("device_version")) is int
                and token_data["device_version"] == 1
                and self.device_store.validate_account(
                    str(token_data.get("session_id") or ""), user
                )
            ):
                return user
        return None

    def logout(self, token: str) -> None:
        with self._lock:
            self._refresh_tokens()
            token_data = self._tokens_cache.get(_token_key(token))
            if token_data is None:
                return
            user_id = token_data.get("user_id")
            session_id = token_data.get("session_id")
            if session_id:
                self.device_store.revoke_session(session_id, user_id)
            for key, item in list(self._tokens_cache.items()):
                same_session = session_id and item.get("session_id") == session_id
                legacy_session = not session_id and item.get("user_id") == user_id
                if same_session or legacy_session:
                    self._tokens_cache.pop(key, None)
            self._save_tokens()

    def device_guard(self, token: str):
        with self._lock:
            self._refresh_tokens()
            record = self._tokens_cache.get(_token_key(token))
            if (
                not record
                or type(record.get("device_version")) is not int
                or record.get("device_version") != 1
            ):
                return None
            record = dict(record)
            user = self.get_user(record["user_id"])
        if not user:
            return lambda: False
        return lambda: (
            datetime.now(timezone.utc) < datetime.fromisoformat(record["expires_at"])
            and self.device_store.validate_account(str(record.get("session_id") or ""), user)
        )

    def device_identifier(self, token: str) -> str:
        with self._lock:
            self._refresh_tokens()
            row = self._tokens_cache.get(_token_key(token), {})
            return (
                str(row.get("session_id") or "")
                if type(row.get("device_version")) is int and row.get("device_version") == 1
                else ""
            )

    def get_user(self, user_id: str) -> User | None:
        with self._lock:
            try:
                raw = read_json(self._users_file(user_id), None)
                if raw is None or raw.get("id") != user_id or raw.get("_deleted"):
                    return None
                raw.pop("_audit", None)
                raw = decode_permissions_record(raw)
                raw["role"] = UserRole(raw.get("role", "user"))
                user = User(**raw)
            except (OSError, ValueError, TypeError):
                return None
            self._users_cache[user_id] = user
            return user

    def get_user_by_email(self, email: str) -> User | None:
        email = email.strip().lower()
        for u in self._users_cache.values():
            if u.email == email:
                return u
        return None

    def list_users(self) -> list[User]:
        with self._lock:
            return [
                user
                for path in self._users_dir.glob("*.json")
                if (user := self.get_user(path.stem)) is not None
            ]

    def has_registered_users(self) -> bool:
        return next(self._users_dir.glob("*.json"), None) is not None

    def update_user(
        self,
        user_id: str,
        *,
        display_name: str | None = None,
        role: UserRole | None = None,
        is_active: bool | None = None,
        avatar_url: str | None = None,
        module_permissions: dict[str, list[str]] | None = None,
    ) -> User:
        with self._lock, locked_path(self._users_file(user_id)):
            user = self.get_user(user_id)
            if user is None:
                raise ValueError("Usuario nao encontrado.")
            user = deepcopy(user)
            if display_name is not None:
                user.display_name = display_name
            if role is not None:
                user.role = role
            if is_active is not None:
                user.is_active = is_active
            if avatar_url is not None:
                user.avatar_url = avatar_url
            if module_permissions is not None:
                user.module_permissions = validate_permissions(module_permissions)
                user.module_permissions_version = PERMISSIONS_VERSION
            user.updated_at = datetime.now(timezone.utc).isoformat()
            self._save_user(
                user,
                authorization_change=True,
                already_locked=True,
                operation="update_permissions",
            )
            self._users_cache[user_id] = user
        self._audit_user_change(user, "update_permissions")
        return user

    def _audit_user_change(self, user: User, operation: str) -> None:
        from types import SimpleNamespace

        from core.store_audit import record_write

        # Só estado de autorização; senha, salt, email e perfil não entram no log.
        record_write(
            SimpleNamespace(data_dir=self._data_dir),
            "accounts",
            operation,
            "committed",
            value={
                "id": user.id,
                "role": user.role.value,
                "active": user.is_active,
                "permissions": user.module_permissions,
                "permissions_version": user.module_permissions_version,
            },
        )

    def update_sidebar_preferences(self, user_id: str, changes: dict[str, Any]) -> User:
        """Merge personal workspace preferences without changing other users."""
        with self._lock:
            user = self._users_cache.get(user_id)
            if user is None:
                raise ValueError("Usuario nao encontrado.")
            preferences = dict(user.sidebar_preferences)
            visibility = changes.get("sidebar_visible")
            preferences.update(changes)
            if visibility is not None:
                preferences["sidebar_visible"] = {
                    **user.sidebar_preferences.get("sidebar_visible", {}),
                    **visibility,
                }
            previous = user.sidebar_preferences
            user.sidebar_preferences = preferences
            try:
                self._save_user(user)
            except BaseException:
                user.sidebar_preferences = previous
                raise
        return user

    def change_password(self, user_id: str, old_password: str, new_password: str) -> None:
        if len(new_password) < 8:
            raise ValueError("A nova senha deve ter no minimo 8 caracteres.")
        with self._lock, locked_path(self._users_file(user_id)):
            user = self.get_user(user_id)
            if user is None:
                raise ValueError("Usuario nao encontrado.")
            computed_hash, _ = _hash_password(old_password, user.salt)
            if not secrets.compare_digest(computed_hash, user.password_hash):
                raise ValueError("Senha atual incorreta.")
            user = deepcopy(user)
            new_hash, new_salt = _hash_password(new_password)
            user.password_hash = new_hash
            user.salt = new_salt
            user.updated_at = datetime.now(timezone.utc).isoformat()
            self._save_user(
                user, password_change=True, already_locked=True, operation="change_password"
            )
            # Password rotation is a security boundary: every browser and
            # companion must authenticate again with the new password.
            self._remove_user_tokens(user_id)

        self._audit_user_change(user, "change_password")

    def delete_user(self, user_id: str) -> bool:
        from core.transaction_audit import account_event

        path = self._users_file(user_id)
        with self._lock, locked_path(path):
            user = self.get_user(user_id)
            if user is None:
                return False
            previous = read_json(path, None)
            # Mantém somente o identificador e o diário: exclusão e evento são um único replace.
            atomic_write_json(
                path,
                {"id": user_id, "_deleted": True, "_audit": account_event(previous, "delete_user")},
            )
            self._users_cache.pop(user_id, None)
            self._remove_user_tokens(user_id)
        logger.info("Conta removida: %s", user_id)
        self._audit_user_change(user, "delete_user")
        return True

    def _remove_user_tokens(self, user_id: str) -> None:
        try:
            self._refresh_tokens()
            for token, data in list(self._tokens_cache.items()):
                if data.get("user_id") == user_id:
                    self._tokens_cache.pop(token, None)
            self._save_tokens()
        except (OSError, ValueError, TypeError):
            # A versão da conta/exclusão já invalida os tokens mesmo em outro processo.
            logger.warning("Limpeza de sessões adiada; revogação da conta já foi persistida.")

    def cleanup_expired_tokens(self) -> int:
        now = datetime.now(timezone.utc)
        with self._lock:
            expired = [
                t
                for t, d in self._tokens_cache.items()
                if datetime.fromisoformat(d["expires_at"]) < now
            ]
            for t in expired:
                self._tokens_cache.pop(t, None)
            if expired:
                self._save_tokens()
        return len(expired)


_user_service: UserService | None = None
_user_service_lock = threading.Lock()


def get_user_service() -> UserService:
    global _user_service
    if _user_service is None:
        with _user_service_lock:
            if _user_service is None:
                _user_service = UserService()
    return _user_service


def reset_user_service() -> None:
    global _user_service
    with _user_service_lock:
        _user_service = None
