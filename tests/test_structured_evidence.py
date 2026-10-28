from dataclasses import replace

import pytest

from core.rag_verification import SelectiveVerifier
from core.structured_evidence import (
    EvidenceChangedError,
    FactKey,
    SourceSnapshot,
    StructuredClaim,
    assess_structured_facts,
)


KEY = FactKey("product-A", "minimum_stock", "unit", "2026-10")


@pytest.fixture(autouse=True)
def authenticated_account():
    from core.resource_access import Principal, bind_principal

    with bind_principal(Principal("owner", "user", (("knowledge", ("read",)),))):
        yield


def claim(snapshot, key=KEY, literal="10"):
    start = snapshot.text.index(literal)
    return StructuredClaim(
        key,
        snapshot.source_id,
        snapshot.revision,
        snapshot.digest,
        0,
        len(snapshot.text),
        start,
        start + len(literal),
    )


def assess(sources, claims, requirements=(KEY,), **overrides):
    options = {
        "owner_id": "owner",
        "requirements": requirements,
        "claims": claims,
        "resolve": sources.get,
        "authorize": lambda: True,
    }
    options.update(overrides)
    return assess_structured_facts(**options)


def controller(**overrides):
    options = {
        "enabled": True,
        "profile_validated": True,
        "estimated_seconds": 0.1,
        "max_seconds": 1,
    }
    options.update(overrides)
    return SelectiveVerifier(**options)


def verify(sources, claims, requirements=(KEY,), **overrides):
    options = {
        "owner_id": "owner",
        "requirements": requirements,
        "claims": claims,
        "resolve": sources.get,
        "authorize": lambda: True,
        "remaining_seconds": 1,
        "is_resident": lambda: True,
        "infer": lambda deadline: pytest.fail("Inference"),
    }
    options.update(overrides)
    return controller().verify_structured(**options)


def test_claimed_owner_cannot_override_authenticated_identity():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    with pytest.raises(PermissionError):
        assess({"a": a}, [claim(a)], owner_id="another-account")


def test_module_revocation_during_inference_blocks_delivery(monkeypatch):
    import core.resource_access as access

    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")

    def infer(deadline):
        monkeypatch.setattr(
            access, "current_principal", lambda: access.Principal("owner", "user", ())
        )
        return True

    with pytest.raises(PermissionError):
        verify({"a": a}, [claim(a)], infer=infer)


def test_conflicting_structured_values_skip_inference():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    b = SourceSnapshot("b", "owner", "v1", "Minimum: 20 units.")
    result, outcome = verify({"a": a, "b": b}, [claim(a), claim(b, literal="20")])
    assert result.conflicting_requirements == 1
    assert outcome.status == "conflicting_evidence" and not outcome.invoked


def test_decimal_equivalence_never_approves_semantics():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    b = SourceSnapshot("b", "owner", "v1", "Minimum: 10.00 units.")
    result = assess({"a": a, "b": b}, [claim(a), claim(b, literal="10.00")])
    assert result.evidence_state == "unverified" and not result.semantic_sufficiency_verified


def test_every_compound_requirement_is_needed():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    other = replace(KEY, attribute="reorder_lead_days", unit="day")
    result, outcome = verify({"a": a}, [claim(a)], (KEY, other))
    assert result.missing_requirements == 1
    assert outcome.status == "missing_evidence"


@pytest.mark.parametrize(
    "scope",
    [
        replace(KEY, period="2026-09"),
        replace(KEY, unit="kg"),
        replace(KEY, subject="other-product"),
    ],
)
def test_other_time_units_and_entities_do_not_fill_requested_fact(scope):
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    result = assess({"a": a}, [claim(a, key=scope)])
    assert result.evidence_state == "missing" and result.rejected_claims == 1


@pytest.mark.parametrize("defect", ["foreign", "revoked", "revision", "digest", "offset"])
def test_untrusted_or_stale_anchors_never_supply_evidence(defect):
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    anchored = claim(a)
    if defect == "foreign":
        a = replace(a, owner_id="another-account")
    elif defect == "revoked":
        a = replace(a, active=False)
    elif defect == "revision":
        a = replace(a, revision="v2")
    elif defect == "digest":
        a = replace(a, text="Minimum: 20 units.")
    else:
        anchored = replace(anchored, value_start=True)
    result = assess({"a": a}, [anchored])
    assert result.evidence_state == "missing" and result.source_count == 0


@pytest.mark.parametrize(
    "text,literal",
    [("Minimum: 100 units.", "10"), ("Minimum: 10,5 units.", "10"), ("Minimum: -10 units.", "10")],
)
def test_numeric_substrings_cannot_masquerade_as_whole_values(text, literal):
    a = SourceSnapshot("a", "owner", "v1", text)
    assert assess({"a": a}, [claim(a, literal=literal)]).evidence_state == "missing"


def test_changed_source_during_model_inference_blocks_positive_delivery():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    sources = {"a": a}

    def infer(deadline):
        sources["a"] = replace(a, text="Minimum: 20 units.")
        return True

    with pytest.raises(EvidenceChangedError):
        verify(sources, [claim(a)], infer=infer)


def test_revocation_during_source_resolution_blocks_assessment():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    allowed = [True]

    def resolve(name):
        allowed[0] = False
        return a

    with pytest.raises(PermissionError):
        assess({}, [claim(a)], resolve=resolve, authorize=lambda: allowed[0])


def test_structured_assessment_time_is_deducted_from_inference_budget():
    a = SourceSnapshot("a", "owner", "v1", "Minimum: 10 units.")
    now = [0.0]

    def resolve(name):
        now[0] = 2
        return a

    result, outcome = controller(clock=lambda: now[0]).verify_structured(
        owner_id="owner",
        requirements=[KEY],
        claims=[claim(a)],
        resolve=resolve,
        authorize=lambda: True,
        remaining_seconds=1,
        is_resident=lambda: True,
        infer=lambda deadline: pytest.fail("Budget was already spent"),
    )
    assert result.evidence_state == "unverified"
    assert outcome.status == "insufficient_budget"
