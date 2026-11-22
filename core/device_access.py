"""Durable device identities and single-use pairing, without persisted bearer secrets."""

from __future__ import annotations

import hashlib
import re
import secrets
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path

from core.file_security import validate_managed_path
from core.sqlite_store import connect

_GUARD = ContextVar("celsius_device_guard", default=None)
_CHECKING = ContextVar("celsius_checking_device", default=False)


@contextmanager
def bind_device_guard(guard):
    token = _GUARD.set(guard)
    try:
        yield
    finally:
        _GUARD.reset(token)


def check_device_authorization():
    guard = _GUARD.get()
    if guard is None or _CHECKING.get():
        return
    token = _CHECKING.set(True)
    try:
        if not guard():
            raise PermissionError("Dispositivo revogado, expirado ou sem vínculo válido.")
    finally:
        _CHECKING.reset(token)


def current_device_guard():
    return _GUARD.get()


def _digest(secret):
    return hashlib.sha256(str(secret).encode()).hexdigest()


class DeviceAccessStore:
    def __init__(self, data_dir: Path, *, owner_resolver, local_allowed, clock=time.time):
        self.path = validate_managed_path(
            Path(data_dir) / "device_access.db", data_root=Path(data_dir)
        )
        self.owner_resolver = owner_resolver
        self.local_allowed = local_allowed
        self.clock = clock

    @staticmethod
    def _schema(connection):
        if not connection.in_transaction:
            connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 1:
            return
        if (
            version != 0
            or connection.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='devices'"
            ).fetchone()
        ):
            raise ValueError("Versão do cadastro de dispositivos não suportada.")
        connection.execute(
            "CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, "
            "auth_version INTEGER NOT NULL, purpose TEXT NOT NULL, token_hash TEXT UNIQUE, "
            "refresh_hash TEXT NOT NULL DEFAULT '', label TEXT NOT NULL, created_at REAL NOT NULL, "
            "expires_at REAL NOT NULL, revoked_at REAL NOT NULL DEFAULT 0)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS device_pairings (digest TEXT PRIMARY KEY, owner_id TEXT NOT NULL, "
            "auth_version INTEGER NOT NULL, purpose TEXT NOT NULL, label TEXT NOT NULL, "
            "expires_at REAL NOT NULL, session_ttl REAL NOT NULL)"
        )
        connection.execute(
            "CREATE TABLE IF NOT EXISTS device_events (revision INTEGER PRIMARY KEY AUTOINCREMENT, "
            "device_id TEXT NOT NULL, actor_hash TEXT NOT NULL, action TEXT NOT NULL, occurred_at REAL NOT NULL)"
        )
        connection.execute("PRAGMA user_version=1")

    def _event(self, connection, identifier, actor, action):
        connection.execute(
            "INSERT INTO device_events(device_id,actor_hash,action,occurred_at) VALUES (?,?,?,?)",
            (identifier, _digest(actor), action, self.clock()),
        )

    def _owner_valid(self, owner_id, auth_version):
        if owner_id == "local":
            return bool(self.local_allowed()) and auth_version == 0
        user = self.owner_resolver(owner_id)
        return bool(user and user.is_active and user.auth_version == auth_version)

    def _valid(self, row, *, purpose=None, owner_id=None):
        return bool(
            row
            and (not purpose or row["purpose"] == purpose)
            and (owner_id is None or row["owner_id"] == owner_id)
            and row["revoked_at"] == 0
            and row["expires_at"] > self.clock()
            and self._owner_valid(row["owner_id"], row["auth_version"])
        )

    def _row(self, identifier):
        if not self.path.exists():
            return None
        with connect(self.path) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                return None
            return connection.execute("SELECT * FROM devices WHERE id=?", (identifier,)).fetchone()

    def register_account(
        self,
        user,
        refresh_token="",
        *,
        label="Navegador",
        identifier=None,
        expires_at=None,
        refresh_digest=None,
    ):
        if not self._owner_valid(user.id, user.auth_version):
            raise PermissionError("Conta indisponível para registrar dispositivo.")
        identifier = identifier or secrets.token_hex(12)
        now = self.clock()
        expires_at = min(expires_at or now + 30 * 86400, now + 30 * 86400)
        refresh_hash = refresh_digest if refresh_digest is not None else _digest(refresh_token)
        if not re.fullmatch(r"[a-f0-9]{64}", refresh_hash):
            raise ValueError("Digest de refresh inválido.")
        if expires_at <= now:
            raise ValueError("Dispositivo expirado.")
        with connect(self.path) as connection:
            self._schema(connection)
            if connection.execute("SELECT 1 FROM devices WHERE id=?", (identifier,)).fetchone():
                raise ValueError("Identificador já registrado; não restaurar dispositivo revogado.")
            connection.execute(
                "INSERT INTO devices(id,owner_id,auth_version,purpose,refresh_hash,label,created_at,expires_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    identifier,
                    user.id,
                    user.auth_version,
                    "account",
                    refresh_hash,
                    str(label).strip()[:80] or "Navegador",
                    now,
                    expires_at,
                ),
            )
            self._event(connection, identifier, user.id, "register")
        return identifier

    def validate_account(self, identifier, user):
        row = self._row(identifier)
        return bool(
            self._valid(row, purpose="account", owner_id=user.id)
            and row["auth_version"] == user.auth_version
        )

    def rotate_refresh(self, identifier, user, old_refresh, new_refresh):
        if not self.path.exists():
            raise ValueError("Dispositivo não registrado; autentique novamente.")
        with connect(self.path) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("Cadastro de dispositivos incompatível.")
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute("SELECT * FROM devices WHERE id=?", (identifier,)).fetchone()
            if not self._valid(row, purpose="account", owner_id=user.id):
                raise ValueError("Dispositivo revogado ou expirado.")
            changed = connection.execute(
                "UPDATE devices SET refresh_hash=? WHERE id=? AND refresh_hash=? AND revoked_at=0",
                (_digest(new_refresh), identifier, _digest(old_refresh)),
            ).rowcount
            if changed != 1:
                raise ValueError("Refresh já utilizado; autentique novamente.")
            self._event(connection, identifier, user.id, "refresh")

    def issue_pairing(
        self, owner_id, auth_version, *, purpose, label="Celular", ttl=120, session_ttl=12 * 3600
    ):
        if purpose not in {"browser", "companion"} or not self._owner_valid(owner_id, auth_version):
            raise PermissionError("Conta inválida para pareamento.")
        code = secrets.token_urlsafe(32)
        now = self.clock()
        with connect(self.path) as connection:
            self._schema(connection)
            connection.execute("DELETE FROM device_pairings WHERE expires_at<=?", (now,))
            connection.execute(
                "INSERT INTO device_pairings VALUES (?,?,?,?,?,?,?)",
                (
                    _digest(code),
                    owner_id,
                    auth_version,
                    purpose,
                    str(label)[:80],
                    now + min(max(ttl, 1), 300),
                    min(max(session_ttl, 1), 30 * 86400),
                ),
            )
        return code

    def exchange_pairing(self, code, *, purpose, owner_id=None):
        if not code or not self.path.exists():
            return ""
        now = self.clock()
        with connect(self.path) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                return ""
            connection.execute("BEGIN IMMEDIATE")
            pairing = connection.execute(
                "SELECT * FROM device_pairings WHERE digest=?", (_digest(code),)
            ).fetchone()
            if (
                not pairing
                or pairing["purpose"] != purpose
                or (owner_id is not None and pairing["owner_id"] != owner_id)
                or pairing["expires_at"] <= now
                or not self._owner_valid(pairing["owner_id"], pairing["auth_version"])
            ):
                return ""
            connection.execute("DELETE FROM device_pairings WHERE digest=?", (_digest(code),))
            token, identifier = secrets.token_urlsafe(48), secrets.token_hex(12)
            connection.execute(
                "INSERT INTO devices(id,owner_id,auth_version,purpose,token_hash,label,created_at,expires_at) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (
                    identifier,
                    pairing["owner_id"],
                    pairing["auth_version"],
                    purpose,
                    _digest(token),
                    pairing["label"],
                    now,
                    now + pairing["session_ttl"],
                ),
            )
            self._event(connection, identifier, pairing["owner_id"], "paired")
            return token

    def pairing_owner(self, code, *, purpose):
        if not code or not self.path.exists():
            return None
        with connect(self.path) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                return None
            row = connection.execute(
                "SELECT * FROM device_pairings WHERE digest=? AND purpose=?",
                (_digest(code), purpose),
            ).fetchone()
        if (
            row
            and row["expires_at"] > self.clock()
            and self._owner_valid(row["owner_id"], row["auth_version"])
        ):
            return row["owner_id"]
        return None

    def validate_credential(self, token, *, purpose, owner_id=None):
        if not token or not self.path.exists():
            return None
        with connect(self.path) as connection:
            if connection.execute("PRAGMA user_version").fetchone()[0] != 1:
                return None
            row = connection.execute(
                "SELECT * FROM devices WHERE token_hash=?", (_digest(token),)
            ).fetchone()
        return dict(row) if self._valid(row, purpose=purpose, owner_id=owner_id) else None

    def list_devices(self, actor_id, *, all_accounts=False):
        actor = self.owner_resolver(actor_id) if actor_id != "local" else None
        admin = bool(
            actor and actor.is_active and str(getattr(actor.role, "value", actor.role)) == "admin"
        )
        if all_accounts and not admin:
            raise PermissionError(
                "Somente administrador pode listar dispositivos de outras contas."
            )
        if not self.path.exists():
            return []
        with connect(self.path) as connection:
            rows = connection.execute(
                "SELECT * FROM devices"
                + ("" if all_accounts else " WHERE owner_id=?")
                + " ORDER BY created_at DESC LIMIT 200",
                () if all_accounts else (actor_id,),
            ).fetchall()
        return [
            {
                key: row[key]
                for key in (
                    "id",
                    "owner_id",
                    "purpose",
                    "label",
                    "created_at",
                    "expires_at",
                    "revoked_at",
                )
            }
            | {"active": self._valid(row)}
            for row in rows
        ]

    def revoke(self, identifier, actor_id):
        actor = self.owner_resolver(actor_id) if actor_id != "local" else None
        admin = bool(
            actor and actor.is_active and str(getattr(actor.role, "value", actor.role)) == "admin"
        )
        row = self._row(identifier)
        active_actor = bool(actor and actor.is_active) or (
            actor_id == "local" and self.local_allowed()
        )
        if not active_actor or not row or not (admin or row["owner_id"] == actor_id):
            return False
        return self.revoke_session(identifier, row["owner_id"], actor_id=actor_id)

    def rename(self, identifier, actor_id, label):
        actor = self.owner_resolver(actor_id)
        row = self._row(identifier)
        if (
            not actor
            or not actor.is_active
            or not row
            or not (
                row["owner_id"] == actor_id
                or str(getattr(actor.role, "value", actor.role)) == "admin"
            )
        ):
            return False
        label = "".join(
            character if character.isprintable() else " " for character in str(label)
        ).strip()[:80]
        if not label:
            raise ValueError("Informe um nome para o dispositivo.")
        with connect(self.path) as connection:
            connection.execute("UPDATE devices SET label=? WHERE id=?", (label, identifier))
            self._event(connection, identifier, actor_id, "rename")
        return True

    def revoke_session(self, identifier, owner_id, *, actor_id=None):
        if not self.path.exists():
            return False
        with connect(self.path) as connection:
            changed = connection.execute(
                "UPDATE devices SET revoked_at=? WHERE id=? AND owner_id=? AND revoked_at=0",
                (self.clock(), identifier, owner_id),
            ).rowcount
            if changed:
                self._event(connection, identifier, actor_id or owner_id, "revoke")
            return bool(changed)

    def revoke_credential(self, token, *, purpose):
        if not self.path.exists():
            return
        with connect(self.path) as connection:
            row = connection.execute(
                "SELECT id,owner_id FROM devices WHERE token_hash=? AND purpose=?",
                (_digest(token), purpose),
            ).fetchone()
        if row:
            self.revoke_session(row["id"], row["owner_id"])

    def revoke_pairing_devices(self):
        if not self.path.exists():
            return
        with connect(self.path) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM device_pairings")
            connection.execute(
                "UPDATE devices SET revoked_at=? WHERE purpose IN ('browser','companion') AND revoked_at=0",
                (self.clock(),),
            )
