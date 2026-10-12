"""Bounded, ephemeral cache for verified public news evidence only.

No disk persistence, no private document/memory/inventory results, and no
stale-while-revalidate: expired sources are never served as current evidence.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import RLock
from time import monotonic


@dataclass(frozen=True)
class CachedNewsEvidence:
    evidence: str
    fetched_at: datetime
    expires_at: datetime
    deadline: float


class VerifiedNewsCache:
    def __init__(self, *, ttl_seconds: int = 120, max_entries: int = 64):
        if ttl_seconds <= 0 or max_entries <= 0:
            raise ValueError("TTL and size must be positive.")
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._items: OrderedDict[tuple[str, ...], CachedNewsEvidence] = OrderedDict()
        self._lock = RLock()

    def get(self, key: tuple[str, ...]) -> CachedNewsEvidence | None:
        with self._lock:
            item = self._items.get(key)
            if item is None:
                return None
            if monotonic() >= item.deadline:
                del self._items[key]
                return None
            self._items.move_to_end(key)
            return item

    def put(self, key: tuple[str, ...], evidence: str) -> CachedNewsEvidence:
        from datetime import timedelta

        if "[FONTE_WEB]" not in evidence:
            raise ValueError("Only verified source-bearing news can enter the cache.")
        now = datetime.now(timezone.utc)
        item = CachedNewsEvidence(
            evidence=evidence,
            fetched_at=now,
            expires_at=now + timedelta(seconds=self.ttl_seconds),
            deadline=monotonic() + self.ttl_seconds,
        )
        with self._lock:
            self._items[key] = item
            self._items.move_to_end(key)
            while len(self._items) > self.max_entries:
                self._items.popitem(last=False)
        return item

    def clear(self) -> None:
        with self._lock:
            self._items.clear()
