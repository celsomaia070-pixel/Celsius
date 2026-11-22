"""Synthetic-only tests for the label-blinded review handoff packet."""

import hashlib
import json
from copy import deepcopy

import pytest

from core.json_persistence import atomic_write_json
from scripts.prepare_document_review_bundle import (
    build_packet,
    create_packet,
    verify_packet,
)


@pytest.fixture
def synthetic_corpus():
    documents = [
        {"id": "inside-one", "owner_id": "team", "text": "O kit custa 18 unidades."},
        {"id": "inside-two", "owner_id": "team", "text": "A entrega acontece segunda-feira."},
        {"id": "outside", "owner_id": "other", "text": "Senha externa: zero."},
    ]
    cases = []
    for split, source, question in (
        ("calibration", "inside-one", "Quantas unidades contém o kit?"),
        ("test", "inside-two", "Quando acontece a entrega?"),
    ):
        cases.extend(
            [
                {
                    "id": f"{split}-positive",
                    "family": f"{split}-positive",
                    "split": split,
                    "owner_id": "team",
                    "question": question,
                    "answerable": True,
                    "expected_document_ids": [source],
                    "evidence": [
                        {
                            "document_id": source,
                            "quote": next(doc["text"] for doc in documents if doc["id"] == source),
                        }
                    ],
                    "rationale": "GABARITO_INTERNO_RESTRITO",
                },
                {
                    "id": f"{split}-negative",
                    "family": f"{split}-negative",
                    "split": split,
                    "owner_id": "team",
                    "question": f"Qual é a senha interna de {split}?",
                    "answerable": False,
                    "negative_kind": "missing_fact",
                    "expected_document_ids": [],
                    "evidence": [],
                    "rationale": "JUSTIFICATIVA_NEGATIVA_INTERNA",
                },
            ]
        )
    return {
        "schema_version": 1,
        "dataset_id": "review-packet-dev",
        "origin": "synthetic",
        "review_state": "draft",
        "reviewers": [],
        "documents": documents,
        "cases": cases,
    }


@pytest.fixture
def packet(tmp_path, synthetic_corpus):
    source = tmp_path / ".tmp/ml329/synthetic.json"
    packet_dir = tmp_path / ".tmp/ml-review/packet-v1"
    atomic_write_json(source, synthetic_corpus)
    report = create_packet(source, packet_dir, tmp_path)
    return source, packet_dir, report


def test_build_packet_hides_labels_and_corpus_json(synthetic_corpus):
    artifacts = build_packet(synthetic_corpus)
    assert set(artifacts) == {"manifest.json", "review-blind.html", "review-template.json"}
    rendered = artifacts["review-blind.html"].decode()
    blank = json.loads(artifacts["review-template.json"])
    manifest = json.loads(artifacts["manifest.json"])
    assert "GABARITO_INTERNO_RESTRITO" not in rendered
    assert "JUSTIFICATIVA_NEGATIVA_INTERNA" not in rendered
    assert "expected_document_ids" not in rendered
    assert "Categoria negativa" not in rendered
    assert "source_ids" not in rendered
    assert "O kit custa 18 unidades." in rendered
    assert "default-src 'none'" in rendered
    assert blank["reviewer"] == ""
    assert all(case["decision"] is None for case in blank["cases"])
    assert "documents" not in manifest and "cases" not in manifest
    assert manifest["labels_included"] is False
    assert manifest["corpus_included"] is False
    assert manifest["ready_for_freeze"] is False


def test_generated_packet_can_be_verified_without_model_or_corpus(packet):
    source, directory, report = packet
    before = {
        name: (directory / name).read_bytes()
        for name in ("review-blind.html", "review-template.json", "manifest.json")
    }
    original = source.read_bytes()
    assert report["packet_hashes_consistent"] is True
    assert report["independent_review_verified"] is False
    assert report["ready_for_freeze"] is False
    assert report["executed"] is False
    assert verify_packet(directory, source.parents[2]) == report
    assert original == source.read_bytes()
    assert before == {name: (directory / name).read_bytes() for name in before}


def test_packet_refuses_overwrite_and_rejects_outside_paths(packet, tmp_path):
    source, directory, _ = packet
    with pytest.raises(ValueError, match="already exists"):
        create_packet(source, directory, tmp_path)
    with pytest.raises(PermissionError):
        create_packet(source, tmp_path / "outside", tmp_path)
    with pytest.raises(PermissionError):
        create_packet(source, tmp_path / ".tmp/ml-review/nested/name", tmp_path)
    with pytest.raises(PermissionError):
        create_packet(tmp_path / "not-authorized.json", tmp_path / ".tmp/ml-review/new", tmp_path)


@pytest.mark.parametrize("filename", ["review-blind.html", "review-template.json", "manifest.json"])
def test_packet_rejects_mutations(packet, filename):
    source, directory, _ = packet
    with (directory / filename).open("ab") as stream:
        stream.write(b"tampered")
    with pytest.raises((ValueError, json.JSONDecodeError)):
        verify_packet(directory, source.parents[2])


