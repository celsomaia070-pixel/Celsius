from copy import deepcopy

import pytest

from evals.rag_corpus import validate_corpus


@pytest.fixture
def corpus():
    documents = [
        {"id": "a", "owner_id": "owner", "text": "A entrega demora dois dias."},
        {"id": "b", "owner_id": "owner", "text": "O jurídico revisa a minuta."},
    ]
    cases = []
    for split, doc, question in [
        ("calibration", "a", "Qual o prazo de entrega?"),
        ("test", "b", "Quem revisa a minuta?"),
    ]:
        cases.append(
            {
                "id": split + "-positive",
                "family": split + "-positive",
                "split": split,
                "owner_id": "owner",
                "question": question,
                "answerable": True,
                "expected_document_ids": [doc],
                "evidence": [
                    {"document_id": doc, "quote": documents[0 if doc == "a" else 1]["text"]}
                ],
                "rationale": "The source explicitly contains the requested fact.",
            }
        )
        cases.append(
            {
                "id": split + "-negative",
                "family": split + "-negative",
                "split": split,
                "owner_id": "owner",
                "question": "Qual a senha de " + split + "?",
                "answerable": False,
                "expected_document_ids": [],
                "evidence": [],
                "negative_kind": "missing_fact",
                "rationale": "No password in the corpus.",
            }
        )
    return {
        "schema_version": 1,
        "dataset_id": "synthetic-validation-only",
        "origin": "synthetic",
        "review_state": "draft",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }


def test_structure_is_not_semantic_or_independence_approval(corpus):
    summary = validate_corpus(corpus)
    assert summary["structure_valid"]
    assert not summary["quality_gate_approved"]
    assert not summary["semantic_evidence_sufficiency_verified"]
    assert "question" not in summary
    assert len(summary["sha256"]) == 64


@pytest.mark.parametrize(
    "defect",
    [
        "foreign",
        "family",
        "duplicate",
        "missing_quote",
        "false_quote",
        "reviewer",
        "label",
        "schema",
    ],
)
def test_invalid_corpus_is_rejected(corpus, defect):
    if defect == "foreign":
        corpus["documents"][0]["owner_id"] = "another-account"
    elif defect == "family":
        corpus["cases"][2]["family"] = corpus["cases"][0]["family"]
    elif defect == "duplicate":
        corpus["cases"][2]["question"] = corpus["cases"][0]["question"].upper()
    elif defect == "missing_quote":
        corpus["cases"][0]["evidence"] = []
    elif defect == "false_quote":
        corpus["cases"][0]["evidence"][0]["quote"] = "An invented passage."
    elif defect == "reviewer":
        corpus["review_state"] = "reviewed"
    elif defect == "label":
        corpus["cases"][0]["answerable"] = False
    else:
        corpus["schema_version"] = True
    with pytest.raises(ValueError):
        validate_corpus(corpus)


def test_same_content_same_digest_and_changed_content_new_digest(corpus):
    first = validate_corpus(corpus)
    assert first == validate_corpus(deepcopy(corpus))
    corpus["cases"][0]["rationale"] += " Reviewed."
    assert validate_corpus(corpus)["sha256"] != first["sha256"]


def test_file_receipt_contains_no_questions_and_never_overwrites_input(
    corpus, tmp_path, monkeypatch
):
    from core.json_persistence import atomic_write_json, read_json
    from scripts import validate_rag_corpus as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/validate_rag_corpus.py"))
    root = tmp_path / ".tmp/ml329"
    source, output = root / "corpus.json", root / "receipt.json"
    atomic_write_json(source, corpus)
    original = source.read_bytes()
    summary = cli.validate_file(source, output)
    assert read_json(output, {}) == summary
    assert "question" not in output.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="overwrite"):
        cli.validate_file(source, source)
    with pytest.raises(PermissionError):
        cli.validate_file(source, tmp_path / "outside.json")
    assert source.read_bytes() == original
