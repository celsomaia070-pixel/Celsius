"""Durable, fail-closed ownership primitive for local document jobs.

This module is infrastructure for P0.W19.2; it does NOT automatically recover
or enqueue work. Only processes using this contract are coordinated.
"""

from __future__ import annotations

import hashlib
import os
import re
import sys
import uuid
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime, timezone
from io import FileIO
from pathlib import Path

from core.file_security import restrict_private_file
from core.json_persistence import atomic_write_json


class DocumentOwnershipBusyError(RuntimeError):
    """Another participating process currently owns the document."""


class DocumentOwnershipReviewRequiredError(RuntimeError):
    """A previous active claim has no verified terminal checkpoint."""


@dataclass(frozen=True)
class DocumentClaim:
    document_id: str
    owner_id: str
    source_sha256: str
    claim_id: str
    state: str
    claimed_at: str


class DocumentOwnership:
    """Local-filesystem exclusive lock plus atomic persistent claim metadata.

    The lock's OS handle is retained until release. A process crash releases
    the OS lock but leaves an active metadata record; this is deliberately
    NOT automatically reclaimed. Multi-host/shared-network storage is outside
    this contract. All participating writers must use the same lock directory.
    """

    def __init__(self, data_dir: Path, document_id: str):
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", document_id or ""):
            raise ValueError("Invalid document identifier")
        self.document_id = document_id
        root = Path(data_dir).resolve() / "documents" / "ownership"
        root.mkdir(parents=True, exist_ok=True)
        stem = hashlib.sha256(document_id.encode("utf-8")).hexdigest()
        self.lock_path = root / (stem + ".lock")
        self.metadata_path = root / (stem + ".json")
        self._handle: FileIO | None = None
        self._claim: DocumentClaim | None = None
        self._reserved: dict | None = None

    @staticmethod
    def _lock(handle) -> None:
        handle.seek(0)
        if sys.platform == "win32":
            import msvcrt

            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise DocumentOwnershipBusyError("Document is held by another process") from exc
        else:
            import fcntl

            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise DocumentOwnershipBusyError("Document is held by another process") from exc

    @staticmethod
    def _unlock(handle) -> None:
        handle.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _snapshot(self) -> dict:
        import json

        if not self.metadata_path.exists():
            return {}
        raw = json.loads(self.metadata_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or raw.get("document_id") != self.document_id:
            raise DocumentOwnershipReviewRequiredError("Untrusted or corrupt ownership metadata")
        return raw

    def claim(self, *, owner_id: str, source_sha256: str) -> DocumentClaim:
        if not owner_id or len(owner_id) > 128:
            raise ValueError("Invalid owner")
        if not re.fullmatch(r"[a-f0-9]{64}", source_sha256):
            raise ValueError("Source digest must be sha256")
        if self._handle is not None:
            raise RuntimeError("Ownership already held by this instance")
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        handle = os.fdopen(fd, "r+b", buffering=0)
        locked = False
        try:
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"0")
            self._lock(handle)
            locked = True
            restrict_private_file(self.lock_path)
            existing = self._snapshot()
            if existing.get("state") == "active":
                raise DocumentOwnershipReviewRequiredError(
                    "Previous active claim needs explicit recovery validation"
                )
            claim = DocumentClaim(
                document_id=self.document_id,
                owner_id=owner_id,
                source_sha256=source_sha256,
                claim_id=uuid.uuid4().hex,
                state="active",
                claimed_at=datetime.now(timezone.utc).isoformat(),
            )
            atomic_write_json(self.metadata_path, vars(claim))
            restrict_private_file(self.metadata_path)
            self._handle, self._claim = handle, claim
            return claim
        except BaseException:
            if locked:
                with suppress(OSError):
                    self._unlock(handle)
            handle.close()
            raise

    def reserve_abandoned(
        self, *, owner_id: str, source_sha256: str, expected_claim_id: str
    ) -> None:
        """Hold the kernel lock and CAS-check an abandoned active claim.

        No state is changed until all related claims have been reserved.
        The caller MUST close a reservation if multi-lock validation fails.
        """
        self._reserve_checkpoint(
            owner_id=owner_id,
            source_sha256=source_sha256,
            expected_claim_id=expected_claim_id,
            states=("active",),
        )

    def reserve_completion(
        self, *, owner_id: str, source_sha256: str, expected_claim_id: str
    ) -> None:
        self._reserve_checkpoint(
            owner_id=owner_id,
            source_sha256=source_sha256,
            expected_claim_id=expected_claim_id,
            states=("active", "completed"),
        )

    def _reserve_checkpoint(self, *, owner_id, source_sha256, expected_claim_id, states):
        if self._handle is not None or self._reserved is not None:
            raise RuntimeError("Ownership instance already acquired")
        if not expected_claim_id or len(expected_claim_id) > 128:
            raise DocumentOwnershipReviewRequiredError("Expected claim ID required")
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        handle = os.fdopen(fd, "r+b", buffering=0)
        locked = False
        try:
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b"0")
            self._lock(handle)
            locked = True
            stored = self._snapshot()
            if (
                stored.get("state") not in states
                or stored.get("claim_id") != expected_claim_id
                or stored.get("owner_id") != owner_id
                or stored.get("source_sha256") != source_sha256
            ):
                raise DocumentOwnershipReviewRequiredError(
                    "Abandoned claim does not match the explicit recovery request"
                )
            self._handle = handle
            self._reserved = stored
        except BaseException:
            if locked:
                with suppress(OSError):
                    self._unlock(handle)
            handle.close()
            raise

    def activate_reserved_recovery(self) -> DocumentClaim:
        """Replace a previously reserved stale claim while keeping its OS lock."""
        if self._reserved is None or self._handle is None or self._claim is not None:
            raise DocumentOwnershipReviewRequiredError(
                "Recovery requires an exclusive validated reservation"
            )
        if self._snapshot() != self._reserved:
            raise DocumentOwnershipReviewRequiredError("Recovery checkpoint changed")
        if self._reserved.get("state") != "active":
            raise DocumentOwnershipReviewRequiredError("Only active claims may be recovered")
        old = self._reserved
        claim = DocumentClaim(
            document_id=self.document_id,
            owner_id=old["owner_id"],
            source_sha256=old["source_sha256"],
            claim_id=uuid.uuid4().hex,
            state="active",
            claimed_at=datetime.now(timezone.utc).isoformat(),
        )
        payload = {**vars(claim), "recovered_from": old["claim_id"]}
        atomic_write_json(self.metadata_path, payload)
        restrict_private_file(self.metadata_path)
        self._claim = claim
        self._reserved = None
        return claim

    def complete_reserved(self) -> bool:
        """Persist terminal metadata but retain the lock until the pair is finished."""
        if self._handle is None or self._reserved is None or self._claim is not None:
            raise DocumentOwnershipReviewRequiredError("Completion requires a reservation")
        if self._snapshot() != self._reserved:
            raise DocumentOwnershipReviewRequiredError("Completion checkpoint changed")
        if self._reserved.get("state") == "completed":
            return False
        if self._reserved.get("state") != "active":
            raise DocumentOwnershipReviewRequiredError("Claim cannot be completed")
        payload = {
            **self._reserved,
            "state": "completed",
            "finished_at": datetime.now(timezone.utc).isoformat(),
            "completion_verified": True,
        }
        atomic_write_json(self.metadata_path, payload)
        self._reserved = payload
        return True

    def abandon_reservation(self) -> None:
        """Unlock a review-only reservation without changing durable state."""
        if self._claim is not None:
            raise RuntimeError("Active recovery claim requires terminal release")
        if self._handle is not None:
            try:
                self._unlock(self._handle)
            finally:
                self._handle.close()
                self._handle = None
        self._reserved = None

    def verify_source_digest(self, observed_digest: str) -> None:
        """Reject work on bytes different from those admitted under this claim."""
        if self._claim is None or observed_digest != self._claim.source_sha256:
            raise DocumentOwnershipReviewRequiredError(
                "The managed document source changed after ownership admission"
            )

    def verify_persisted_claim(self) -> None:
        """Check that this held claim is still the durable active version."""
        if self._handle is None or self._claim is None:
            raise DocumentOwnershipReviewRequiredError(
                "Document ownership was not acquired by this worker"
            )
        stored = self._snapshot()
        if (
            stored.get("state") != "active"
            or stored.get("claim_id") != self._claim.claim_id
            or stored.get("document_id") != self._claim.document_id
            or stored.get("owner_id") != self._claim.owner_id
            or stored.get("source_sha256") != self._claim.source_sha256
        ):
            raise DocumentOwnershipReviewRequiredError(
                "Durable claim changed before document index commit"
            )

    def release(self, *, outcome: str) -> None:
        if self._handle is None or self._claim is None:
            raise RuntimeError("No ownership held")
        if outcome not in {"completed", "failed", "cancelled", "superseded"}:
            raise ValueError("An explicit terminal outcome is required")
        payload = dict(vars(self._claim))
        payload["state"] = outcome
        payload["finished_at"] = datetime.now(timezone.utc).isoformat()
        # Keep the OS lock until the terminal state is durable.
        atomic_write_json(self.metadata_path, payload)
        try:
            self._unlock(self._handle)
        finally:
            self._handle.close()
            self._handle = None
            self._claim = None
