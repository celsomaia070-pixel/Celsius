"""Converts externally reviewed, anchored fact annotations into structured claims.

The reviewer callback is a trusted application boundary, not a flag in the input.
The resulting claim still requires live source and authorization checks during assessment.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Literal, cast

from core.operation_control import check_control
from core.structured_evidence import FactKey, SourceSnapshot, StructuredClaim

_FIELDS = frozenset(
    {
        "id",
        "source_id",
        "source_revision",
        "source_digest",
        "subject",
        "attribute",
        "unit",
        "period",
        "kind",
        "quote",
        "value",
    }
)


def parse_reviewed_fact_annotations(
    *,
    owner_id: str,
    annotations: Sequence[Mapping[str, object]],
    resolve: Callable[[str], SourceSnapshot | None],
    authorize: Callable[[], bool],
    reviewed: Callable[[str, str, str], bool],
) -> tuple[StructuredClaim, ...]:
    """Bind reviewed exact quotes to current sources; never infer facts from prose."""
    from core.resource_access import current_principal, require_module

    def guard() -> None:
        check_control()
        require_module("knowledge", "read")
        if current_principal().id != owner_id or authorize() is not True:
            raise PermissionError("Anotação sem acesso atual à fonte.")

    guard()
    if not 1 <= len(annotations) <= 256:
        raise ValueError("Expected 1..256 reviewed annotations.")
    claims: list[StructuredClaim] = []
    seen: set[str] = set()
    for item in annotations:
        guard()
        if not isinstance(item, Mapping) or set(item) != _FIELDS:
            raise ValueError("Unexpected annotation fields.")
        if any(not isinstance(item[name], str) or not item[name] for name in _FIELDS):
            raise ValueError("Annotation fields must be nonempty strings.")
        fields = cast(dict[str, str], item)
        annotation_id = fields["id"]
        source_id = fields["source_id"]
        digest = fields["source_digest"]
        if annotation_id in seen or len(annotation_id) > 256 or len(source_id) > 256:
            raise ValueError("Duplicate or oversized annotation identity.")
        seen.add(annotation_id)
        if reviewed(annotation_id, source_id, digest) is not True:
            raise PermissionError("Anotação sem revisão independente válida.")
        guard()
        snapshot = resolve(source_id)
        guard()
        if (
            not isinstance(snapshot, SourceSnapshot)
            or snapshot.owner_id != owner_id
            or snapshot.source_id != source_id
            or not snapshot.active
            or snapshot.revision != fields["source_revision"]
            or snapshot.digest != digest
        ):
            raise PermissionError("Fonte alterada ou fora do escopo da anotação.")
        quote = fields["quote"]
        value = fields["value"]
        if len(quote) > 2048 or len(value) > 256 or snapshot.text.count(quote) != 1:
            raise ValueError("Quote must identify one bounded passage exactly.")
        if quote.count(value) != 1:
            raise ValueError("Value must identify one exact span in the quote.")
        quote_start = snapshot.text.index(quote)
        value_start = quote_start + quote.index(value)
        if fields["kind"] not in {"number", "text"}:
            raise ValueError("Unsupported fact kind.")
        kind = cast(Literal["number", "text"], fields["kind"])
        key = FactKey(
            fields["subject"], fields["attribute"], fields["unit"], fields["period"], kind
        )
        claims.append(
            StructuredClaim(
                key,
                source_id,
                snapshot.revision,
                snapshot.digest,
                quote_start,
                quote_start + len(quote),
                value_start,
                value_start + len(value),
            )
        )
    guard()
    return tuple(claims)