def test_packet_rejects_extra_unexpected_file(packet):
    source, directory, _ = packet
    (directory / "gabarito.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="exactly"):
        verify_packet(directory, source.parents[2])


def test_packet_does_not_accept_modified_filled_form_even_when_rehashed(packet):
    source, directory, _ = packet
    path = directory / "review-template.json"
    form = json.loads(path.read_text(encoding="utf-8"))
    form["cases"][0]["decision"] = "answerable"
    raw = (json.dumps(form, ensure_ascii=False) + "\n").encode()
    path.write_bytes(raw)
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts_sha256"]["review-template.json"] = hashlib.sha256(raw).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="blank"):
        verify_packet(directory, source.parents[2])


def test_rejects_non_synthetic_and_invalid_corpus(synthetic_corpus):
    candidate = deepcopy(synthetic_corpus)
    candidate["origin"] = "authorized_redacted"
    with pytest.raises(ValueError, match="synthetic"):
        build_packet(candidate)
    candidate = deepcopy(synthetic_corpus)
    candidate["cases"][0]["answerable"] = False
    with pytest.raises(ValueError):
        build_packet(candidate)


def test_packet_cli_generates_then_verifies_without_rewrite(
    synthetic_corpus, tmp_path, monkeypatch, capsys
):
    from scripts import prepare_document_review_bundle as cli

    monkeypatch.setattr(
        cli, "__file__", str(tmp_path / "scripts/prepare_document_review_bundle.py")
    )
    source = tmp_path / ".tmp/ml329/corpus.json"
    atomic_write_json(source, synthetic_corpus)
    args = ["--corpus", str(source), "--output-dir", ".tmp/ml-review/handoff-v1"]
    assert cli.main(args) == 0
    output = capsys.readouterr().out
    assert "packet_hashes_consistent" in output
    assert "GABARITO_INTERNO_RESTRITO" not in output
    with pytest.raises(ValueError, match="already exists"):
        cli.main(args)
    assert cli.main(["--verify-dir", ".tmp/ml-review/handoff-v1"]) == 0


@pytest.mark.parametrize(
    "field, value",
    [
        ("review_state", "reviewed"),
        ("reviewers", ["revisor-declarado"]),
    ],
)
def test_packet_rejects_corpus_with_preexisting_review(synthetic_corpus, field, value):
    synthetic_corpus[field] = value
    with pytest.raises(ValueError, match="draft corpus"):
        build_packet(synthetic_corpus)


def test_packet_rejects_forged_manifest_approval(packet):
    source, directory, _ = packet
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["independent_review_verified"] = True
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="cannot assert approval"):
        verify_packet(directory, source.parents[2])


def test_packet_rejects_boolean_manifest_version(packet):
    source, directory, _ = packet
    path = directory / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["packet_schema_version"] = True
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError, match="manifest fields"):
        verify_packet(directory, source.parents[2])


def test_packet_verified_against_original_corpus_without_writes(packet):
    from scripts.prepare_document_review_bundle import verify_packet_against_corpus

    source, directory, _ = packet
    original_corpus = source.read_bytes()
    original_packet = {
        name: (directory / name).read_bytes()
        for name in ("review-blind.html", "review-template.json", "manifest.json")
    }
    check = verify_packet_against_corpus(directory, source, source.parents[2])
    assert check["packet_matches_original_corpus"] is True
    assert check["ready_for_freeze"] is False
    assert check["quality_gate_approved"] is False
    assert check["executed"] is False
    assert source.read_bytes() == original_corpus
    assert all((directory / name).read_bytes() == data for name, data in original_packet.items())


def test_packet_rehashed_together_is_detected_against_original_corpus(packet):
    from scripts.prepare_document_review_bundle import verify_packet_against_corpus

    source, directory, _ = packet
    html_path = directory / "review-blind.html"
    original = html_path.read_bytes()
    tampered = original.replace(b"review-packet-dev", b"review-packet-evi")
    assert tampered != original
    html_path.write_bytes(tampered)
    manifest_path = directory / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["artifacts_sha256"]["review-blind.html"] = hashlib.sha256(tampered).hexdigest()
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    # Existing check can only validate the files against the supplied manifest.
    assert verify_packet(directory, source.parents[2])["packet_hashes_consistent"]
    # Owner-side check recreates exact contents from the original corpus.
    with pytest.raises(ValueError, match="original corpus"):
        verify_packet_against_corpus(directory, source, source.parents[2])


def test_packet_rejects_changed_corpus_after_original_packet_is_built(packet):
    from scripts.prepare_document_review_bundle import verify_packet_against_corpus

    source, directory, _ = packet
    payload = json.loads(source.read_text(encoding="utf-8"))
    payload["documents"][0]["text"] += " Informação posterior."
    payload["cases"][0]["evidence"][0]["quote"] = payload["documents"][0]["text"]
    atomic_write_json(source, payload)
    with pytest.raises(ValueError, match="original corpus"):
        verify_packet_against_corpus(directory, source, source.parents[2])


def test_packet_cli_corpus_check_rejects_invalid_path_and_keeps_approvals_false(
    packet, monkeypatch, capsys
):
    from scripts import prepare_document_review_bundle as cli

    source, directory, _ = packet
    monkeypatch.setattr(
        cli, "__file__", str(source.parents[2] / "scripts/prepare_document_review_bundle.py")
    )
    assert cli.main(["--verify-dir", str(directory), "--corpus", str(source)]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["packet_matches_original_corpus"] is True
    assert report["independent_review_verified"] is False
    assert report["quality_gate_approved"] is False
    with pytest.raises(PermissionError):
        cli.main(
            ["--verify-dir", str(directory), "--corpus", str(source.parents[2] / "outside.json")]
        )
