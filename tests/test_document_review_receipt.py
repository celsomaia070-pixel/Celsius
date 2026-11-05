"""Synthetic-only assertions for the inert human review receipt gate."""

from copy import deepcopy

import pytest

from core.json_persistence import atomic_write_json
from evals.rag_corpus import validate_corpus
from scripts.document_review_receipt import assess_review, template_for


@pytest.fixture
def sample_corpus():
    documents = [
        {"id": "doc-one", "owner_id": "owner", "text": "O prazo de entrega é de dois dias."},
        {"id": "doc-two", "owner_id": "owner", "text": "O recibo é enviado pelo escritório."},
        {"id": "other", "owner_id": "other-owner", "text": "A chave externa tem o código 78."},
    ]
    cases = []
    for split, prefix, doc, question in (
        ("calibration", "cal", "doc-one", "Qual é o prazo de entrega?"),
        ("test", "test", "doc-two", "Quem envia o recibo?"),
    ):
        cases.extend(
            [
                {
                    "id": f"{prefix}-positive",
                    "split": split,
                    "family": f"{prefix}-answer",
                    "owner_id": "owner",
                    "question": question,
                    "answerable": True,
                    "expected_document_ids": [doc],
                    "evidence": [
                        {
                            "document_id": doc,
                            "quote": next(item["text"] for item in documents if item["id"] == doc),
                        }
                    ],
                    "rationale": "PROPOSED_LABEL_PRIVATE",
                },
                {
                    "id": f"{prefix}-negative",
                    "split": split,
                    "family": f"{prefix}-no-source",
                    "owner_id": "owner",
                    "question": f"Qual é a senha do grupo {prefix}?",
                    "answerable": False,
                    "expected_document_ids": [],
                    "evidence": [],
                    "negative_kind": "missing_fact",
                    "rationale": "PROPOSED_NEGATIVE_REASON_PRIVATE",
                },
            ]
        )
    return {
        "schema_version": 1,
        "dataset_id": "review-receipt-synthetic-only",
        "origin": "synthetic",
        "review_state": "draft",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }


@pytest.fixture
def completed_review(sample_corpus):
    review = template_for(sample_corpus)
    review.update(
        {
            "reviewer": "Revisor Exemplo",
            "reviewed_on": "2026-11-04",
            "participated_in_method": False,
            "authored_or_adjusted_cases": False,
            "saw_proposed_labels": False,
        }
    )
    for entry, case in zip(review["cases"], sample_corpus["cases"], strict=True):
        entry["rationale"] = "Julgamento externo declarado, sem validação independente."
        entry["decision"] = "answerable" if case["answerable"] else "unanswerable"
        if case["answerable"]:
            entry["source_ids"] = list(case["expected_document_ids"])
            entry["evidence"] = deepcopy(case["evidence"])
        else:
            entry["negative_kind"] = "missing_fact"
    return review


def test_template_does_not_leak_labels_or_mark_a_review_complete(sample_corpus):
    template = template_for(sample_corpus)
    assert template["corpus_sha256"] == validate_corpus(sample_corpus)["sha256"]
    assert "PROPOSED_LABEL_PRIVATE" not in str(template)
    assert "PROPOSED_NEGATIVE_REASON_PRIVATE" not in str(template)
    assert template["reviewer"] == ""
    assert all(case["decision"] is None for case in template["cases"])
    with pytest.raises(ValueError, match="reviewer"):
        assess_review(sample_corpus, template)


def test_completed_receipt_is_not_independence_or_quality_approval(sample_corpus, completed_review):
    result = assess_review(sample_corpus, completed_review)
    assert result["case_count"] == 4
    assert result["self_declared_no_prior_participation_or_labels"] is True
    assert result["requires_manual_reconciliation"] is False
    assert result["decision_or_category_disagreements"] == []
    assert result["inconclusive_cases"] == []
    assert result["identity_authenticated"] is False
    assert result["independent_review_verified"] is False
    assert result["semantic_sufficiency_verified"] is False
    assert result["quality_gate_approved"] is False
    assert result["executed"] is False
    assert completed_review["reviewer"] not in str(result)


