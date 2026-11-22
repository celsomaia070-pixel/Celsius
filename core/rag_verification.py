"""Experimental admission for a resident verifier; never grants answer/tool access."""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Lock
from typing import Literal

from core.operation_control import OperationCancelled, OperationTimeoutError, check_control


@dataclass(frozen=True)
class VerificationOutcome:
    status: str
    invoked: bool = False
    candidate_supported: bool | None = None
    answer_authorized: bool = field(default=False, init=False)


class SelectiveVerifier:
    """One controller per resident backend. No model loads, payload cache or I/O.

    Callbacks must honor the supplied monotonic deadline cooperatively. Native
    calls may overrun; their late result is discarded, not treated as approval.
    """

    def __init__(
        self,
        *,
        enabled=False,
        profile_validated=False,
        estimated_seconds=15.0,
        max_seconds=2.0,
        clock=time.monotonic,
    ):
        for value in (estimated_seconds, max_seconds):
            if isinstance(value, bool) or not math.isfinite(value) or value <= 0:
                raise ValueError("Finite positive verifier budget required.")
        if type(enabled) is not bool or type(profile_validated) is not bool:
            raise ValueError("Explicit experimental flags required.")
        self.enabled = enabled
        self.profile_validated = profile_validated
        self.estimated_seconds = estimated_seconds
        self.max_seconds = max_seconds
        self._clock = clock
        self._lock = Lock()

    def verify_structured(
        self,
        *,
        owner_id,
        requirements,
        claims,
        resolve,
        remaining_seconds,
        authorize,
        is_resident,
        infer,
    ):
        from core.structured_evidence import assess_structured_facts

        if (
            isinstance(remaining_seconds, bool)
            or not math.isfinite(remaining_seconds)
            or remaining_seconds < 0
        ):
            raise ValueError("Invalid remaining budget.")
        started = self._clock()
        assessment = assess_structured_facts(
            owner_id=owner_id,
            requirements=requirements,
            claims=claims,
            resolve=resolve,
            authorize=authorize,
        )

        def current_authorization():
            if authorize() is not True:
                return False
            assessment.require_current(resolve)
            return authorize() is True

        outcome = self.verify(
            needs_evidence=True,
            source_count=assessment.source_count,
            evidence_state=assessment.evidence_state,
            remaining_seconds=max(0, remaining_seconds - max(0, self._clock() - started)),
            authorize=current_authorization,
            is_resident=is_resident,
            infer=infer,
        )
        return assessment, outcome

    def verify(
        self,
        *,
        needs_evidence: bool,
        source_count: int,
        evidence_state: Literal["unverified", "missing", "contradictory"],
        remaining_seconds: float,
        authorize: Callable[[], bool],
        is_resident: Callable[[], bool],
        infer: Callable[[float], bool],
    ) -> VerificationOutcome:
        check_control()
        if authorize() is not True:
            raise PermissionError("Verificação exige autorização atual.")
        if type(needs_evidence) is not bool or type(source_count) is not int or source_count < 0:
            raise ValueError("Invalid evidence request.")
        if evidence_state not in {"unverified", "missing", "contradictory"}:
            raise ValueError("Unknown evidence state.")
        if (
            isinstance(remaining_seconds, bool)
            or not math.isfinite(remaining_seconds)
            or remaining_seconds < 0
        ):
            raise ValueError("Invalid remaining budget.")
        if not needs_evidence:
            return VerificationOutcome("not_required")
        if source_count == 0 or evidence_state == "missing":
            return VerificationOutcome("missing_evidence")
        if evidence_state == "contradictory":
            return VerificationOutcome("conflicting_evidence")
        if not self.enabled:
            return VerificationOutcome("disabled")
        if not self.profile_validated:
            return VerificationOutcome("unvalidated_profile")
        start = self._clock()
        deadline = start + min(remaining_seconds, self.max_seconds)
        if deadline - start < self.estimated_seconds:
            return VerificationOutcome("insufficient_budget")
        if not self._lock.acquire(blocking=False):
            return VerificationOutcome("busy")
        try:
            check_control()
            if authorize() is not True:
                raise PermissionError("Autorização revogada antes da verificação.")
            try:
                resident = is_resident()
            except (OperationCancelled, OperationTimeoutError, PermissionError):
                raise
            except Exception:
                check_control()
                if authorize() is not True:
                    raise PermissionError("Autorização revogada durante a verificação.") from None
                return VerificationOutcome("backend_unavailable")
            if resident is not True:
                return VerificationOutcome("not_resident")
            if self._clock() + self.estimated_seconds > deadline:
                return VerificationOutcome("insufficient_budget")
            try:
                result = infer(deadline)
            except (OperationCancelled, OperationTimeoutError, PermissionError):
                raise
            except Exception:
                check_control()
                if authorize() is not True:
                    raise PermissionError("Autorização revogada durante a verificação.") from None
                return VerificationOutcome("backend_error", invoked=True)
            check_control()
            if authorize() is not True:
                raise PermissionError("Autorização revogada durante a verificação.")
            if self._clock() >= deadline:
                return VerificationOutcome("deadline_exceeded", invoked=True)
            if type(result) is not bool:
                return VerificationOutcome("invalid_verdict", invoked=True)
            return VerificationOutcome(
                "candidate_supported" if result else "insufficient_evidence",
                invoked=True,
                candidate_supported=result,
            )
        finally:
            self._lock.release()
