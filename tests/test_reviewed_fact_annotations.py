from dataclasses import replace

import pytest

from core.resource_access import Principal, bind_principal
from core.reviewed_fact_annotations import parse_reviewed_fact_annotations
from core.structured_evidence import SourceSnapshot, assess_structured_facts


@pytest.fixture
def source():
    return SourceSnapshot("doc-1", "alice", "v1", "Minimum stock: 10 units.")


def annotation(source):
    return {
        "id": "review-1",
        "source_id": source.source_id,
        "source_revision": source.revision,
        "source_digest": source.digest,
        "subject": "product-1",
        "attribute": "minimum_stock",
        "unit": "unit",
        "period": "2026-10",
        "kind": "number",
        "quote": "Minimum stock: 10 units.",
        "value": "10",
    }


def parse(source, **overrides):
    params = {
        "owner_id": "alice",
        "annotations": [annotation(source)],
        "resolve": {source.source_id: source}.get,
        "authorize": lambda: True,
        "reviewed": lambda *_: True,
    }
    params.update(overrides)
    with bind_principal(Principal("alice", "user", (("knowledge", ("read",)),))):
        return parse_reviewed_fact_annotations(**params)


def test_reviewed_anchor_can_be_assessed_but_not_declared_semantically_verified(source):
    claims = parse(source)
    with bind_principal(Principal("alice", "user", (("knowledge", ("read",)),))):
        result = assess_structured_facts(
            owner_id="alice",
            requirements=[claims[0].key],
            claims=claims,
            resolve={source.source_id: source}.get,
            authorize=lambda: True,
        )
    assert result.evidence_state == "unverified"
    assert not result.semantic_sufficiency_verified
    assert source.text[claims[0].value_start : claims[0].value_end] == "10"


@pytest.mark.parametrize(
    "defect", ["unreviewed", "revoked", "changed", "duplicate", "ambiguous", "foreign"]
)
def test_untrusted_or_ambiguous_annotations_are_rejected(source, defect):
    item = annotation(source)
    overrides = {}
    if defect == "unreviewed":
        overrides["reviewed"] = lambda *_: False
    elif defect == "revoked":
        overrides["authorize"] = lambda: False
    elif defect == "changed":
        overrides["resolve"] = lambda _: replace(source, text="Minimum stock: 20 units.")
    elif defect == "duplicate":
        overrides["annotations"] = [item, item]
    elif defect == "ambiguous":
        overrides["resolve"] = lambda _: replace(source, text=source.text * 2)
    elif defect == "foreign":
        overrides["resolve"] = lambda _: replace(source, owner_id="bob")
    with pytest.raises((PermissionError, ValueError)):
        parse(source, **overrides)


def test_scope_change_during_review_blocks_output(source):
    allowed = [True]

    def reviewed(*_):
        allowed[0] = False
        return True

    with pytest.raises(PermissionError):
        parse(source, reviewed=reviewed, authorize=lambda: allowed[0])


def test_unexpected_fields_are_not_trusted(source):
    item = annotation(source)
    item["reviewed"] = "true"
    with pytest.raises(ValueError):
        parse(source, annotations=[item])
