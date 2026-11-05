"""Synthetic-only publication-race checks for local review HTML sheets."""

import os

import pytest

from core.json_persistence import atomic_write_json
from scripts import prepare_document_review as review_sheet


@pytest.fixture
def source(tmp_path, monkeypatch):
    monkeypatch.setattr(
        review_sheet, "__file__", str(tmp_path / "scripts/prepare_document_review.py")
    )
    documents = [
        {"id": "a", "owner_id": "synthetic-owner", "text": "Prazo previsto de dois dias."},
        {"id": "b", "owner_id": "synthetic-owner", "text": "A equipe valida a nota."},
    ]
    cases = []
    for split, document, question in (
        ("calibration", "a", "Qual o prazo?"),
        ("test", "b", "Quem valida a nota?"),
    ):
        cases.extend(
            [
                {
                    "id": f"{split}-yes",
                    "family": f"{split}-yes",
                    "split": split,
                    "owner_id": "synthetic-owner",
                    "question": question,
                    "answerable": True,
                    "expected_document_ids": [document],
                    "evidence": [
                        {
                            "document_id": document,
                            "quote": next(x["text"] for x in documents if x["id"] == document),
                        }
                    ],
                    "rationale": "PROPOSED_RATIONALE_NOT_FOR_BLIND_SHEET",
                },
                {
                    "id": f"{split}-no",
                    "family": f"{split}-no",
                    "split": split,
                    "owner_id": "synthetic-owner",
                    "question": f"Qual a senha de {split}?",
                    "answerable": False,
                    "expected_document_ids": [],
                    "evidence": [],
                    "negative_kind": "missing_fact",
                    "rationale": "NOT_IN_DOCUMENTS",
                },
            ]
        )
    corpus = {
        "schema_version": 1,
        "dataset_id": "synthetic-sheet-race",
        "origin": "synthetic",
        "review_state": "draft",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }
    path = tmp_path / ".tmp/ml329/corpus.json"
    atomic_write_json(path, corpus)
    return path


def test_sheet_creation_does_not_overwrite_existing_name(source, tmp_path):
    output = tmp_path / ".tmp/ml-review/sheet.html"
    original = source.read_bytes()
    result = review_sheet.prepare(source, output, blind_labels=True)
    expected_html = output.read_bytes()
    assert result["quality_gate_approved"] is False
    assert b"PROPOSED_RATIONALE_NOT_FOR_BLIND_SHEET" not in expected_html
    with pytest.raises(ValueError, match="already exists"):
        review_sheet.prepare(source, output, blind_labels=True)
    assert output.read_bytes() == expected_html
    assert source.read_bytes() == original


def test_sheet_creation_preserves_noncooperating_competitor(source, tmp_path, monkeypatch):
    output = tmp_path / ".tmp/ml-review/sheet.html"
    competitor = b"previously published third-party content"
    real_replace = os.replace
    real_link = os.link
    invoked = []

    def replace_with_race(temp, destination, *args, **kwargs):
        invoked.append("replace")
        output.write_bytes(competitor)
        return real_replace(temp, destination, *args, **kwargs)

    def link_with_race(temp, destination, *args, **kwargs):
        invoked.append("link")
        output.write_bytes(competitor)
        return real_link(temp, destination, *args, **kwargs)

    monkeypatch.setattr(review_sheet.os, "replace", replace_with_race)
    monkeypatch.setattr(review_sheet.os, "link", link_with_race)
    with pytest.raises(FileExistsError):
        review_sheet.prepare(source, output, blind_labels=True)
    assert invoked
    assert output.read_bytes() == competitor
    assert list(output.parent.glob("*.tmp")) == []


def test_sheet_creation_cleans_up_on_publish_failure(source, tmp_path, monkeypatch):
    output = tmp_path / ".tmp/ml-review/sheet.html"

    def unsupported_hardlink(*_args, **_kwargs):
        raise OSError("hard links are unavailable")

    monkeypatch.setattr(review_sheet.os, "link", unsupported_hardlink)
    with pytest.raises(OSError, match="unavailable"):
        review_sheet.prepare(source, output, blind_labels=True)
    assert not output.exists()
    assert list(output.parent.glob("*.tmp")) == []
