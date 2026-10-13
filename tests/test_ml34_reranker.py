"""ML.3.4 checks only synthetic IDs and local-cache preflight, without ML weights."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from scripts import benchmark_ml34_reranker as ml34
from scripts.benchmark_ml33_document_retrieval import CASES, build_corpus


@pytest.fixture
def baseline(tmp_path):
    corpus = build_corpus()
    labels = {case.case_id: case.expected_source for case in CASES}
    predictions = {}
    for mode in ("dense", "hybrid"):
        rows = {}
        for case in CASES:
            expected = labels[case.case_id]
            if case.case_id == "P04":
                ids = [
                    "ml33_agenda_r2_p01",
                    "ml33_agenda_r1_p01",
                    "ml33_biblioteca_r1_p01",
                ]
            elif expected:
                ids = ["ml33_agenda_r1_p01", expected, "ml33_agenda_r2_p01"]
            else:
                ids = ["ml33_agenda_r1_p01"]
            rows[case.case_id] = {"returned_source_ids": ids[:3]}
        predictions[mode] = {"overall": {"hit_at_1": 0}, "case_results": rows}
    import hashlib

    checksum = hashlib.sha256(
        "\n".join(f"{k}\0{v}" for k, v in sorted(corpus.items())).encode()
    ).hexdigest()
    path = tmp_path / "baseline.json"
    path.write_text(
        json.dumps(
            {
                "status": "measured",
                "source": "constructed_literal_fictional_documents",
                "corpus_sha256": checksum,
                "case_ids": [case.case_id for case in CASES],
                "pages": len(corpus),
                "results": predictions,
            }
        ),
        encoding="utf-8",
    )
    return path


def test_local_preflight_missing_files_does_not_load_model():
    with patch("huggingface_hub.try_to_load_from_cache", return_value=None) as probe:
        report = ml34.preflight(ml34.SUPPORTED_MODELS[0])
    assert report["ready"] is False
    assert report["reason"] == "local_files_incomplete_no_download"
    assert probe.call_count >= 3


def test_preflight_needs_config_weights_and_tokenizer(tmp_path):
    for name in ("config.json", "model.safetensors", "tokenizer.json"):
        (tmp_path / name).write_text("cached", encoding="utf-8")
    cache = {p.name: str(p) for p in tmp_path.iterdir()}
    with patch(
        "huggingface_hub.try_to_load_from_cache", side_effect=lambda _, file: cache.get(file)
    ):
        assert ml34.preflight(ml34.SUPPORTED_MODELS[0])["ready"]
        cache.pop("tokenizer.json")
        assert not ml34.preflight(ml34.SUPPORTED_MODELS[0])["ready"]


def test_qwen_reranker_cannot_be_loaded_as_an_unverified_cross_encoder():
    with pytest.raises(ValueError):
        ml34.preflight("Qwen/Qwen3-Reranker-0.6B")


def test_validates_synthetic_corpus_and_rejects_forged_candidates(baseline):
    original, corpus = ml34.load_baseline(baseline)
    assert original["pages"] == len(corpus)
    altered = json.loads(baseline.read_text(encoding="utf-8"))
    altered["results"]["hybrid"]["case_results"]["X01"]["returned_source_ids"] = [
        "C:\\private\\client.docx"
    ]
    baseline.write_text(json.dumps(altered), encoding="utf-8")
    with pytest.raises(ValueError, match="candidate IDs"):
        ml34.load_baseline(baseline)


def test_changes_to_corpus_hash_are_fail_closed(baseline):
    altered = json.loads(baseline.read_text(encoding="utf-8"))
    altered["corpus_sha256"] = "invalid"
    baseline.write_text(json.dumps(altered), encoding="utf-8")
    with pytest.raises(ValueError, match="not trusted"):
        ml34.load_baseline(baseline)


def test_oracle_headroom_keeps_missing_p04_missing(baseline):
    original, _ = ml34.load_baseline(baseline)
    upper = ml34.headroom(original)["hybrid"]
    assert upper["labeled_questions"] == 21
    assert upper["cannot_recover_within_top3_count"] >= 1
    assert upper["oracle_hit_at_1_limit_count"] <= 20
    assert upper["unsupported_questions"] == 3
    assert upper["abstention_evaluation"] == "not_performed_by_reranking"


def test_reranker_proxy_can_only_reorder_existing_ids(baseline):
    _, corpus = ml34.load_baseline(baseline)

    class FakeScorer:
        def predict(self, pairs, *, show_progress_bar=False):
            assert not show_progress_bar
            return [0.1, 0.9, 0.9]

    names = ["ml33_agenda_r1_p01", "ml33_formacao_r1_p01", "ml33_estoque_r1_p01"]
    reordered = ml34.score_proxy_candidates("synthetic query", names, corpus, FakeScorer())
    assert reordered == [names[1], names[2], names[0]]
    assert sorted(reordered) == sorted(names)


def test_reranker_rejects_invalid_score_vectors(baseline):
    _, corpus = ml34.load_baseline(baseline)

    class BadScorer:
        def predict(self, *args, **kwargs):
            return [float("nan")]

    with pytest.raises(ValueError, match="Invalid"):
        ml34.score_proxy_candidates("question", ["ml33_agenda_r1_p01"], corpus, BadScorer())


def test_missing_model_blocks_inference_but_returns_honest_report(baseline, monkeypatch):
    monkeypatch.setattr(
        ml34,
        "preflight",
        lambda _: {
            "model_id": ml34.SUPPORTED_MODELS[0],
            "ready": False,
            "reason": "local_files_incomplete_no_download",
        },
    )
    report = ml34.run(baseline, model_id=ml34.SUPPORTED_MODELS[0], measure=True)
    assert report["status"] == "blocked_model_not_cached"
    assert report["real_model_measured"] is False
    assert report["production_rollout_authorized"] is False
    assert report["product_selection_unchanged"]
    assert "proxy_results" not in report
    assert report["oracle_reordering_headroom"]["hybrid"]["cannot_recover_within_top3_count"] >= 1


def test_preflight_only_has_no_inferred_model_results(baseline):
    with patch.object(ml34, "preflight", return_value={"ready": False}):
        report = ml34.run(baseline, model_id=ml34.SUPPORTED_MODELS[0])
    assert report["status"] == "preflight_only"
    assert report["real_model_measured"] is False
    assert "model_load_ms" not in report
    assert "proxy_results" not in report


def test_cli_requires_opt_in_and_rejects_unsafe_output(monkeypatch, tmp_path):
    monkeypatch.setattr(ml34, "ROOT", tmp_path)
    assert ml34.main([]) == 0
    with pytest.raises(SystemExit):
        ml34.main(["--measure-cached"])
    with pytest.raises(PermissionError):
        ml34.main(["--run", "--output", "C:\\outside.json"])


def test_cli_never_overwrites_previous_report(monkeypatch, tmp_path):
    monkeypatch.setattr(ml34, "ROOT", tmp_path)
    area = tmp_path / ".tmp/ml34"
    area.mkdir(parents=True)
    saved = area / "record.json"
    saved.write_text("unchanged", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml34.main(["--run", "--output", ".tmp/ml34/record.json"])
    assert saved.read_text(encoding="utf-8") == "unchanged"


def test_proxy_text_must_be_in_trusted_corpus():
    with pytest.raises(ValueError):
        ml34.proxy_text("ml33_nonexisting_p04", build_corpus())


def test_real_rag_fallback_requires_local_files_and_disables_missing_model():
    from ai.rag import RAGService

    service = object.__new__(RAGService)
    service._cross_encoder = None
    service._reranker_model_name = ml34.SUPPORTED_MODELS[0]
    service._enable_reranking = True
    with patch("ai.rag.CrossEncoder", side_effect=OSError("weights_missing")) as factory:
        assert service._get_cross_encoder() is None
    factory.assert_called_once_with(ml34.SUPPORTED_MODELS[0], local_files_only=True)
    assert service._enable_reranking is False


def test_rag_reranker_only_changes_order_of_supplied_candidates():
    from ai.rag import RAGService

    service = object.__new__(RAGService)

    class FakeCrossEncoder:
        def predict(self, pairs, *, show_progress_bar=False):
            assert len(pairs) == 3 and not show_progress_bar
            return [0.1, 0.9, 0.5]

    with patch.object(service, "_get_cross_encoder", return_value=FakeCrossEncoder()):
        candidates = [
            {"id": "a", "document": "fictitious A"},
            {"id": "b", "document": "fictitious B"},
            {"id": "c", "document": "fictitious C"},
        ]
        ranked = service._rerank("synthetic query", candidates, 3)
    assert [item["id"] for item in ranked] == ["b", "c", "a"]
    assert {item["id"] for item in ranked} == {"a", "b", "c"}


def test_optional_cached_measurement_is_proxy_only_and_never_rolls_out(baseline, monkeypatch):
    import os

    monkeypatch.setattr(
        ml34, "preflight", lambda _: {"ready": True, "reason": "ready_for_load_attempt"}
    )

    class FakeCrossEncoder:
        def __init__(self, model_id, *, local_files_only=False):
            assert model_id == ml34.SUPPORTED_MODELS[0] and local_files_only
            assert os.environ["HF_HUB_OFFLINE"] == "1"

        def predict(self, pairs, *, show_progress_bar=False):
            assert not show_progress_bar
            return [float("formacao" in paragraph) for _, paragraph in pairs]

    with patch("sentence_transformers.CrossEncoder", FakeCrossEncoder):
        report = ml34.run(baseline, model_id=ml34.SUPPORTED_MODELS[0], measure=True)
    assert report["status"] == "measured_synthetic_page_proxy_only"
    assert report["real_model_measured"] is True
    assert report["production_rollout_authorized"] is False
    assert report["full_passage_reranking"] is False
    assert report["proxy_results"]["hybrid"]["candidate_pool_unchanged"] is True
    assert report["proxy_results"]["dense"]["candidate_pool_unchanged"] is True
    assert report["proxy_results"]["hybrid"]["latency"]["queries"] == 24


def test_offline_model_load_failure_does_not_pretend_to_measure(baseline, monkeypatch):
    monkeypatch.setattr(ml34, "preflight", lambda _: {"ready": True})
    with patch("sentence_transformers.CrossEncoder", side_effect=OSError("offline")):
        report = ml34.run(baseline, model_id=ml34.SUPPORTED_MODELS[0], measure=True)
    assert report["status"] == "blocked_local_model_load_failed"
    assert report["failure_type"] == "OSError"
    assert report["real_model_measured"] is False
    assert "proxy_results" not in report