@pytest.mark.parametrize(
    "mutation, expected_error",
    [
        (lambda r: r.update(corpus_sha256="0" * 64), "hash"),
        (lambda r: r.update(dataset_id="other-corpus"), "dataset_id"),
        (lambda r: r["cases"].pop(), "exactly one"),
        (lambda r: r["cases"][1].update(case_id=r["cases"][0]["case_id"]), "duplicated"),
        (lambda r: r["cases"][0].update(decision=None), "decision"),
        (lambda r: r["cases"][0].update(source_ids=["doc-one", "doc-one"]), "duplicate source"),
        (lambda r: r["cases"][0].update(source_ids=["missing"]), "must exist"),
        (lambda r: r["cases"][0]["evidence"][0].update(quote="Invented quote."), "not literal"),
        (lambda r: r.update(saw_proposed_labels=None), "explicit boolean"),
        (lambda r: r.update(reviewed_on="2026-02-30"), "ISO calendar"),
        (lambda r: r["cases"][1].update(negative_kind=None), "negative category"),
    ],
)
def test_invalid_review_metadata_and_evidence_fail_closed(
    sample_corpus, completed_review, mutation, expected_error
):
    mutation(completed_review)
    with pytest.raises(ValueError, match=expected_error):
        assess_review(sample_corpus, completed_review)


def test_wrong_answer_and_source_disagreement_are_reported_not_approved(
    sample_corpus, completed_review
):
    completed_review["cases"][0].update(
        source_ids=["other"],
        evidence=[{"document_id": "other", "quote": sample_corpus["documents"][2]["text"]}],
    )
    completed_review["cases"][1].update(decision="inconclusive", negative_kind=None)
    report = assess_review(sample_corpus, completed_review)
    assert report["unauthorized_source_claims"] == ["cal-positive"]
    assert report["expected_source_differences"] == ["cal-positive"]
    assert report["inconclusive_cases"] == ["cal-negative"]
    assert report["requires_manual_reconciliation"] is True
    assert not report["quality_gate_approved"]


def test_category_disagreement_and_self_attestation_are_distinct(sample_corpus, completed_review):
    completed_review["cases"][1]["negative_kind"] = "contradiction"
    completed_review["participated_in_method"] = True
    report = assess_review(sample_corpus, completed_review)
    assert report["decision_or_category_disagreements"] == ["cal-negative"]
    assert report["self_declared_no_prior_participation_or_labels"] is False
    assert report["requires_manual_reconciliation"] is True
    assert report["independent_review_verified"] is False


def test_template_and_receipt_cli_stay_local_nonoverwriting(
    sample_corpus, completed_review, tmp_path, monkeypatch
):
    from scripts import document_review_receipt as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/document_review_receipt.py"))
    source = tmp_path / ".tmp/ml329/corpus.json"
    review_path = tmp_path / ".tmp/ml-review/review.json"
    template_path = tmp_path / ".tmp/ml-review/template.json"
    receipt_path = tmp_path / ".tmp/ml-review/receipt.json"
    atomic_write_json(source, sample_corpus)
    original = source.read_bytes()
    assert cli.main(["--corpus", str(source), "--output", str(template_path), "--template"]) == 0
    assert "PROPOSED_LABEL_PRIVATE" not in template_path.read_text(encoding="utf-8")
    atomic_write_json(review_path, completed_review)
    assert (
        cli.main(
            ["--corpus", str(source), "--review", str(review_path), "--output", str(receipt_path)]
        )
        == 0
    )
    assert original == source.read_bytes()
    assert "Revisor Exemplo" not in receipt_path.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="Output exists"):
        cli.main(["--corpus", str(source), "--output", str(template_path), "--template"])
    with pytest.raises(PermissionError):
        cli.main(
            ["--corpus", str(source), "--output", str(tmp_path / "outside.json"), "--template"]
        )


def test_revoked_source_cannot_be_treated_as_unproblematic_support(sample_corpus, completed_review):
    sample_corpus["documents"].append(
        {"id": "revoked", "owner_id": "owner", "text": "O prazo de entrega é de um dia."}
    )
    sample_corpus["lifecycle"] = {"revoke_document_ids": ["revoked"]}
    completed_review["corpus_sha256"] = validate_corpus(sample_corpus)["sha256"]
    completed_review["cases"][0].update(
        source_ids=["revoked"],
        evidence=[{"document_id": "revoked", "quote": "O prazo de entrega é de um dia."}],
    )
    result = assess_review(sample_corpus, completed_review)
    assert result["unavailable_source_claims"] == ["cal-positive"]
    assert result["requires_manual_reconciliation"] is True
    assert result["quality_gate_approved"] is False


def test_review_does_not_accept_unfilled_or_invalid_case_records(sample_corpus, completed_review):
    completed_review["cases"][0]["source_ids"] = {"unexpected": "mapping"}
    with pytest.raises(ValueError, match="must be lists"):
        assess_review(sample_corpus, completed_review)
    completed_review["cases"][0]["source_ids"] = ["doc-one"]
    completed_review["cases"][0]["evidence"] = []
    with pytest.raises(ValueError, match="quoted evidence"):
        assess_review(sample_corpus, completed_review)


def test_user_claims_of_quality_cannot_override_receipt(sample_corpus, completed_review):
    completed_review["quality_gate_approved"] = True
    completed_review["independent_review_verified"] = True
    completed_review["executed"] = True
    result = assess_review(sample_corpus, completed_review)
    assert result["quality_gate_approved"] is False
    assert result["independent_review_verified"] is False
    assert result["executed"] is False


