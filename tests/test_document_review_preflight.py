"""Read-only preflight tests with synthetic-only candidate and prior corpora."""

import json
from copy import deepcopy

import pytest

from core.json_persistence import atomic_write_json
from scripts.preflight_document_review_bundle import review_readiness
from scripts.prepare_document_review_bundle import create_packet


def _corpus(label: str) -> dict:
    documents = [
        {"id": "doc-a", "owner_id": "team", "text": f"{label}: entrada autorizada por boleto."},
        {"id": "doc-b", "owner_id": "team", "text": f"{label}: saída às dezessete horas."},
    ]
    cases = []
    for split, doc_id, phrase in (
        ("calibration", "doc-a", "Como a entrada é autorizada?"),
        ("test", "doc-b", "Em qual horário a saída ocorre?"),
    ):
        cases.extend(
            [
                {
                    "id": f"{split}-yes",
                    "split": split,
                    "family": f"{split}-yes",
                    "owner_id": "team",
                    "question": f"{label}: {phrase}",
                    "answerable": True,
                    "expected_document_ids": [doc_id],
                    "evidence": [
                        {
                            "document_id": doc_id,
                            "quote": documents[0 if doc_id == "doc-a" else 1]["text"],
                        }
                    ],
                    "rationale": "Proposta para teste estrutural.",
                },
                {
                    "id": f"{split}-no",
                    "split": split,
                    "family": f"{split}-no",
                    "owner_id": "team",
                    "question": f"{label}: Qual é a senha do grupo {split}?",
                    "answerable": False,
                    "expected_document_ids": [],
                    "evidence": [],
                    "negative_kind": "missing_fact",
                    "rationale": "Fato ausente.",
                },
            ]
        )
    return {
        "schema_version": 1,
        "dataset_id": f"{label}-dry-run",
        "review_state": "draft",
        "origin": "synthetic",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }


@pytest.fixture
def prepared(tmp_path):
    candidate_path = tmp_path / ".tmp/ml329/candidate.json"
    prior_path = tmp_path / ".tmp/ml329/prior.json"
    bundle_path = tmp_path / ".tmp/ml-review/bundle-test"
    atomic_write_json(candidate_path, _corpus("CANDIDATO"))
    atomic_write_json(prior_path, _corpus("ANTERIOR"))
    create_packet(candidate_path, bundle_path, tmp_path)
    return tmp_path, candidate_path, prior_path, bundle_path


def test_preflight_passes_exact_reuse_checks_without_claiming_independence(prepared):
    root, candidate, prior, bundle = prepared
    originals = [p.read_bytes() for p in (candidate, prior)]
    report = review_readiness(candidate, bundle, [prior], root)
    assert report["status"] == "manual_review_still_required"
    assert report["packet_matches_original_corpus"] is True
    assert report["prior_corpus_count"] == 1
    assert report["exact_reuse_checks_passed"] is True
    assert report["exact_question_overlap_count"] == 0
    assert report["normalized_document_overlap_count"] == 0
    assert report["semantic_novelty_verified"] is False
    assert report["independent_human_review_verified"] is False
    assert report["quality_gate_approved"] is False
    assert report["ready_for_freeze"] is False
    assert report["executed"] is False
    assert originals == [p.read_bytes() for p in (candidate, prior)]


def test_preflight_flags_reused_test_questions_and_documents(prepared):
    root, candidate, prior, bundle = prepared
    atomic_write_json(prior, _corpus("CANDIDATO"))
    report = review_readiness(candidate, bundle, [prior], root)
    assert report["status"] == "exact_reuse_or_split_overlap_detected"
    assert not report["exact_reuse_checks_passed"]
    assert report["exact_question_overlap_count"] == 2
    assert report["normalized_document_overlap_count"] == 2
    assert report["ready_for_freeze"] is False


def test_preflight_refuses_packet_from_changed_corpus(prepared):
    root, candidate, prior, bundle = prepared
    payload = deepcopy(_corpus("CANDIDATO"))
    payload["documents"][0]["text"] += " Revisão posterior."
    payload["cases"][0]["evidence"][0]["quote"] = payload["documents"][0]["text"]
    atomic_write_json(candidate, payload)
    with pytest.raises(ValueError, match="original corpus"):
        review_readiness(candidate, bundle, [prior], root)


def test_preflight_rejects_prior_paths_outside_directory_and_duplicates(prepared):
    root, candidate, prior, bundle = prepared
    with pytest.raises(PermissionError):
        review_readiness(candidate, bundle, [root / "outside.json"], root)
    with pytest.raises(ValueError, match="repeated"):
        review_readiness(candidate, bundle, [prior, prior], root)
    with pytest.raises(ValueError, match="between 1 and 20"):
        review_readiness(candidate, bundle, [], root)
    with pytest.raises(ValueError, match="between 1 and 20"):
        review_readiness(candidate, bundle, [prior] * 21, root)


def test_preflight_cli_reports_only_safe_metadata_and_exit_code(prepared, monkeypatch, capsys):
    from scripts import preflight_document_review_bundle as cli

    root, candidate, prior, bundle = prepared
    monkeypatch.setattr(cli, "__file__", str(root / "scripts/preflight_document_review_bundle.py"))
    args = ["--corpus", str(candidate), "--packet-dir", str(bundle), "--prior", str(prior)]
    assert cli.main(args) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["exact_reuse_checks_passed"] is True
    assert "entrada autorizada" not in json.dumps(output)
    assert "CANDIDATO: Como" not in json.dumps(output)
    atomic_write_json(prior, _corpus("CANDIDATO"))
    assert cli.main(args) == 2
    output = json.loads(capsys.readouterr().out)
    assert output["exact_reuse_checks_passed"] is False


def test_preflight_detects_corpus_changed_between_packet_check_and_overlap(prepared, monkeypatch):
    """A second read must not silently switch the version being compared."""
    from scripts import preflight_document_review_bundle as cli

    root, candidate, prior, bundle = prepared
    real_load = cli._load_limited
    changed = False

    def load_after_source_change(path):
        nonlocal changed
        if path == candidate and not changed:
            changed = True
            updated = deepcopy(_corpus("CANDIDATO"))
            updated["documents"][0]["text"] += " Edição após conferir o pacote."
            updated["cases"][0]["evidence"][0]["quote"] = updated["documents"][0]["text"]
            atomic_write_json(candidate, updated)
        return real_load(path)

    monkeypatch.setattr(cli, "_load_limited", load_after_source_change)
    with pytest.raises(ValueError, match="changed between|hash.*packet|corpus.*packet"):
        review_readiness(candidate, bundle, [prior], root)
    assert changed
