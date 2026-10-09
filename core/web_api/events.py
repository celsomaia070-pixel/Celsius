"""Thread-safe event distribution for web clients."""

from __future__ import annotations

import asyncio
import threading
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Any

from core.resource_access import bound_principal, current_resolver, principal_for_user


class EventHub:
    """Publish Celsius state changes to connected async clients from any thread."""

    def __init__(self, *, queue_size: int = 100, max_subscribers: int = 16):
        self.queue_size = max(1, queue_size)
        self.max_subscribers = max(1, max_subscribers)
        self._lock = threading.Lock()
        self._next_subscriber_id = 0
        self._subscribers: dict[int, tuple] = {}

    @asynccontextmanager
    async def subscribe(self, *, all_owners: bool = False) -> AsyncIterator[asyncio.Queue]:
        if all_owners and not bound_principal().system:
            raise PermissionError("Assinatura global reservada ao encaminhador interno.")
        loop = asyncio.get_running_loop()
        queue: asyncio.Queue = asyncio.Queue(maxsize=self.queue_size)
        with self._lock:
            if len(self._subscribers) >= self.max_subscribers:
                raise ConnectionError("Limite de clientes em tempo real atingido.")
            subscriber_id = self._next_subscriber_id
            self._next_subscriber_id += 1
            self._subscribers[subscriber_id] = (
                loop,
                queue,
                bound_principal(),
                current_resolver(),
                all_owners,
            )
        try:
            yield queue
        finally:
            with self._lock:
                self._subscribers.pop(subscriber_id, None)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subscribers)

    def publish(
        self, event_type: str, payload: dict[str, Any] | None = None, *, module: str | None = None
    ) -> dict[str, Any]:
        event = {
            "id": uuid.uuid4().hex,
            "type": event_type,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
            "payload": payload or {},
            "owner_id": bound_principal().id,
        }
        with self._lock:
            subscribers = list(self._subscribers.values())
        for loop, queue, principal, resolver, all_owners in subscribers:
            try:
                current = principal_for_user(resolver(principal.id)) if resolver else principal
            except PermissionError:
                continue
            # Eventos pessoais nunca são difundidos. Avisos empresariais declaram a fonte
            # explicitamente e respeitam permissões revogadas após a conexão.
            allowed = all_owners or (
                current.allows(module, "read") if module else current.id == event["owner_id"]
            )
            if allowed and not loop.is_closed():
                loop.call_soon_threadsafe(self._enqueue_latest, queue, event)
        return event

    @staticmethod
    def _enqueue_latest(queue: asyncio.Queue, event: dict[str, Any]) -> None:
        if queue.full():
            queue.get_nowait()
        queue.put_nowait(event)


_event_hub: EventHub | None = None
_event_hub_lock = threading.Lock()


def get_event_hub() -> EventHub:
    global _event_hub
    if _event_hub is None:
        with _event_hub_lock:
            if _event_hub is None:
                _event_hub = EventHub()
    return _event_hub