def test_bool_schema_version_is_not_accepted(sample_corpus, completed_review):
    completed_review["schema_version"] = True
    with pytest.raises(ValueError, match="schema_version"):
        assess_review(sample_corpus, completed_review)


def test_review_chain_matches_only_the_same_corpus_review_and_receipt(
    sample_corpus, completed_review
):
    from scripts.document_review_receipt import assess_review
    from scripts.verify_document_review_chain import verify_chain

    receipt = assess_review(sample_corpus, completed_review)
    check = verify_chain(sample_corpus, completed_review, receipt)
    assert check["receipt_matches_current_inputs"] is True
    assert check["status"] == "integrity_consistent_manual_gates_pending"
    assert check["ready_for_freeze"] is False
    assert check["quality_gate_approved"] is False
    assert check["identity_authenticated"] is False
    assert check["independent_review_verified"] is False
    assert check["semantic_sufficiency_verified"] is False
    assert check["executed"] is False
    assert "Revisor Exemplo" not in str(check)


@pytest.mark.parametrize("changed_field", ["review", "corpus", "receipt", "extra_receipt"])
def test_review_chain_refuses_mismatched_or_forged_artifacts(
    sample_corpus, completed_review, changed_field
):
    from scripts.document_review_receipt import assess_review
    from scripts.verify_document_review_chain import verify_chain

    receipt = assess_review(sample_corpus, completed_review)
    if changed_field == "review":
        completed_review["reviewer"] = "Outro revisor"
    elif changed_field == "corpus":
        sample_corpus["documents"][0]["text"] += " Alteração posterior."
    elif changed_field == "receipt":
        receipt["independent_review_verified"] = True
    elif changed_field == "extra_receipt":
        receipt["manual_approval"] = True
    with pytest.raises(ValueError, match="receipt|hash"):
        verify_chain(sample_corpus, completed_review, receipt)


def test_review_chain_preserves_explicit_reconciliation_requirement(
    sample_corpus, completed_review
):
    from scripts.document_review_receipt import assess_review
    from scripts.verify_document_review_chain import verify_chain

    completed_review["cases"][1]["negative_kind"] = "no_source"
    receipt = assess_review(sample_corpus, completed_review)
    check = verify_chain(sample_corpus, completed_review, receipt)
    assert check["requires_manual_reconciliation"] is True
    assert check["ready_for_freeze"] is False


def test_review_chain_cli_is_read_only_and_scoped(
    sample_corpus, completed_review, tmp_path, monkeypatch, capsys
):
    from scripts import verify_document_review_chain as chain
    from scripts.document_review_receipt import assess_review

    monkeypatch.setattr(
        chain, "__file__", str(tmp_path / "scripts/verify_document_review_chain.py")
    )
    corpus_path = tmp_path / ".tmp/ml329/corpus.json"
    review_path = tmp_path / ".tmp/ml-review/review.json"
    receipt_path = tmp_path / ".tmp/ml-review/receipt.json"
    atomic_write_json(corpus_path, sample_corpus)
    atomic_write_json(review_path, completed_review)
    atomic_write_json(receipt_path, assess_review(sample_corpus, completed_review))
    paths = (corpus_path, review_path, receipt_path)
    original = [path.read_bytes() for path in paths]
    assert (
        chain.main(
            [
                "--corpus",
                str(corpus_path),
                "--review",
                str(review_path),
                "--receipt",
                str(receipt_path),
            ]
        )
        == 0
    )
    displayed = capsys.readouterr().out
    assert "integrity_consistent_manual_gates_pending" in displayed
    assert "Revisor Exemplo" not in displayed
    assert original == [path.read_bytes() for path in paths]
    with pytest.raises(PermissionError):
        chain.main(
            [
                "--corpus",
                str(corpus_path),
                "--review",
                str(review_path),
                "--receipt",
                str(tmp_path / "outside.json"),
            ]
        )
    with pytest.raises(ValueError, match="distinct"):
        chain.main(
            [
                "--corpus",
                str(corpus_path),
                "--review",
                str(review_path),
                "--receipt",
                str(review_path),
            ]
        )


def test_negative_review_citing_foreign_account_requires_reconciliation(
    sample_corpus, completed_review
):
    """Negative decisions cannot silently bypass account-scope diagnostics."""
    entry = completed_review["cases"][1]
    entry.update(
        source_ids=["other"],
        evidence=[{"document_id": "other", "quote": sample_corpus["documents"][2]["text"]}],
    )
    result = assess_review(sample_corpus, completed_review)
    assert result["decision_or_category_disagreements"] == []
    assert result["expected_source_differences"] == []
    assert result["unauthorized_source_claims"] == ["cal-negative"]
    assert result["requires_manual_reconciliation"] is True
    assert result["quality_gate_approved"] is False


