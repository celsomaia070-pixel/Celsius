"""ML.3.9: synthetic real-RAG account isolation and strictly offline NLI gates."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from scripts import benchmark_ml39_nli_provenance as ml39
from scripts import benchmark_ml37_claim_evidence as ml37
from scripts import benchmark_ml38_semantic_claims as ml38


@pytest.mark.parametrize("name", ml39.MODELS)
def test_model_preflight_does_not_fetch_or_guess_missing_files(name):
    with patch("huggingface_hub.try_to_load_from_cache", return_value=None) as cached:
        state = ml39.cached_nli(name)
    assert state["model_id"] == name
    assert not state["ready_for_local_load_attempt"]
    assert state["no_download_attempted"]
    assert not state["config_cached"]
    assert cached.called


def test_unapproved_model_is_rejected_without_cache_access():
    with (
        patch("huggingface_hub.try_to_load_from_cache") as cached,
        pytest.raises(ValueError, match="allowlist"),
    ):
        ml39.cached_nli("user-supplied/untrusted-repo")
    cached.assert_not_called()


def test_missing_tokenizer_or_weights_blocks_nli_preflight(tmp_path):
    configuration = tmp_path / "config.json"
    configuration.write_text("{}", encoding="utf-8")
    with patch(
        "huggingface_hub.try_to_load_from_cache",
        side_effect=lambda model, f: str(configuration) if f == "config.json" else None,
    ):
        state = ml39.cached_nli(ml39.MODELS[0])
    assert state["config_cached"]
    assert not state["weights_cached"]
    assert not state["ready_for_local_load_attempt"]


def test_sharded_weights_must_all_exist(tmp_path):
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf-8")
    tok = tmp_path / "tokenizer.json"
    tok.write_text("{}", encoding="utf-8")
    shard = tmp_path / "model-00001-of-00002.safetensors"
    shard.write_bytes(b"x")
    index = tmp_path / "model.safetensors.index.json"
    index.write_text(
        json.dumps({"weight_map": {"a": shard.name, "b": "model-00002-of-00002.safetensors"}}),
        encoding="utf-8",
    )
    paths = {"config.json": config, "tokenizer.json": tok, shard.name: shard, index.name: index}

    def lookup(_model, name):
        return str(paths[name]) if name in paths else None

    with patch("huggingface_hub.try_to_load_from_cache", side_effect=lookup):
        assert not ml39.cached_nli(ml39.MODELS[0])["ready_for_local_load_attempt"]
    shard2 = tmp_path / "model-00002-of-00002.safetensors"
    shard2.write_bytes(b"y")
    paths[shard2.name] = shard2
    with patch("huggingface_hub.try_to_load_from_cache", side_effect=lookup):
        assert ml39.cached_nli(ml39.MODELS[0])["ready_for_local_load_attempt"]


@pytest.mark.parametrize(
    "mapping",
    [
        {0: "LABEL_0", 1: "LABEL_1", 2: "LABEL_2"},
        {0: "entailment", 1: "entailment", 2: "neutral"},
        {0: "entailment", 1: "neutral"},
        {0: "entailment", 1: "neutral", 9: "contradiction"},
    ],
)
def test_nli_labels_are_explicit_not_arbitrary(mapping):
    with pytest.raises(ValueError):
        ml39.label_index(mapping)


def test_nli_explicit_label_order_can_vary():
    assert ml39.label_index({"0": "contradiction", "1": "neutral", "2": "entailment"}) == {
        "contradiction": 0,
        "neutral": 1,
        "entailment": 2,
    }


def test_nli_classification_tracks_support_contradiction_conflict_and_insufficient():
    trusted = ml37.registry()
    chosen = tuple(
        next(c for c in ml37.CASES if c.case_id == value) for value in ("S01", "C01", "F01", "I01")
    )
    permitted = {case.case_id: ml38.permitted_facts(case, trusted) for case in chosen}

    def predictor(pairs):
        output = []
        for premise, claim in pairs:
            if "campo etiqueta é verde" in claim:
                output.append({"entailment": 0.95, "neutral": 0.03, "contradiction": 0.02})
            elif "campo etiqueta é âmbar" in claim:
                if "campo etiqueta é ambar" in premise:
                    output.append({"entailment": 0.95, "neutral": 0.03, "contradiction": 0.02})
                else:
                    output.append({"entailment": 0.02, "neutral": 0.03, "contradiction": 0.95})
            else:
                output.append({"entailment": 0.02, "neutral": 0.96, "contradiction": 0.02})
        return output

    verdicts, metrics = ml39.classify_nli(chosen, trusted, permitted, predictor, threshold=0.9)
    assert verdicts == {
        "S01": "supports",
        "C01": "contradicts",
        "F01": "conflict",
        "I01": "insufficient",
    }
    assert metrics["wrong_label_count"] == 0
    assert metrics["pairs_evaluated"] == 5


def test_invalid_model_output_rejected_before_publication():
    chosen = (next(c for c in ml37.CASES if c.case_id == "S01"),)
    trusted = ml37.registry()
    allowed = {chosen[0].case_id: ml38.permitted_facts(chosen[0], trusted)}
    for bad in (
        [{"entailment": 0.99}],
        [{"entailment": float("nan"), "neutral": 0.0, "contradiction": 0.01}],
        [{"entailment": 0.9, "neutral": 0.9, "contradiction": 0.9}],
        [],
    ):
        with pytest.raises(ValueError):
            ml39.classify_nli(chosen, trusted, allowed, lambda _, values=bad: values, threshold=0.8)


def test_no_nli_pairs_from_revoked_cross_tenant_tampered_or_missing_source():
    trusted = ml37.registry()
    cases = tuple(
        next(c for c in ml38.CHALLENGE if c.case_id == name) for name in ("Q18", "Q19", "Q20")
    )
    authorized = {c.case_id: ml38.permitted_facts(c, trusted) for c in cases}

    def should_not_be_called(_pairs):
        pytest.fail("No unauthorized evidence must reach NLI model")

    verdicts, metrics = ml39.classify_nli(
        cases, trusted, authorized, should_not_be_called, threshold=0.8
    )
    assert all(value == "insufficient" for value in verdicts.values())
    assert metrics["pairs_evaluated"] == 0


def test_nli_audit_real_rag_with_two_scoped_principals(tmp_path):
    report = ml39.audit_real_rag(tmp_path / "two-tenants")
    assert report["scope"] == "synthetic_2_accounts_same_temporary_RAG_index"
    assert report["actual_rag_public_search_context_called"]
    assert report["module_without_permission_blocked"]
    assert report["owner_can_retrieve_synthetic_passage"]
    assert report["real_user_data_touched"] is False
    assert report["production_RAG_unchanged"] is True
    # Record the actual outcome. Reproduced exposure remains a release blocker,
    # rather than a required product behavior for the test to pass.
    if report["another_authorized_knowledge_user_saw_other_owners_passage"]:
        assert report["risk"] == "cross_account_document_exposure_when_users_share_RAG_data_dir"
        assert not report["synthetic_revocation_flag_enforced_for_owner"]
    else:
        assert report["risk"] == "not_reproduced"


def test_default_run_reports_nli_absence_without_production_changes(tmp_path):
    with patch.object(
        ml39,
        "cached_nli",
        return_value={
            "model_id": ml39.MODELS[0],
            "ready_for_local_load_attempt": False,
            "no_download_attempted": True,
        },
    ):
        report = ml39.run(tmp_path / "audit", model_id=ml39.MODELS[0])
        assert report["status"] == "audit_complete_nli_preflight_only"
        assert not report["nli_real_inference_executed"]
        assert not report["production_rollout_authorized"]
        assert report["no_auto_abstention"]
        assert report["no_ml2_activation"]


def test_explicit_measure_without_cached_model_never_loads_nli(tmp_path):
    with (
        patch.object(
            ml39,
            "cached_nli",
            return_value={"model_id": ml39.MODELS[0], "ready_for_local_load_attempt": False},
        ),
        patch.object(
            ml39, "actual_predictor", side_effect=AssertionError("network/model forbidden")
        ) as loaded,
    ):
        report = ml39.run(tmp_path / "audit2", model_id=ml39.MODELS[0], measure_cached=True)
    assert report["status"] == "audit_complete_nli_blocked_uncached"
    assert not report["nli_real_inference_executed"]
    loaded.assert_not_called()


def test_cli_requires_opt_in_and_blocks_external_paths_and_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(ml39, "ROOT", tmp_path)
    assert ml39.main([]) == 0
    with pytest.raises(PermissionError):
        ml39.main(["--run", "--output", "C:/outside-report.json"])
    area = tmp_path / ".tmp/ml39"
    area.mkdir(parents=True, exist_ok=True)
    dest = area / "present.json"
    dest.write_text("keep", encoding="utf-8")
    with pytest.raises(SystemExit):
        ml39.main(["--run", "--output", ".tmp/ml39/present.json"])
    assert dest.read_text("utf-8") == "keep"


def test_cli_writes_synthetic_report_without_source_bytes(tmp_path, monkeypatch):
    monkeypatch.setattr(ml39, "ROOT", tmp_path)
    with patch.object(
        ml39,
        "cached_nli",
        return_value={"model_id": ml39.MODELS[0], "ready_for_local_load_attempt": False},
    ):
        assert ml39.main(["--run", "--output", ".tmp/ml39/audit.json"]) == 0
    text = (tmp_path / ".tmp/ml39/audit.json").read_text("utf-8")
    result = json.loads(text)
    assert result["status"] == "audit_complete_nli_preflight_only"
    assert result["synthetic_RAG_access_audit"]["module_without_permission_blocked"]
    assert "ML39_INVENTED_PRIVATE_FACT_A1" not in text
    assert "pagina_ficticia_conta_a" not in text


def test_nli_cache_reuses_exact_pairs_across_thresholds():
    calls = []

    def fake_model(pairs):
        calls.append(list(pairs))
        return [{"entailment": 0.9, "neutral": 0.05, "contradiction": 0.05} for _ in pairs]

    scorer, cached, metrics = ml39.cached_predictor(fake_model)
    a = ("fato fictício", "afirmação fictícia")
    b = ("fato 2", "afirmação 2")
    assert len(scorer([a, a, b])) == 3
    assert len(scorer([b, a])) == 2
    assert calls == [[a, b]]
    assert len(cached) == 2
    assert metrics["inference_calls"] == 1
    assert metrics["inference_ms"] >= 0
