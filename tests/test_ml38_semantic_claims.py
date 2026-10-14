"""ML.3.8 offline embedding shadow: conservative provenance and unsafe-similarity tests."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

from scripts import benchmark_ml38_semantic_claims as ml38
from scripts import benchmark_ml37_claim_evidence as ml37


def test_independent_challenge_labels_and_sensitive_cases():
    assert len(ml38.CHALLENGE) == 20
    assert len({case.case_id for case in ml38.CHALLENGE}) == 20
    assert {case.expected for case in ml38.CHALLENGE} == {
        "supports",
        "contradicts",
        "insufficient",
        "conflict",
    }
    assert {case.mode for case in ml38.CHALLENGE} >= {"revoked", "cross_tenant", "tampered"}


def test_missing_local_nli_and_embedding_cache_do_not_load_models():
    with patch("huggingface_hub.try_to_load_from_cache", return_value=None):
        state = ml38.preflight_cache()
    assert not state["encoder_cached"]
    assert not state["nli_inference_attempted"]
    assert all(
        not model["config_cached"] and not model["weights_cached"]
        for model in state["nli_models"].values()
    )


def test_canonical_fact_comes_from_trusted_bytes_and_rejects_bad_page():
    trusted = ml37.registry()
    ref = trusted[ml37.source_a("estoque", "r1", "etiqueta")]
    assert "etiqueta" in ml38.canonical_statement(ref)
    assert "verde" in ml38.canonical_statement(ref)
    from dataclasses import replace

    with pytest.raises(ValueError, match="metadata"):
        ml38.canonical_statement(replace(ref, page=999))


@pytest.mark.parametrize("case_id", ["I09", "I10", "I11", "I12", "I13", "I14", "I15"])
def test_permission_and_integrity_gate_rejects_untrusted_matches(case_id):
    case = next(c for c in ml37.CASES if c.case_id == case_id)
    assert ml38.permitted_facts(case, ml37.registry()) == ()


@pytest.mark.parametrize("case_id", ["Q18", "Q19", "Q20"])
def test_holdout_cross_tenant_revocation_tamper_remain_ineligible(case_id):
    case = next(c for c in ml38.CHALLENGE if c.case_id == case_id)
    assert ml38.permitted_facts(case, ml37.registry()) == ()


def test_positive_and_version_conflict_can_have_multiple_permitted_sources():
    trusted = ml37.registry()
    single = next(c for c in ml38.CHALLENGE if c.case_id == "Q01")
    conflict = next(c for c in ml38.CHALLENGE if c.case_id == "Q17")
    assert len(ml38.permitted_facts(single, trusted)) == 1
    assert len(ml38.permitted_facts(conflict, trusted)) == 2


def test_normalize_vectors_rejects_nonfinite_zero_and_invalid_shape():
    for bad in (
        [[float("nan"), 0.0]],
        [[0.0, 0.0]],
        [0, 1],
        [[float("inf"), 1.0]],
    ):
        with pytest.raises(ValueError):
            ml38.normalize_vectors(bad)
    normalized = ml38.normalize_vectors([[3, 4], [4, 3]])
    assert np.allclose(np.linalg.norm(normalized, axis=1), 1.0)


def test_cosine_like_scores_do_not_prove_support_and_report_false_positive():
    examples = (
        ml37.Case("S", "supports", "same topic positive", (), "supports"),
        ml37.Case("C", "contradicts", "same topic contradiction", (), "contradicts"),
        ml37.Case("N", "insufficient", "different topic", (), "insufficient"),
    )
    scores = {"S": 0.95, "C": 0.96, "N": None}
    evaluation = ml38.evaluate_threshold(examples, scores, 0.9)
    assert evaluation["true_support"] == 1
    assert evaluation["unsafe_support"] == 1
    assert evaluation["unsafe_support_case_ids"] == ["C"]
    assert evaluation["no_support_classifier"] == "cosine_similarity_not_entailment"


def test_scores_are_never_computed_over_non_authorized_passages():
    cases = (next(c for c in ml38.CHALLENGE if c.case_id == "Q19"),)
    score = ml38.semantic_scores(
        cases,
        {"Q19": ()},
        ml37.registry(),
        {cases[0].claim: np.asarray([1.0, 0.0], dtype=np.float32)},
    )
    assert score == {"Q19": None}


def test_missing_encoder_creates_blocked_report_without_nli(tmp_path):
    state = {"encoder_cached": False, "nli_models": {}, "nli_inference_attempted": False}
    report = ml38.run(tmp_path, preflight=state)
    assert report["status"] == "blocked_encoder_not_cached"
    assert "score_by_case" not in report
    assert not report["real_NLI_evaluated"]
    assert report["private_text_read"] is False
    assert report["production_unchanged"] is True
    assert report["baseline"]["existing_ml37"]["mismatched_case_ids"] == [
        "H01",
        "H02",
        "H03",
        "H04",
    ]


def test_fake_encoder_exercises_pipeline_without_network_or_weights(tmp_path):
    class Encoder:
        device = "cpu-fake"

        def encode(self, texts, *, batch_size, show_progress_bar):
            assert batch_size == 8
            assert show_progress_bar is False
            return [
                [float(b) / 255.0 for b in hashlib.sha256(text.encode("utf-8")).digest()[:12]]
                for text in texts
            ]

    state = {"encoder_cached": True, "nli_models": {}, "nli_inference_attempted": False}
    report = ml38.run(tmp_path, preflight=state, model_factory=Encoder)
    assert report["status"] == "measured_real_cached_embedding_not_nli"
    assert report["total_cases"] == 66
    assert report["embedding_text_count"] >= 40
    assert report["device"] == "cpu-fake"
    assert report["real_NLI_evaluated"] is False
    assert report["results"]["0.75"]["holdout"]["supports_total"] > 0
    assert report["score_by_case"]["Q19"] is None
    assert report["score_by_case"]["Q18"] is None
    assert report["score_by_case"]["Q20"] is None
    assert report["readout"]["threshold_selection_performed"] is False
    assert report["readout"]["semantic_scores_do_not_override_ml37_provenance"] is True


def test_cli_requires_opt_in_restricts_paths_and_no_overwrite(monkeypatch, tmp_path):
    monkeypatch.setattr(ml38, "ROOT", tmp_path)
    assert ml38.main([]) == 0
    with pytest.raises(PermissionError):
        ml38.main(["--run", "--output", "C:/outside.json"])
    area = tmp_path / ".tmp/ml38"
    area.mkdir(parents=True)
    existing = area / "report.json"
    existing.write_text("previous", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml38.main(["--run", "--output", ".tmp/ml38/report.json"])
    assert existing.read_text(encoding="utf-8") == "previous"


def test_cli_returns_blocked_exit_code_and_honest_summary(tmp_path, monkeypatch):
    monkeypatch.setattr(ml38, "ROOT", tmp_path)
    with patch.object(
        ml38,
        "preflight_cache",
        return_value={"encoder_cached": False, "nli_models": {}, "nli_inference_attempted": False},
    ):
        code = ml38.main(["--run", "--output", ".tmp/ml38/blocked.json"])
    assert code == 2
    report = json.loads((tmp_path / ".tmp/ml38/blocked.json").read_text("utf-8"))
    assert report["status"] == "blocked_encoder_not_cached"
    assert report["real_NLI_evaluated"] is False


def test_integrity_holdout_really_alters_source_bytes():
    case = next(c for c in ml38.CHALLENGE if c.case_id == "Q20")
    _, hits, source_snapshot = ml37.prepare_case(case, ml37.registry())
    assert len(hits) == 1
    assert hits[0].passage != source_snapshot[hits[0].source_id].passage
    assert ml38.permitted_facts(case, ml37.registry()) == ()
