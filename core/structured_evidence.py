"""Experimental structured fact conflicts with live, account-scoped source anchors.

Fact keys must come from a trusted parser or reviewed annotations. This module
does not extract facts from prose or certify the semantic meaning of a quote.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

from core.operation_control import check_control


def _identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("Nonempty bounded evidence identifier required.")


def _require_account(owner_id):
    from core.resource_access import current_principal, require_module

    require_module("knowledge", "read")
    if current_principal().id != owner_id:
        raise PermissionError("Evidência fora da conta autenticada.")


@dataclass(frozen=True)
class FactKey:
    subject: str
    attribute: str
    unit: str
    period: str
    kind: Literal["number", "text"] = "number"

    def __post_init__(self):
        for value in (self.subject, self.attribute, self.unit, self.period):
            _identifier(value)
        if self.kind not in {"number", "text"}:
            raise ValueError("Unsupported fact type.")


@dataclass(frozen=True)
class SourceSnapshot:
    source_id: str
    owner_id: str
    revision: str
    text: str = field(repr=False)
    active: bool = True
    document_id: str | None = None
    digest: str = field(init=False)

    def __post_init__(self):
        for value in (self.source_id, self.owner_id, self.revision):
            _identifier(value)
        if self.document_id is not None:
            _identifier(self.document_id)
        if not isinstance(self.text, str) or not self.text or len(self.text) > 100_000:
            raise ValueError("Bounded source text required.")
        if type(self.active) is not bool:
            raise ValueError("Explicit source activity required.")
        object.__setattr__(self, "digest", hashlib.sha256(self.text.encode("utf-8")).hexdigest())


@dataclass(frozen=True)
class StructuredClaim:
    key: FactKey
    source_id: str
    revision: str
    digest: str
    quote_start: int
    quote_end: int
    value_start: int
    value_end: int


class EvidenceChangedError(PermissionError):
    """A previously bound source changed or lost its account scope."""


def _signature(snapshot):
    return (
        snapshot.source_id,
        snapshot.owner_id,
        snapshot.revision,
        snapshot.digest,
        snapshot.active,
        snapshot.document_id,
    )


@dataclass(frozen=True)
class StructuredAssessment:
    evidence_state: Literal["unverified", "missing", "contradictory"]
    missing_requirements: int
    conflicting_requirements: int
    rejected_claims: int
    source_count: int
    _bindings: tuple = field(default=(), repr=False)
    _owner_id: str = field(default="", repr=False)
    semantic_sufficiency_verified: bool = field(default=False, init=False)

    def require_current(self, resolve):
        _require_account(self._owner_id)
        for binding in self._bindings:
            check_control()
            _require_account(self._owner_id)
            current = resolve(binding[0])
            if not isinstance(current, SourceSnapshot) or _signature(current) != binding:
                raise EvidenceChangedError(
                    "Fonte alterada, revogada ou fora da conta durante a avaliação."
                )

        _require_account(self._owner_id)


def _value(claim, snapshot):
    offsets = (claim.quote_start, claim.value_start, claim.value_end, claim.quote_end)
    if any(type(x) is not int for x in offsets):
        return None
    qs, start, end, qe = offsets
    if not 0 <= qs <= start < end <= qe <= len(snapshot.text):
        return None
    literal = snapshot.text[start:end]
    if not literal.strip() or len(literal) > 256:
        return None
    if claim.key.kind == "text":
        return literal
    if not re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?", literal):
        return None
    text = snapshot.text
    if start and (text[start - 1].isalnum() or text[start - 1] in "+-"):
        return None
    if end < len(text) and text[end].isalnum():
        return None
    if start >= 2 and text[start - 1] in ".," and text[start - 2].isdigit():
        return None
    if end + 1 < len(text) and text[end] in ".," and text[end + 1].isdigit():
        return None
    return Decimal(literal)


def assess_structured_facts(
    *,
    owner_id: str,
    requirements: Sequence[FactKey],
    claims: Sequence[StructuredClaim],
    resolve: Callable[[str], SourceSnapshot | None],
    authorize: Callable[[], bool],
) -> StructuredAssessment:
    check_control()
    _require_account(owner_id)
    if authorize() is not True:
        raise PermissionError("Avaliação exige autorização atual.")
    _identifier(owner_id)
    if not 1 <= len(requirements) <= 64 or len(claims) > 256:
        raise ValueError("Expected 1..64 requirements and at most 256 claims.")
    if any(not isinstance(key, FactKey) for key in requirements) or len(set(requirements)) != len(
        requirements
    ):
        raise ValueError("Unique typed fact requirements required.")
    if any(
        not isinstance(claim, StructuredClaim) or not isinstance(claim.key, FactKey)
        for claim in claims
    ):
        raise ValueError("Typed fact claims required.")
    values: dict[FactKey, set[Decimal | str]] = {key: set() for key in requirements}
    cached, bindings, rejected = {}, {}, 0
    for claim in claims:
        check_control()
        _require_account(owner_id)
        if authorize() is not True:
            raise PermissionError("Autorização revogada durante a avaliação.")
        _identifier(claim.source_id)
        if claim.source_id not in cached:
            cached[claim.source_id] = resolve(claim.source_id)
        snapshot = cached[claim.source_id]
        if (
            not isinstance(snapshot, SourceSnapshot)
            or snapshot.source_id != claim.source_id
            or snapshot.owner_id != owner_id
            or not snapshot.active
            or snapshot.revision != claim.revision
            or snapshot.digest != claim.digest
            or claim.key not in values
        ):
            rejected += 1
            continue
        value = _value(claim, snapshot)
        if value is None:
            rejected += 1
            continue
        values[claim.key].add(value)
        bindings[snapshot.source_id] = _signature(snapshot)
    check_control()
    if authorize() is not True:
        raise PermissionError("Autorização revogada durante a avaliação.")
    missing = sum(not items for items in values.values())
    conflicts = sum(len(items) > 1 for items in values.values())
    result = StructuredAssessment(
        "contradictory" if conflicts else "missing" if missing else "unverified",
        missing,
        conflicts,
        rejected,
        len(bindings),
        tuple(bindings.values()),
        owner_id,
    )
    result.require_current(resolve)
    check_control()
    if authorize() is not True:
        raise PermissionError("Autorização revogada durante a avaliação.")
    return result
