"""ML.3.6: RAG candidate expansion and evidence-sufficiency diagnostic contracts."""

from __future__ import annotations

import hashlib
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from scripts import benchmark_ml36_real_rag_evidence as ml36
from scripts.benchmark_ml33_document_retrieval import Case


def test_short_corpus_is_only_known_synthetic_pages():
    corpus = ml36.short_corpus()
    assert len(corpus) == 40
    assert all(k.startswith("ml33_") for k in corpus)
    assert all("Este manual inteiramente inventado" not in v for v in corpus.values())
    assert all(len(v) < 400 for v in corpus.values())
    allcases = (*ml36.CASES, *ml36.HOLDOUT, *ml36.FRESH)
    assert len(allcases) == len({c.case_id for c in allcases})
    assert all(c.expected_source in corpus for c in allcases if c.expected_source)


def test_lexical_index_is_from_actual_stored_passages():
    rows = {
        "ids": ["b", "a"],
        "documents": [
            "Protocolo inventado de laboratório com etiquetas azuis",
            "Procedimento de estoque com conferência semanal",
        ],
        "metadatas": [
            {"nome_doc": "ml33_laboratorio_r1_p03", "synthetic": True},
            {"nome_doc": "ml33_estoque_r1_p01", "synthetic": True},
        ],
    }
    names, bm25, contents, metas = ml36.make_live_lexical_index(rows)
    assert names == ["a", "b"]
    assert metas["b"]["nome_doc"] == "ml33_laboratorio_r1_p03"
    assert contents["a"].startswith("Procedimento")
    assert bm25 is not None


def test_expansion_preserves_exact_original_passage_and_rejects_foreign_metadata():
    first = {"id": "a", "document": "original text", "metadata": {"nome_doc": "ml33_a"}}
    original = [first]
    contents = {"b": "invented fact", "foreign": "private stuff"}
    metas = {
        "b": {"synthetic": True, "nome_doc": "ml33_formacao_r1_p01"},
        "foreign": {"synthetic": False, "nome_doc": "private_source"},
    }
    result = ml36.add_lexical_from_index(
        original,
        [("a", 1.0), ("b", 0.3)],
        contents=contents,
        metadata=metas,
    )
    assert result[0] is first
    assert ml36.sources(result) == ["ml33_a", "ml33_formacao_r1_p01"]
    with pytest.raises(ValueError, match="Unauthorized"):
        ml36.add_lexical_from_index(
            original,
            [("foreign", 2.0)],
            contents=contents,
            metadata=metas,
        )
    with pytest.raises(ValueError, match="Unindexed"):
        ml36.add_lexical_from_index(
            original,
            [("unknown", 2.0)],
            contents=contents,
            metadata=metas,
        )


def test_retrieval_metrics_track_page_exact_mrr_and_unknowns():
    cases = (
        Case("P", "positive", "q", "page_correct"),
        Case("Q", "positive", "q", "missing"),
        Case("N", "no_support", "q", None),
    )
    result = ml36.retrieval_metrics(
        cases, {"P": ["page_a", "page_correct"], "Q": ["page_wrong"], "N": ["page_a"]}
    )
    assert result["hit_at_1"] == 0
    assert result["hit_at_3"] == 0.5
    assert result["mrr_at_3"] == 0.25
    assert result["unrecovered_at_6"] == ["Q"]
    assert result["unsupported_with_candidates"] == 1


def test_evidence_overlap_is_not_answerability():
    cases = (
        Case("P", "positive", "q", "doc"),
        Case("Q", "positive", "q", "doc2"),
        Case("N", "negative", "q", None),
        Case("M", "negative", "q", None),
    )
    diagnostics = ml36.support_audit(cases, {"P": 0.8, "Q": 0.1, "N": 0.9, "M": 0.0})
    state = diagnostics["confusion_by_threshold"]["0.5"]
    assert (state["true_positive"], state["false_positive_no_support"]) == (1, 1)
    assert (state["false_negative_valid_source"], state["true_negative"]) == (1, 1)
    assert state["unsafe_acceptance_case_ids"] == ["N"]
    assert state["false_rejection_case_ids"] == ["Q"]
    assert not diagnostics["automatic_abstention_enabled"]
    assert diagnostics["thresholds_not_calibrated_for_production"]


def test_no_query_or_texts_in_report_when_cache_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "huggingface_hub.try_to_load_from_cache",
        lambda *args: None,
    )
    report = ml36.run(tmp_path)
    assert report["status"] == "cache_unavailable"
    assert report["report_includes_prompts_or_passages"] is False
    assert report["prod_settings_changed"] is False
    assert report["automatic_abstention_enabled"] is False
    assert "retrieval" not in report


def test_actual_rag_component_with_stub_encoder_and_isolated_sqlite(tmp_path, monkeypatch):
    """Calls the real RAGService._hybrid_search over SQLite with deterministic toy vectors."""
    from ai.rag import RAGService

    class Encoder:
        device = "cpu-test"

        def encode(self, texts, **kwargs):
            # Not a quality benchmark: fake vectors validate integration/contracts.
            vectors = []
            for value in texts:
                digest = hashlib.sha256(value.encode("utf-8")).digest()
                vectors.append([float(digest[i]) / 255.0 for i in range(16)])
            return np.asarray(vectors, dtype=np.float32)

    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    monkeypatch.setattr("huggingface_hub.try_to_load_from_cache", lambda *args: str(config))
    monkeypatch.setattr(RAGService, "_get_model", lambda self: Encoder())
    report = ml36.run(tmp_path / "isolated")
    assert report["status"] == "measured_synthetic_real_rag_shadow"
    assert report["indexed_passages"] >= 40
    assert report["questions"] == len((*ml36.CASES, *ml36.HOLDOUT, *ml36.FRESH))
    assert report["retrieval"]["top3"]["overall"]["positive_questions"] == 33
    assert report["retrieval"]["expanded6"]["overall"]["no_support_questions"] == 14
    assert report["automatic_abstention_enabled"] is False
    assert report["prod_settings_changed"] is False
    for rows in report["per_case"].values():
        assert (
            rows["expanded_source_ids"][: len(rows["original_source_ids"])]
            == rows["original_source_ids"]
        )


def test_cli_is_explicit_and_rejects_external_destination(tmp_path, monkeypatch):
    monkeypatch.setattr(ml36, "ROOT", tmp_path)
    assert ml36.main([]) == 0
    with pytest.raises(PermissionError):
        ml36.main(["--run", "--output", "C:/secrets.json"])


def test_cli_never_overwrites_existing_measurement(tmp_path, monkeypatch):
    monkeypatch.setattr(ml36, "ROOT", tmp_path)
    area = tmp_path / ".tmp/ml36"
    area.mkdir(parents=True)
    dest = area / "taken.json"
    dest.write_text("existing", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml36.main(["--run", "--output", ".tmp/ml36/taken.json"])
    assert dest.read_text(encoding="utf-8") == "existing"
