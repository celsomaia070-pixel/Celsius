import hashlib
from copy import deepcopy
from pathlib import Path

import pytest

from core.json_persistence import read_json
from evals.rag_corpus import preflight_independent_test, validate_corpus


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


def test_guided_regression_corpus_preserves_scope_conditions_and_provenance():
    candidate = read_json(Path("evals/corpora/laboratorio_regressao_guiada_v1.json"), {})
    summary = validate_corpus(candidate)
    assert summary["cases"] == 9
    assert summary["documents"] == 11
    assert candidate["review_state"] == "draft"
    assert not summary["quality_gate_approved"]
    assert (
        candidate["annotation_provenance"]["intended_use"]
        == "observed_regression_not_acceptance_holdout"
    )
    by_id = {case["id"]: case for case in candidate["cases"]}
    assert "0,5%" in by_id["lab-test-01"]["question"]
    assert "após a admissão" in by_id["lab-test-02"]["question"]
    assert "novos técnicos" in by_id["lab-test-02"]["question"]
    assert "dias úteis" in by_id["lab-test-03"]["question"]
    assert by_id["lab-test-06"]["question"] == "A calibração deste equipamento está aprovada?"
    assert summary["lifecycle"]["revoke_document_ids"] == ["calibracao-antiga"]


def test_review_sheet_escapes_document_instructions_and_does_not_approve(corpus):
    from scripts.prepare_document_review import render_review

    corpus["documents"][0]["text"] += '<script>alert("unsafe")</script>'
    rendered, summary = render_review(corpus)
    assert "<script>" not in rendered
    assert "&lt;script&gt;" in rendered
    assert "default-src 'none'" in rendered
    assert not summary["quality_gate_approved"]
    corpus["origin"] = "authorized_redacted"
    with pytest.raises(ValueError):
        render_review(corpus)


def test_review_export_is_local_versioned_and_preserves_corpus(corpus, tmp_path, monkeypatch):
    from core.json_persistence import atomic_write_json
    from scripts import prepare_document_review as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/prepare_document_review.py"))
    source = tmp_path / ".tmp/ml329/source.json"
    output = tmp_path / ".tmp/ml-review/review.html"
    atomic_write_json(source, corpus)
    original = source.read_bytes()
    cli.prepare(source, output)
    assert output.is_file()
    assert source.read_bytes() == original
    with pytest.raises(ValueError, match="already exists"):
        cli.prepare(source, output)
    with pytest.raises(PermissionError):
        cli.prepare(source, tmp_path / "outside.html")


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


def test_expected_source_crossing_calibration_and_test_is_reported(corpus):
    corpus["cases"][2]["expected_document_ids"] = ["a"]
    corpus["cases"][2]["evidence"] = [{"document_id": "a", "quote": corpus["documents"][0]["text"]}]
    assert validate_corpus(corpus)["expected_sources_crossing_splits"] == 1


def test_expected_text_crossing_splits_is_reported_even_with_new_id(corpus):
    corpus["documents"][1]["text"] = corpus["documents"][0]["text"].upper()
    corpus["cases"][2]["evidence"][0]["quote"] = corpus["documents"][1]["text"]
    summary = validate_corpus(corpus)
    assert summary["expected_sources_crossing_splits"] == 0
    assert summary["normalized_expected_texts_crossing_splits"] == 1


def test_holdout_preflight_detects_previously_seen_normalized_questions(corpus):
    candidate = deepcopy(corpus)
    candidate["cases"][2]["question"] = candidate["cases"][2]["question"].upper()
    result = preflight_independent_test(candidate, [corpus])
    assert result["exact_question_overlap_count"] == 2
    assert result["exact_overlap_check_passed"] is False
    assert result["test_frozen"] is False
    assert result["independent_human_review_verified"] is False
    assert result["quality_gate_approved"] is False
    assert "question" not in result


