"""Offline ML.3.5 synthetic candidate-pool and weak-evidence diagnostics."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import benchmark_ml35_evidence_candidates as ml35
from scripts.benchmark_ml33_document_retrieval import CASES, build_corpus


def test_tokenizer_casefold_accents_stopwords_and_boilerplate():
    assert ml35.tokens("QUAL é a FORMAÇÃO inicial, com oito ENCONTROS?") == [
        "formacao",
        "inicial",
        "oito",
        "encontros",
    ]
    corpus = build_corpus()
    fact = ml35.fact_text("ml33_formacao_r1_p01", corpus)
    assert "o curso introdutório prevê oito encontros" in fact
    assert "informações confidenciais" not in fact
    with pytest.raises(ValueError):
        ml35.fact_text("C:/private/files", corpus)


def test_lexical_candidate_p04_is_generated_without_answer_label():
    names, bm = ml35.make_lexical_index(build_corpus())
    case = next(c for c in CASES if c.case_id == "P04")
    matches = ml35.lexical_candidates(case.question, names, bm, limit=10)
    assert matches
    assert "ml33_formacao_r1_p01" in [name for name, score in matches[:4]]
    assert all(score > 0 for _, score in matches)


def test_no_score_results_return_no_document_not_random_match():
    names, bm = ml35.make_lexical_index(build_corpus())
    assert ml35.lexical_candidates("zxxqvwk hhhbbbb qqzzxxx", names, bm) == []
    assert ml35.lexical_candidates("como qual quanto", names, bm) == []


def test_pool_appends_but_never_drops_or_reorders_original_top3():
    incoming = ["one", "two", "three"]
    lexical = [("three", 1.0), ("four", 3.0), ("five", 2.0), ("six", 0.0)]
    assert ml35.extend_pool(incoming, lexical, limit=6) == ["one", "two", "three", "four", "five"]
    assert ml35.extend_pool(incoming, lexical, limit=3) == incoming
    with pytest.raises(ValueError):
        ml35.extend_pool(incoming, lexical, limit=11)


def test_metrics_do_not_confuse_no_support_with_success():
    from scripts.benchmark_ml33_document_retrieval import Case

    cases = (
        Case("P", "positive", "question", "a"),
        Case("N", "negative", "question", None),
    )
    metrics = ml35.measure(cases, {"P": ["b", "a"], "N": ["b"]})
    assert metrics["hit_at_1"] == 0
    assert metrics["hit_at_3"] == 1
    assert metrics["unsupported_with_candidates"] == 1
    assert metrics["unsupported"] == 1


def test_real_baseline_expansion_is_shadow_only_and_tracks_p04():
    baseline = ml35.ROOT / ".tmp/ml33/ml33-batched-20261013.json"
    if not baseline.is_file():
        pytest.skip("Local ML.3.3 evidence report not committed to repository")
    report = ml35.run(baseline)
    assert report["status"] == "measured_lexical_shadow"
    assert report["model_loaded"] is False
    assert report["network_used"] is False
    assert report["production_unchanged"] is True
    assert report["automated_answer_abstention"] is False
    assert report["p04"]["expected_in_original_top3"] is False
    assert "ml33_formacao_r1_p01" in report["p04"]["hybrid_pool6_source_ids"]
    for mode in ("hybrid", "dense"):
        assert (
            report["strategies"][f"{mode}_pool6"]["hit_at_3"]
            == report["strategies"][f"{mode}_original"]["hit_at_3"]
        )
        assert (
            report["strategies"][f"{mode}_pool6"]["hit_at_6"]
            >= report["strategies"][f"{mode}_original"]["hit_at_6"]
        )
    assert report["lexical_support_audit"]["do_not_use_as_automated_gate"]


def test_cli_opt_in_and_disallows_unsafe_output(monkeypatch, tmp_path):
    monkeypatch.setattr(ml35, "ROOT", tmp_path)
    assert ml35.main([]) == 0
    with pytest.raises(PermissionError):
        ml35.main(["--run", "--output", "C:/outside.json"])


def test_existing_report_is_never_overwritten(monkeypatch, tmp_path):
    monkeypatch.setattr(ml35, "ROOT", tmp_path)
    folder = tmp_path / ".tmp/ml35"
    folder.mkdir(parents=True)
    path = folder / "existing.json"
    path.write_text("old content", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml35.main(["--run", "--output", ".tmp/ml35/existing.json"])
    assert path.read_text(encoding="utf-8") == "old content"


def test_shadow_expansion_with_self_contained_baseline_no_external_model(tmp_path):
    """Exercise the complete evaluator in CI without local .tmp measurement files."""
    import hashlib

    corpus = build_corpus()
    sha256 = hashlib.sha256(
        "\n".join(f"{k}\0{v}" for k, v in sorted(corpus.items())).encode()
    ).hexdigest()
    known = sorted(corpus)
    rows = {}
    for case in CASES:
        distractors = [name for name in known if name != case.expected_source]
        if case.case_id == "P04" or case.expected_source is None:
            candidates = distractors[:3]
        else:
            candidates = [case.expected_source, *distractors[:2]]
        rows[case.case_id] = {"returned_source_ids": candidates}
    synthetic = {
        "status": "measured",
        "source": "constructed_literal_fictional_documents",
        "case_ids": [case.case_id for case in CASES],
        "corpus_sha256": sha256,
        "pages": len(corpus),
        "results": {
            "dense": {"overall": {}, "case_results": rows},
            "hybrid": {"overall": {}, "case_results": rows},
        },
    }
    input_path = tmp_path / "fake-baseline.json"
    input_path.write_text(json.dumps(synthetic), encoding="utf-8")
    report = ml35.run(input_path)
    assert report["status"] == "measured_lexical_shadow"
    assert report["p04"]["expected_in_original_top3"] is False
    assert report["p04"]["hybrid_pool6_source_ids"][3] == "ml33_formacao_r1_p01"
    assert report["model_loaded"] is False
    assert report["private_documents_read"] is False
    assert report["ml2_auto_activation"] is False
    assert (
        report["strategies"]["hybrid_pool6"]["hit_at_3"]
        == (report["strategies"]["hybrid_original"]["hit_at_3"])
    )
