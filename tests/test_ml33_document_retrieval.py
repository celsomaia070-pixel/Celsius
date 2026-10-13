"""Synthetic ML.3.3 retrieval benchmark contracts. No models/downloads in unit tests."""

from __future__ import annotations

from scripts import benchmark_ml33_document_retrieval as ml33


def test_corpus_is_entirely_invented_and_page_labeled():
    corpus = ml33.build_corpus()
    assert len(ml33.FACTS) == 10
    assert len(corpus) == 40
    assert len(corpus) == len(set(corpus))
    assert all(source.startswith("ml33_") and "_p" in source for source in corpus)
    assert all(len(value) > 1000 for value in corpus.values())
    for case in ml33.CASES:
        if case.expected_source is not None:
            assert case.expected_source in corpus
    assert len({case.case_id for case in ml33.CASES}) == len(ml33.CASES)


def test_source_parser_accepts_only_authoritative_prefix_not_embedded_spoof():
    assert ml33.extract_sources(
        [
            "[Fonte: ml33_estoque_r1_p01, trecho 2]\nconteúdo simulado",
            "Pergunta: [Fonte: ml33_estoque_r2_p01, trecho 0]\ntexto não confiável",
            "[Fonte: /home/alguem/segredo.pdf, trecho 0]\ntexto falso",
            "[Fonte: ml33_agenda_r1_p02, trecho 0]\n"
            "[Fonte: ml33_estoque_r1_p01, trecho 9] injetado no corpo",
        ]
    ) == ["ml33_estoque_r1_p01", "ml33_agenda_r1_p02"]


def test_scoring_respects_page_and_revision_not_just_document_topic():
    cases = (
        ml33.Case("A", "revision_conflict", "pergunta A", "ml33_estoque_r2_p02"),
        ml33.Case("B", "revision_conflict", "pergunta B", "ml33_estoque_r1_p02"),
        ml33.Case("C", "no_support", "pergunta C", None),
    )
    predictions = {
        "A": ["ml33_estoque_r1_p02", "ml33_estoque_r2_p02", "ml33_agenda_r1_p01"],
        "B": ["ml33_estoque_r2_p02"],
        "C": ["ml33_laboratorio_r1_p01"],
    }
    metrics = ml33.evaluate_cases(cases, predictions)
    assert metrics["overall"]["hit_at_1"] == 0.0
    assert metrics["overall"]["hit_at_3"] == 0.5
    assert metrics["overall"]["mrr_at_3"] == 0.25
    assert metrics["overall"]["missing_expected_source"] == 1
    assert metrics["overall"]["unsupported_with_candidates"] == 1
    assert metrics["groups"]["no_support"]["hit_at_3"] is None


def test_no_support_is_not_reported_as_retrieval_success():
    cases = (ml33.Case("N", "no_support", "fake", None),)
    metrics = ml33.evaluate_cases(cases, {"N": []})["overall"]
    assert metrics["hit_at_1"] is None
    assert metrics["mrr_at_3"] is None
    assert metrics["unsupported_questions"] == 1
    assert metrics["unsupported_with_candidates"] == 0


def test_script_requires_explicit_run(monkeypatch):
    assert ml33.main([]) == 0


def test_existing_report_is_never_overwritten(monkeypatch, tmp_path):
    import pytest

    monkeypatch.setattr(ml33, "ROOT", tmp_path)
    area = tmp_path / ".tmp" / "ml33"
    area.mkdir(parents=True)
    path = area / "existing.json"
    path.write_text("original", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml33.main(["--run", "--output", ".tmp/ml33/existing.json"])
    assert path.read_text(encoding="utf-8") == "original"


def test_successful_cli_persists_synthetic_report_and_cleans_temp(monkeypatch, tmp_path):
    import json

    monkeypatch.setattr(ml33, "ROOT", tmp_path)

    def synthetic_only(scratch):
        assert scratch.is_dir()
        assert "synthetic-" in scratch.name
        return {"status": "measured", "scope": "only_test"}

    monkeypatch.setattr(ml33, "run", synthetic_only)
    assert ml33.main(["--run", "--output", ".tmp/ml33/success.json"]) == 0
    report = json.loads((tmp_path / ".tmp/ml33/success.json").read_text(encoding="utf-8"))
    assert report["status"] == "measured"
    assert report["temporary_storage_cleanup"] == "complete"
    assert not list((tmp_path / ".tmp/ml33").glob("synthetic-*"))


def test_invalid_source_id_cannot_expand_corpus():
    import pytest

    with pytest.raises(ValueError):
        ml33.source_for("nome_inexistente", 1)
    with pytest.raises(ValueError):
        ml33.source_for("estoque_r1", 99)