def test_holdout_preflight_does_not_claim_independence_when_questions_differ(corpus):
    candidate = deepcopy(corpus)
    candidate["cases"][2]["question"] = "Quem assina a minuta?"
    candidate["cases"][3]["question"] = "Onde fica a chave secreta?"
    result = preflight_independent_test(candidate, [corpus])
    assert result["exact_question_overlap_count"] == 0
    assert result["exact_overlap_check_passed"] is True
    assert result["normalized_document_overlap_count"] == 2
    assert result["normalized_document_overlap_check_passed"] is False
    assert result["exact_reuse_checks_passed"] is False
    assert result["semantic_novelty_verified"] is False
    assert result["test_frozen"] is False
    with pytest.raises(ValueError):
        preflight_independent_test(candidate, [])


def test_holdout_preflight_flags_reused_document_text_despite_new_ids(corpus):
    candidate = deepcopy(corpus)
    candidate["documents"][1]["id"] = "different-id"
    candidate["documents"][1]["text"] = candidate["documents"][1]["text"].upper()
    candidate["cases"][2]["expected_document_ids"] = ["different-id"]
    candidate["cases"][2]["evidence"][0] = {
        "document_id": "different-id",
        "quote": candidate["documents"][1]["text"],
    }
    result = preflight_independent_test(candidate, [corpus])
    assert result["normalized_document_overlap_count"] == 2
    assert not result["normalized_document_overlap_check_passed"]
    assert not result["exact_reuse_checks_passed"]
    assert "documents" not in result


def test_exact_reuse_checks_pass_only_for_distinct_questions_documents_and_splits(corpus):
    candidate = deepcopy(corpus)
    candidate["documents"][0]["text"] = "A auditoria interna ocorre anualmente."
    candidate["documents"][1]["text"] = "O almoxarifado confere o lote."
    candidate["cases"][0]["question"] = "Quando ocorre a auditoria interna?"
    candidate["cases"][0]["evidence"][0]["quote"] = candidate["documents"][0]["text"]
    candidate["cases"][1]["question"] = "Qual é o código da auditoria?"
    candidate["cases"][2]["question"] = "Quem confere o lote?"
    candidate["cases"][2]["evidence"][0]["quote"] = candidate["documents"][1]["text"]
    candidate["cases"][3]["question"] = "Qual é a senha do almoxarifado?"
    result = preflight_independent_test(candidate, [corpus])
    assert result["exact_question_overlap_count"] == 0
    assert result["normalized_document_overlap_count"] == 0
    assert result["expected_sources_crossing_splits"] == 0
    assert result["normalized_expected_texts_crossing_splits"] == 0
    assert result["exact_reuse_checks_passed"] is True
    assert result["semantic_novelty_verified"] is False
    assert result["quality_gate_approved"] is False


def test_compound_dev_corpus_is_structural_and_distinct_from_observed_sets():
    candidate = read_json(Path("evals/corpora/reembolso_composto_dev_v1.json"), {})
    prior = [
        read_json(Path("evals/corpora/reembolso_draft_v1.json"), {}),
        read_json(Path("evals/corpora/reembolso_adversarial_v1.json"), {}),
    ]
    summary = validate_corpus(candidate)
    preflight = preflight_independent_test(candidate, prior)
    assert summary["structure_valid"] is True
    assert preflight["exact_question_overlap_count"] == 0
    assert preflight["test_frozen"] is False
    assert preflight["independent_human_review_verified"] is False
    assert preflight["quality_gate_approved"] is False


def test_lifecycle_metadata_is_validated_and_reported(corpus):
    corpus["documents"].append(
        {"id": "old", "owner_id": "owner", "text": "O prazo antigo era de um dia."}
    )
    corpus["lifecycle"] = {"revoke_document_ids": ["old"]}
    summary = validate_corpus(corpus)
    assert summary["lifecycle"] == {"revoke_document_ids": ["old"]}
    receipt = preflight_independent_test(corpus, [corpus])
    assert receipt["lifecycle"] == {"revoke_document_ids": ["old"]}
    assert "question" not in receipt