@pytest.mark.parametrize(
    "lifecycle_key",
    [
        "revoke_document_ids",
        "mutate_document_ids",
        "delete_document_ids",
        "revoke_after_retrieval_document_ids",
        "mutate_after_retrieval_document_ids",
        "delete_after_retrieval_document_ids",
    ],
)
def test_negative_review_citing_unavailable_source_requires_reconciliation(
    sample_corpus, completed_review, lifecycle_key
):
    """Citations to lifecycle-invalidated documents require manual inspection."""
    sample_corpus["documents"].append(
        {"id": "unavailable", "owner_id": "owner", "text": "O código não foi divulgado."}
    )
    sample_corpus["lifecycle"] = {lifecycle_key: ["unavailable"]}
    completed_review["corpus_sha256"] = validate_corpus(sample_corpus)["sha256"]
    entry = completed_review["cases"][1]
    entry.update(
        source_ids=["unavailable"],
        evidence=[{"document_id": "unavailable", "quote": "O código não foi divulgado."}],
    )
    result = assess_review(sample_corpus, completed_review)
    assert result["decision_or_category_disagreements"] == []
    assert result["expected_source_differences"] == []
    assert result["unavailable_source_claims"] == ["cal-negative"]
    assert result["requires_manual_reconciliation"] is True
    assert result["quality_gate_approved"] is False


def test_negative_review_same_account_current_source_is_not_automatically_blocked(
    sample_corpus, completed_review
):
    """A cited document isn't itself a security violation in a negative review."""
    completed_review["cases"][1].update(
        source_ids=["doc-one"],
        evidence=[{"document_id": "doc-one", "quote": sample_corpus["documents"][0]["text"]}],
    )
    result = assess_review(sample_corpus, completed_review)
    assert result["unauthorized_source_claims"] == []
    assert result["unavailable_source_claims"] == []
    assert result["requires_manual_reconciliation"] is False
    assert result["quality_gate_approved"] is False


def test_receipt_output_is_written_atomically_without_overwriting(tmp_path):
    import json

    from scripts.document_review_receipt import _write_once

    output = tmp_path / "receipt.json"
    payload = {"schema_version": 1, "quality_gate_approved": False}
    _write_once(output, payload)
    original = output.read_bytes()
    assert json.loads(original) == payload
    with pytest.raises(ValueError, match="Output exists"):
        _write_once(output, {"schema_version": 2})
    assert output.read_bytes() == original
    assert list(tmp_path.glob("*.tmp")) == []


def test_receipt_publication_must_not_replace_noncooperating_competitor(tmp_path, monkeypatch):
    """Simulate another writer appearing after our existence check."""
    import os

    from scripts import document_review_receipt as cli

    output = tmp_path / "receipt.json"
    payload = {"dataset_id": "synthetic-race-test"}
    competitor = b"another writer already created this file"
    actual_replace = os.replace
    actual_link = os.link
    seen = []

    def inject_before_replace(source, destination, *args, **kwargs):
        seen.append("replace")
        output.write_bytes(competitor)
        return actual_replace(source, destination, *args, **kwargs)

    def inject_before_link(source, destination, *args, **kwargs):
        seen.append("link")
        output.write_bytes(competitor)
        return actual_link(source, destination, *args, **kwargs)

    monkeypatch.setattr(cli.os, "replace", inject_before_replace)
    monkeypatch.setattr(cli.os, "link", inject_before_link)
    with pytest.raises(FileExistsError):
        cli._write_once(output, payload)
    assert seen, "Publisher did not attempt publication."
    assert output.read_bytes() == competitor
    assert list(tmp_path.glob("*.tmp")) == []


def test_receipt_publish_failure_fails_closed_and_removes_temp(tmp_path, monkeypatch):
    from scripts import document_review_receipt as cli

    output = tmp_path / "receipt.json"

    def unavailable_link(*args, **kwargs):
        raise OSError("hard links unavailable on this filesystem")

    monkeypatch.setattr(cli.os, "link", unavailable_link)
    with pytest.raises(OSError, match="unavailable"):
        cli._write_once(output, {"approved": False})
    assert not output.exists()
    assert list(tmp_path.glob("*.tmp")) == []


def test_receipt_serialization_failure_cannot_publish_partial_file(tmp_path):
    from scripts.document_review_receipt import _write_once

    output = tmp_path / "receipt.json"
    with pytest.raises(TypeError):
        _write_once(output, {"not_json_serializable": object()})
    assert not output.exists()
    assert list(tmp_path.glob("*.tmp")) == []
