"""Contratos ML.3: métricas honestas, execução local isolada e nenhum modelo obrigatório."""

from __future__ import annotations

from evals.cases import Case
from scripts import benchmark_ml3_tools as bench


def test_quality_separates_hit_precision_rank_and_false_tool():
    cases = (
        Case("A1", "texto sintetico", "A", required_tools=frozenset({"bom"})),
        Case("A2", "outra frase", "A", required_tools=frozenset({"outro"})),
        Case("F1", "ola", "F", expect_no_tool=True),
    )
    predictions = {"A1": ["ruim", "bom", "extra"], "A2": [], "F1": ["indevido"]}
    report = bench.quality(cases, predictions)
    overall = report["overall"]
    assert overall["operational_with_labels"] == 2
    assert overall["hit_at_1"] == 0
    assert overall["hit_at_3"] == 0.5
    assert overall["precision_at_3"] == round(1 / 6, 5)
    assert overall["mrr_at_3"] == 0.25
    assert overall["candidate_precision"] == round(1 / 3, 5)
    assert overall["operational_without_candidate"] == 1
    assert report["general_no_tool_false_positives"] == 1


def test_quality_empty_denominators_are_not_fake_success():
    cases = (Case("F1", "hello", "F", expect_no_tool=True),)
    report = bench.quality(cases, {"F1": []})
    assert report["overall"]["hit_at_3"] is None
    assert report["overall"]["candidate_precision"] is None
    assert report["general_no_tool_false_positives"] == 0


def test_lexical_baseline_uses_isolation_and_never_loads_encoder(tmp_path, monkeypatch):
    from ai import tool_retrieval

    def forbidden():
        raise AssertionError("modelo nao pode ser carregado")

    monkeypatch.setattr(tool_retrieval, "get_embedding_model", forbidden)
    report = bench.evaluate(tmp_path / "scratch", use_encoder=False)
    assert report["status"] == "lexical_only"
    assert report["cases"] == 115
    assert report["ml2_auto_activation"] is False
    assert report["production_settings_changed"] is False
    assert report["registered"]["registered_tools"] > 0
    assert report["lexical"]["quality"]["overall"]["cases"] == 115
    assert "prompts" not in report and "document_contents" not in report


def test_shadow_sweep_restores_original_settings(monkeypatch):
    from types import SimpleNamespace
    from ai import react
    from core.settings import get_settings

    agent = get_settings().agent
    original = (agent.tool_retrieval_top_k, agent.tool_retrieval_min_score)

    def inspect(prompt):
        assert agent.tool_retrieval_top_k == 2
        assert agent.tool_retrieval_min_score == 0.60
        return [SimpleNamespace(nome="lista_sintetica")]

    monkeypatch.setattr(react, "_filtrar_ferramentas", inspect)
    assert bench.shadow_select("frase sintética", {}, top_k=2, min_score=0.60) == [
        "lista_sintetica"
    ]
    assert (agent.tool_retrieval_top_k, agent.tool_retrieval_min_score) == original


def test_catalog_only_runs_without_query_encoding(tmp_path, monkeypatch):
    from ai import tool_retrieval
    from core import embeddings, static_embedding_cache

    class FakeEncoder:
        device = "cpu"

        def encode(self, *args, **kwargs):
            raise AssertionError("catalog_only nao deve chamar encoder com cache")

    monkeypatch.setattr(embeddings, "create_sentence_transformer", lambda _: FakeEncoder())
    monkeypatch.setattr(static_embedding_cache, "_model_identity", lambda *args: "fake")
    monkeypatch.setattr(
        tool_retrieval,
        "_tool_embeddings",
        lambda tools: {tool.nome: [0.1, 0.2] for tool in tools},
    )
    report = bench.evaluate(tmp_path / "scratch", cache=tmp_path, catalog_only=True)
    assert report["status"] == "catalog_only"
    assert report["catalog_vectors"] == report["eligible_tool_count"]
    assert report["encoder_calls"]["static"]["calls"] == 0
    assert report["encoder_calls"]["query"]["calls"] == 0
    assert "shadow_parameter_sweep" not in report
    assert "query_latency" not in report