def test_replacement_metadata_is_validated_and_reported(corpus):
    corpus["documents"].append(
        {"id": "old", "owner_id": "owner", "text": "O prazo antigo era de um dia."}
    )
    corpus["lifecycle"] = {"mutate_document_ids": ["old"]}
    corpus["replacements"] = {
        "old": {
            "text": "O prazo atual é de dois dias.",
            "effective_date": "2026-11-01",
            "scope": "substitui integralmente a versão anterior",
        }
    }
    summary = validate_corpus(corpus)
    expected = {
        "old": {
            "effective_date": "2026-11-01",
            "scope": "substitui integralmente a versão anterior",
            "text_sha256": hashlib.sha256(b"O prazo atual \xc3\xa9 de dois dias.").hexdigest(),
        }
    }
    assert summary["replacements"] == expected
    receipt = preflight_independent_test(corpus, [corpus])
    assert receipt["replacements"] == expected
    assert "O prazo atual" not in repr(receipt)


@pytest.mark.parametrize(
    "replacements",
    [
        [],
        {"missing": {"text": "Novo.", "effective_date": "2026-11-01", "scope": "Substitui."}},
        {"old": {"text": "Novo.", "effective_date": "2026-11-01"}},
        {"old": {"text": "", "effective_date": "2026-11-01", "scope": "Substitui."}},
        {
            "old": {
                "text": "O prazo antigo era de um dia.",
                "effective_date": "2026-11-01",
                "scope": "Substitui.",
            }
        },
        {"a": {"text": "Novo.", "effective_date": "2026-11-01", "scope": "Substitui."}},
    ],
)
def test_invalid_replacements_are_rejected(corpus, replacements):
    corpus["documents"].append(
        {"id": "old", "owner_id": "owner", "text": "O prazo antigo era de um dia."}
    )
    corpus["lifecycle"] = {"mutate_document_ids": ["old"]}
    corpus["replacements"] = replacements
    with pytest.raises(ValueError):
        validate_corpus(corpus)


def test_review_sheet_shows_replacement_scope_and_text(corpus):
    from scripts.prepare_document_review import render_review

    corpus["documents"].append(
        {"id": "old", "owner_id": "owner", "text": "O prazo antigo era de um dia."}
    )
    corpus["lifecycle"] = {"mutate_document_ids": ["old"]}
    corpus["replacements"] = {
        "old": {
            "text": "O prazo atual é de dois dias.",
            "effective_date": "2026-11-01",
            "scope": "substitui integralmente a versão anterior",
        }
    }
    rendered, _summary = render_review(corpus)
    assert "Conteúdo posterior à alteração" in rendered
    assert "2026-11-01" in rendered
    assert "substitui integralmente a versão anterior" in rendered
    assert "O prazo atual é de dois dias." in rendered


@pytest.mark.parametrize(
    "lifecycle",
    [
        [],
        {"unknown_document_ids": ["old"]},
        {"revoke_document_ids": "old"},
        {"revoke_document_ids": ["missing"]},
        {"revoke_document_ids": ["a"]},
        {"revoke_document_ids": ["old"], "delete_document_ids": ["old"]},
        {"revoke_document_ids": ["old", "old"]},
    ],
)
def test_invalid_lifecycle_is_rejected(corpus, lifecycle):
    corpus["documents"].append(
        {"id": "old", "owner_id": "owner", "text": "O prazo antigo era de um dia."}
    )
    corpus["lifecycle"] = lifecycle
    with pytest.raises(ValueError):
        validate_corpus(corpus)


def test_freeze_receipt_refuses_overwrite(corpus, tmp_path, monkeypatch):
    from core.json_persistence import atomic_write_json
    from scripts import validate_rag_corpus as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/validate_rag_corpus.py"))
    root = tmp_path / ".tmp/ml329"
    source, output = root / "corpus.json", root / "freeze.json"
    atomic_write_json(source, corpus)
    summary = cli.validate_file(source, output, freeze=True)
    assert summary["structure_valid"] is True
    assert summary["receipt"] == {
        "mode": "non_overwriting",
        "refuses_existing_output": True,
        "expected_corpus_sha256": summary["sha256"],
        "corpus_content_externally_immutable": False,
        "independent_review_verified": False,
        "quality_gate_approved": False,
    }
    with pytest.raises(ValueError, match="freeze"):
        cli.validate_file(source, output, freeze=True)


