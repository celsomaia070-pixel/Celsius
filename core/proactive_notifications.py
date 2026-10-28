"""Proactive notification system with event watchers and rule-based alerts."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
from collections.abc import Callable
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from functools import wraps
from pathlib import Path
from typing import Any

from core.file_security import validate_managed_path
from core.json_persistence import atomic_write_json, locked_path, read_json
from core.resource_access import current_principal, require_module

logger = logging.getLogger(__name__)


def _fresh_store(function):
    @wraps(function)
    def guarded(self, *args, **kwargs):
        with self._lock, locked_path(self._data_dir / "notification-store"):
            self._load_all()
            return function(self, *args, **kwargs)

    return guarded


def _valid_id(identifier: str) -> bool:
    return (
        isinstance(identifier, str)
        and re.fullmatch(r"[A-Za-z0-9_-]{1,128}", identifier) is not None
    )


def _visible_scope(record) -> bool:
    principal = current_principal()
    return (
        type(record.scope_version) is int
        and record.scope_version == 1
        and (
            (record.scope == "personal" and record.owner_id == principal.id)
            or (record.scope == "company" and not record.owner_id)
        )
    )


def _visible_source(source: str) -> bool:
    from core.module_access import MODULE_ACCESS_NAMES

    principal = current_principal()
    source = {"cases": "cases_deadlines"}.get(source, source)
    if (
        source
        and source not in MODULE_ACCESS_NAMES
        and principal.id != "local"
        and not principal.system
    ):
        return False
    return principal.allows("notifications") and (not source or principal.allows(source))


class NotificationPriority(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationType(str, Enum):
    SYSTEM = "system"
    INVENTORY = "inventory"
    DEADLINE = "deadline"
    QUOTE = "quote"
    SECURITY = "security"
    USAGE = "usage"
    CUSTOM = "custom"


@dataclass
class ProactiveNotification:
    id: str
    type: NotificationType
    priority: NotificationPriority
    title: str
    message: str
    source_module: str
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    read: bool = False
    action_url: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    scope_version: int = 0
    scope: str = "legacy"
    owner_id: str = ""


@dataclass
class NotificationRule:
    id: str
    name: str
    notification_type: NotificationType
    priority: NotificationPriority
    source_module: str
    condition: str
    message_template: str
    enabled: bool = True
    cooldown_minutes: int = 60
    last_triggered: str = ""
    scope_version: int = 0
    scope: str = "legacy"
    owner_id: str = ""


class ProactiveNotificationService:
    """Manages proactive notifications with rule-based triggers and persistence."""

    def __init__(self, data_dir: Path | None = None):
        from core.settings import get_settings

        self._data_dir = Path(data_dir or get_settings().data_dir)
        self._notifications_dir = self._data_dir / "notifications"
        self._notifications_dir.mkdir(parents=True, exist_ok=True)
        self._rules_file = self._data_dir / "notification_rules.json"
        self._lock = threading.RLock()
        self._notifications: list[ProactiveNotification] = []
        self._rules: list[NotificationRule] = []
        self._watchers: list[Callable[[], list[ProactiveNotification]]] = []
        self._load_all()

    def _load_all(self) -> None:
        with self._lock:
            self._notifications.clear()
            for f in sorted(self._notifications_dir.glob("*.json")):
                try:
                    data = read_json(f, None)
                    if data and _valid_id(data.get("id")) and f.stem == data["id"]:
                        data["type"] = NotificationType(data["type"])
                        data["priority"] = NotificationPriority(data["priority"])
                        self._notifications.append(ProactiveNotification(**data))
                except Exception as exc:
                    logger.warning("Falha ao carregar notificacao %s: %s", f.name, exc)
            raw_rules = read_json(self._rules_file, [])
            self._rules.clear()
            for r in raw_rules or []:
                try:
                    r["notification_type"] = NotificationType(r["notification_type"])
                    r["priority"] = NotificationPriority(r["priority"])
                    if _valid_id(r.get("id")):
                        self._rules.append(NotificationRule(**r))
                except Exception:
                    continue

    def _save_notification(self, notification: ProactiveNotification) -> None:
        require_module("notifications", "write")
        if not _visible_scope(notification) or not _visible_source(notification.source_module):
            raise PermissionError("Notificação fora do escopo permitido.")
        if not _valid_id(notification.id):
            raise ValueError("Identificador de notificação inválido.")
        path = validate_managed_path(
            self._notifications_dir / f"{notification.id}.json", data_root=self._data_dir
        )
        atomic_write_json(path, asdict(notification))

    def _save_rules(self) -> None:
        require_module("notifications", "write")
        raw = []
        for rule in self._rules:
            d = asdict(rule)
            d["notification_type"] = rule.notification_type.value
            d["priority"] = rule.priority.value
            raw.append(d)
        atomic_write_json(self._rules_file, raw)

    def _generate_id(self) -> str:
        import secrets

        return secrets.token_hex(8)

    def _receipt_path(self, notification_id):
        if not _valid_id(notification_id):
            raise ValueError("Identificador de notificação inválido.")
        account = hashlib.sha256(current_principal().id.encode()).hexdigest()
        return validate_managed_path(
            self._data_dir / "notification_receipts" / account / f"{notification_id}.json",
            data_root=self._data_dir,
        )

    def _receipt(self, notification_id):
        value = read_json(self._receipt_path(notification_id), {})
        if not isinstance(value, dict):
            return {"dismissed": True}
        return value

    def _visible(self, notification):
        return (
            _visible_scope(notification)
            and _visible_source(notification.source_module)
            and not self._receipt(notification.id).get("dismissed", False)
        )

    def _write_receipt(self, notification, **changes):
        receipt = self._receipt(notification.id)
        require_module("notifications", "write")
        if not self._visible(notification):
            raise PermissionError("Notificação fora do escopo permitido.")
        atomic_write_json(self._receipt_path(notification.id), {**receipt, "version": 1, **changes})

    @staticmethod
    def _scope(scope):
        principal = current_principal()
        if scope not in {"personal", "company"}:
            raise ValueError("Escopo de notificação inválido.")
        if scope == "company" and not (principal.system or principal.role == "admin"):
            raise PermissionError("Somente administrador pode publicar avisos empresariais.")
        return {
            "scope_version": 1,
            "scope": scope,
            "owner_id": principal.id if scope == "personal" else "",
        }

    @_fresh_store
    def notify(
        self,
        notification_type: NotificationType,
        priority: NotificationPriority,
        title: str,
        message: str,
        source_module: str = "",
        action_url: str = "",
        metadata: dict[str, Any] | None = None,
        *,
        scope: str = "personal",
    ) -> ProactiveNotification:
        require_module("notifications", "write")
        if not _visible_source(source_module):
            raise PermissionError("Notificação contém uma fonte não permitida à conta.")
        notification = ProactiveNotification(
            id=self._generate_id(),
            type=notification_type,
            priority=priority,
            title=title,
            message=message,
            source_module=source_module,
            action_url=action_url,
            metadata=deepcopy(metadata or {}),
            **self._scope(scope),
        )
        with self._lock:
            self._notifications.append(notification)
            self._save_notification(notification)
        logger.info("Notificacao proativa: [%s] %s", priority.value, title)
        return deepcopy(notification)

    @_fresh_store
    def list_notifications(
        self,
        *,
        unread_only: bool = False,
        notification_type: NotificationType | None = None,
        limit: int = 50,
    ) -> list[ProactiveNotification]:
        with self._lock:
            result = []
            for notification in self._notifications:
                if self._visible(notification):
                    item = deepcopy(notification)
                    item.read = self._receipt(item.id).get("read") is True
                    result.append(item)
            if unread_only:
                result = [n for n in result if not n.read]
            if notification_type:
                result = [n for n in result if n.type == notification_type]
            result.sort(key=lambda n: n.created_at, reverse=True)
            return result[:limit]

    @_fresh_store
    def mark_read(self, notification_id: str) -> bool:
        require_module("notifications", "write")
        with self._lock:
            for n in self._notifications:
                if n.id == notification_id and self._visible(n):
                    self._write_receipt(n, read=True)
                    return True
        return False

    @_fresh_store
    def mark_all_read(self) -> int:
        require_module("notifications", "write")
        count = 0
        with self._lock:
            for n in self._notifications:
                if self._visible(n) and self._receipt(n.id).get("read") is not True:
                    self._write_receipt(n, read=True)
                    count += 1
        return count

    @_fresh_store
    def delete_notification(self, notification_id: str) -> bool:
        require_module("notifications", "write")
        with self._lock:
            for n in self._notifications:
                if n.id == notification_id and self._visible(n):
                    if n.scope == "personal":
                        require_module("notifications", "write")
                        path = validate_managed_path(
                            self._notifications_dir / f"{n.id}.json", data_root=self._data_dir
                        )
                        path.unlink(missing_ok=True)
                    else:
                        self._write_receipt(n, dismissed=True)
                    return True
        return False

    @_fresh_store
    def unread_count(self) -> int:
        with self._lock:
            return sum(
                1
                for n in self._notifications
                if self._visible(n) and self._receipt(n.id).get("read") is not True
            )

    @_fresh_store
    def add_rule(self, rule: NotificationRule, *, scope: str = "personal") -> NotificationRule:
        require_module("notifications", "write")
        if not _visible_source(rule.source_module):
            raise PermissionError("Fonte da regra não permitida à conta.")
        with self._lock:
            rule = deepcopy(rule)
            for key, value in self._scope(scope).items():
                setattr(rule, key, value)
            rule.id = self._generate_id()
            self._rules.append(rule)
            self._save_rules()
        return deepcopy(rule)

    @_fresh_store
    def list_rules(self) -> list[NotificationRule]:
        with self._lock:
            return [
                deepcopy(rule)
                for rule in self._rules
                if _visible_scope(rule) and _visible_source(rule.source_module)
            ]

    @_fresh_store
    def update_rule(self, rule_id: str, **kwargs: Any) -> NotificationRule | None:
        require_module("notifications", "write")
        with self._lock:
            for rule in self._rules:
                if (
                    rule.id == rule_id
                    and _visible_scope(rule)
                    and _visible_source(rule.source_module)
                ):
                    if rule.scope == "company" and not (
                        current_principal().system or current_principal().role == "admin"
                    ):
                        raise PermissionError(
                            "Somente administrador pode alterar regra empresarial."
                        )
                    allowed = {
                        "name",
                        "notification_type",
                        "priority",
                        "source_module",
                        "condition",
                        "message_template",
                        "enabled",
                        "cooldown_minutes",
                    }
                    if set(kwargs) - allowed:
                        raise ValueError("Campos de regra não permitidos.")
                    if "source_module" in kwargs and not _visible_source(kwargs["source_module"]):
                        raise PermissionError("Fonte da regra não permitida à conta.")
                    for key, value in kwargs.items():
                        if hasattr(rule, key):
                            setattr(rule, key, value)
                    self._save_rules()
                    return deepcopy(rule)
        return None

    @_fresh_store
    def delete_rule(self, rule_id: str) -> bool:
        require_module("notifications", "write")
        with self._lock:
            for i, rule in enumerate(self._rules):
                if (
                    rule.id == rule_id
                    and _visible_scope(rule)
                    and _visible_source(rule.source_module)
                ):
                    if rule.scope == "company" and not (
                        current_principal().system or current_principal().role == "admin"
                    ):
                        raise PermissionError(
                            "Somente administrador pode remover regra empresarial."
                        )
                    self._rules.pop(i)
                    self._save_rules()
                    return True
        return False

    def register_watcher(self, watcher: Callable[[], list[ProactiveNotification]]) -> None:
        self._watchers.append(watcher)

    def run_watchers(self) -> list[ProactiveNotification]:
        require_module("notifications", "write")
        new_notifications: list[ProactiveNotification] = []
        for watcher in self._watchers:
            try:
                results = watcher()
                for n in results:
                    if not _visible_source(n.source_module):
                        continue
                    if watcher in {_inventory_watcher, _deadline_watcher}:
                        # Estes produtores só leem dados empresariais monoempresa com ACL.
                        new_notifications.append(self._publish_business_watcher(n))
                    else:
                        new_notifications.append(
                            self.notify(
                                n.type,
                                n.priority,
                                n.title,
                                n.message,
                                n.source_module,
                                n.action_url,
                                n.metadata,
                            )
                        )
            except Exception as exc:
                logger.error("Erro ao executar watcher: %s", exc)
        return new_notifications

    @_fresh_store
    def _publish_business_watcher(self, notification):
        require_module("notifications", "write")
        if not _visible_source(notification.source_module):
            raise PermissionError("Fonte não permitida.")
        item = deepcopy(notification)
        item.id = self._generate_id()
        item.scope_version, item.scope, item.owner_id, item.read = 1, "company", "", False
        self._save_notification(item)
        return deepcopy(item)


def _inventory_watcher() -> list[ProactiveNotification]:
    notifications: list[ProactiveNotification] = []
    try:
        from core.inventory import get_inventory_service

        service = get_inventory_service()
        items = service.get_all_items()
        critical = [item for item in items if item.precisa_repor]
        if critical:
            names = ", ".join(item.nome for item in critical[:5])
            extra = f" e mais {len(critical) - 5}" if len(critical) > 5 else ""
            notifications.append(
                ProactiveNotification(
                    id="",
                    type=NotificationType.INVENTORY,
                    priority=NotificationPriority.HIGH,
                    title=f"Itens criticos no estoque ({len(critical)})",
                    message=f"Os seguintes itens precisam de reposicao: {names}{extra}",
                    source_module="inventory",
                    action_url="/inventory",
                    metadata={"critical_items": [item.nome for item in critical]},
                )
            )
    except Exception as exc:
        logger.debug("Inventory watcher falhou: %s", exc)
    return notifications


def _deadline_watcher() -> list[ProactiveNotification]:
    notifications: list[ProactiveNotification] = []
    try:
        from core.workflows import get_workflow_service

        service = get_workflow_service()
        cases = service.list_cases()
        overdue = [c for c in cases if c.get("overdue")]
        due_soon = [c for c in cases if c.get("due_soon")]
        if overdue:
            names = ", ".join(c["title"] for c in overdue[:5])
            notifications.append(
                ProactiveNotification(
                    id="",
                    type=NotificationType.DEADLINE,
                    priority=NotificationPriority.CRITICAL,
                    title=f"Prazos vencidos ({len(overdue)})",
                    message=f"Os seguintes processos estao com prazo vencido: {names}",
                    source_module="cases",
                    action_url="/cases",
                    metadata={"overdue_cases": [c["title"] for c in overdue]},
                )
            )
        if due_soon:
            names = ", ".join(c["title"] for c in due_soon[:5])
            notifications.append(
                ProactiveNotification(
                    id="",
                    type=NotificationType.DEADLINE,
                    priority=NotificationPriority.MEDIUM,
                    title=f"Prazos proximos ({len(due_soon)})",
                    message=f"Os seguintes processos vencem em breve: {names}",
                    source_module="cases",
                    action_url="/cases",
                    metadata={"due_soon_cases": [c["title"] for c in due_soon]},
                )
            )
    except Exception as exc:
        logger.debug("Deadline watcher falhou: %s", exc)
    return notifications


_proactive_service: ProactiveNotificationService | None = None
_proactive_lock = threading.Lock()


def get_proactive_notification_service() -> ProactiveNotificationService:
    global _proactive_service
    if _proactive_service is None:
        with _proactive_lock:
            if _proactive_service is None:
                _proactive_service = ProactiveNotificationService()
                _proactive_service.register_watcher(_inventory_watcher)
                _proactive_service.register_watcher(_deadline_watcher)
    return _proactive_service


def reset_proactive_notification_service() -> None:
    global _proactive_service
    with _proactive_lock:
        _proactive_service = None