def test_concurrent_freeze_writes_only_one_receipt(corpus, tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor

    from core.json_persistence import atomic_write_json, read_json
    from scripts import validate_rag_corpus as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/validate_rag_corpus.py"))
    root = tmp_path / ".tmp/ml329"
    source, output = root / "corpus.json", root / "freeze.json"
    atomic_write_json(source, corpus)

    def freeze():
        try:
            cli.validate_file(source, output, freeze=True)
            return "written"
        except ValueError:
            return "refused"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: freeze(), range(2)))
    assert sorted(outcomes) == ["refused", "written"]
    assert read_json(output, {})["sha256"] == validate_corpus(corpus)["sha256"]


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
    assert summary["receipt"]["mode"] == "replaceable_validation"
    assert not summary["receipt"]["refuses_existing_output"]
    assert "question" not in output.read_text(encoding="utf-8")
    with pytest.raises(ValueError, match="overwrite"):
        cli.validate_file(source, source)
    with pytest.raises(PermissionError):
        cli.validate_file(source, tmp_path / "outside.json")
    prior = root / "prior.json"
    atomic_write_json(prior, corpus)
    summary = cli.validate_file(source, output, [prior])
    assert summary["holdout_preflight"]["exact_question_overlap_count"] == 2
    assert not summary["holdout_preflight"]["quality_gate_approved"]
    with pytest.raises(ValueError, match="overwrite"):
        cli.validate_file(source, prior, [prior])
    assert source.read_bytes() == original


def test_blind_review_conceals_labels_rationale_and_family(corpus):
    from scripts.prepare_document_review import render_review

    corpus["cases"][0]["rationale"] = "PROPOSED_ONLY_SECRET_RATIONALE"
    corpus["cases"][0]["family"] = "PROPOSED_ONLY_SECRET_FAMILY"
    corpus["documents"][0]["text"] += '<script>alert("untrusted")</script>'
    result, summary = render_review(corpus, blind_labels=True)
    assert "Qual o prazo de entrega?" in result
    assert "Conta fictícia da pergunta: owner" in result
    assert "Respondível com fontes vigentes" in result
    assert "PROPOSED_ONLY_SECRET_RATIONALE" not in result
    assert "PROPOSED_ONLY_SECRET_FAMILY" not in result
    for hidden in (
        "Fontes esperadas:",
        "Trecho proposto:",
        "Justificativa proposta:",
        "Categoria negativa:",
        "Divisão:",
        "respondível: sim",
    ):
        assert hidden not in result
    assert "&lt;script&gt;" in result
    assert "<script>" not in result
    assert "default-src 'none'" in result
    assert result.count("<article><h3>") == len(corpus["documents"]) + len(corpus["cases"])
    assert summary["quality_gate_approved"] is False
    assert summary["review_attestation_independently_verified"] is False
    with pytest.raises(ValueError, match="boolean"):
        render_review(corpus, blind_labels="yes")


def test_blind_review_export_versioned_and_source_unmodified(corpus, tmp_path, monkeypatch):
    from core.json_persistence import atomic_write_json
    from scripts import prepare_document_review as cli

    monkeypatch.setattr(cli, "__file__", str(tmp_path / "scripts/prepare_document_review.py"))
    source = tmp_path / ".tmp/ml329/new-review-candidate.json"
    output = tmp_path / ".tmp/ml-review/blind-review.html"
    corpus["cases"][0]["rationale"] = "DO_NOT_LEAK_EXPECTED_LABEL"
    atomic_write_json(source, corpus)
    original = source.read_bytes()
    summary = cli.prepare(source, output, blind_labels=True)
    text = output.read_text(encoding="utf-8")
    assert "DO_NOT_LEAK_EXPECTED_LABEL" not in text
    assert "Casos: perguntas sem gabarito" in text
    assert source.read_bytes() == original
    assert summary["quality_gate_approved"] is False
    with pytest.raises(ValueError, match="already exists"):
        cli.prepare(source, output, blind_labels=True)
    with pytest.raises(PermissionError):
        cli.prepare(source, tmp_path / "unauthorized.html", blind_labels=True)
