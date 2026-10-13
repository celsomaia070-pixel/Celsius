"""Trava de regressão do conjunto dourado.

Estas verificações são **pisos, não metas**. Elas guardam a base medida para
que uma mudança futura não perca capacidade em silêncio. De propósito, elas não
verificam métricas que um codificador parado não consegue mover — isso só
congelaria a falha atual.

Dois testes aqui são os importantes:

* `test_paraphrases_are_not_solved_by_keywords` falha enquanto o codificador
  está parado, e passa quando ele funciona. É a forma honesta de dizer que a
  "Fase 1 ainda não funciona".
* `test_semantic_layer_is_not_silently_inert` aponta o problema direto, para a
  suíte não ficar verde enquanto a busca de ferramentas for só _lexical().
"""

from __future__ import annotations

from functools import lru_cache

import pytest

from evals import harness
from evals.cases import CASES, by_category

READ_CORE = {"buscar_item_estoque", "buscar_memoria", "informacoes_sistema", "listar_estoque"}


@lru_cache(maxsize=1)
def _current() -> harness.RunReport:
    # Todas as verificações olham o mesmo conjunto; avalia o codificador real uma vez.
    # Força imports novos e zera os caches de nível de módulo
    import importlib
    import sys

    # Limpa qualquer sentence_transformers simulado vindo do conftest
    for mod_name in list(sys.modules.keys()):
        if "sentence_transformers" in mod_name:
            del sys.modules[mod_name]
    import evals.harness

    importlib.reload(evals.harness)
    import ai.tool_retrieval as tr_mod

    importlib.reload(tr_mod)
    import ai.react as ai_react_mod

    importlib.reload(ai_react_mod)
    import core.agent_modes as am_mod

    importlib.reload(am_mod)
    # Nao recarregue core.settings: outros testes ja importaram FeatureFlags.
    # O reload troca a identidade da classe e quebra isinstance entre testes.
    import core.embeddings as ce_mod

    importlib.reload(ce_mod)
    ce_mod.clear_sentence_transformer_cache()
    # Zera os caches de nível de módulo
    import ai.tool_retrieval as tr

    tr._embeddings.clear()
    tr._embeddings_model = None
    tr._model_loaded = False
    import ai.react as ai_react

    if hasattr(ai_react, "_filtrar_ferramentas_cache"):
        ai_react._filtrar_ferramentas_cache.clear()
    import evals.harness as harness_mod

    report = harness_mod.run("atual")
    m = report.metrics
    print(
        "GOLDEN_SET_METRICS "
        f"encoder_available={report.encoder_available} "
        f"tool_recall={m['tool_recall']:.4f} "
        f"zero_tool_rate={m['zero_tool_rate_operational']:.4f} "
        f"mode_accuracy={m['mode_accuracy']:.4f} "
        f"false_tool_rate_on_general={m['false_tool_rate_on_general']:.4f}"
    )
    return report


def _lexical() -> harness.RunReport:
    return harness.run(
        "lexical_only", select=harness.select_lexical_only, mode=harness._mode_lexical_only
    )


# â”€â”€ Dataset integrity â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€
# Guards the labels themselves. A golden set with wrong expectations produces
# confident nonsense, so this is checked before any metric is trusted.


def test_every_case_has_a_category_and_prompt():
    assert len(CASES) >= 50, "a spec pede 50-60 prompts como base"
    for case in CASES:
        assert case.prompt.strip()
        assert case.category in set("ABCDEFGH")


def test_ids_are_unique():
    ids = [c.id for c in CASES]
    assert len(ids) == len(set(ids))


def test_every_required_tool_exists_in_the_registry():
    from ai.tools import REGISTRO_FERRAMENTAS

    known = {t.nome for t in REGISTRO_FERRAMENTAS}
    for case in CASES:
        unknown = set(case.required_tools) - known
        assert not unknown, f"{case.id} exige ferramentas inexistentes: {unknown}"


def test_expect_mode_is_a_real_mode():
    from core.agent_modes import MODES

    known = {m.id for m in MODES}
    for case in CASES:
        if case.expect_mode:
            assert case.expect_mode in known, f"{case.id}: modo {case.expect_mode} inexistente"


def test_no_tool_cases_expect_no_tools():
    # Otherwise a case would assert "no tool" and simultaneously penalise the
    # very tools it lists as required.
    for case in CASES:
        if case.expect_no_tool:
            assert not case.required_tools, f"{case.id} contradiz a si mesmo"


# â”€â”€ Floors from the measured baseline â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@pytest.mark.slow
@pytest.mark.real_model
def test_tool_recall_does_not_regress():
    assert _current().metrics["tool_recall"] >= 0.85


@pytest.mark.slow
@pytest.mark.real_model
def test_zero_tool_rate_does_not_regress():
    assert _current().metrics["zero_tool_rate_operational"] <= 0.10


@pytest.mark.slow
@pytest.mark.real_model
def test_mode_accuracy_does_not_regress():
    assert _current().metrics["mode_accuracy"] >= 0.85


@pytest.mark.slow
@pytest.mark.real_model
def test_general_questions_stay_tool_free():
    # Known pre-existing false positive, tracked as a floor rather than a goal.
    #
    # F04 ("qual a diferenca entre lista e tupla em Python?") matches the
    # literal keyword "python", registered on both ``executar_codigo``
    # (ai/react.py:1522) and ``informacoes_sistema`` (ai/react.py:1577). This is
    # a property of the *original* keyword map, not of the semantic layer.
    # Separating "execute this Python code" from "explain a Python concept" needs
    # intent, which is what the encoder is for; widening or trimming the keyword
    # list here would trade one regression for another.
    assert _current().metrics["false_tool_rate_on_general"] <= 0.40, (
        "Falso positivo novo em pergunta geral. Se este numero subiu, a causa "
        "provavelmente e o piso READ_CORE e nao o mapa _lexical()."
    )


@pytest.mark.slow
@pytest.mark.real_model
def test_semantic_layer_never_adds_tools_to_general_questions():
    """General questions receive no tools, including old lexical false positives."""
    for case in _current().cases:
        if not case.expect_no_tool:
            continue
        assert not case.offered_tools, f"{case.id}: pergunta geral recebeu {case.offered_tools}"


def test_floor_never_reaches_a_general_question(monkeypatch):
    """``READ_CORE`` must be earned by a local-data noun, never a topic word.

    Asserted on the floor function itself rather than on the final tool set,
    because a general question can still receive a tool from the keyword map
    (F04 matches the literal keyword "python") and that would be indistinguishable
    from the floor firing.
    """
    from ai import react as ai_react
    from ai import tool_retrieval

    # Isolate the fallback itself; a ranked candidate is not evidence of the floor firing.
    monkeypatch.setattr(tool_retrieval, "score_tools", lambda *args, **kwargs: {})

    def floor_fires(prompt: str) -> bool:
        selected = ai_react._expandir_ferramentas_por_semantica(prompt, set())
        return bool(READ_CORE & selected)

    # Topic words: enough to open the gate, not enough to earn the floor.
    for prompt in (
        "qual a diferença entre lista e tupla em Python?",
        "me explique um algoritmo de ordenação",
        "gere um relatório com o que você sabe sobre Python",
        "quero um gráfico bonito",
        "o que é um script?",
    ):
        assert not floor_fires(prompt), f"piso disparou para_topico: {prompt!r}"
        # The gate may still be open; that is fine, retrieval just proposes.
        assert not tool_retrieval.asks_about_local_data(prompt), prompt

    # Local-data nouns: the floor is exactly the point.
    for prompt in (
        "quais componentes temos",
        "quais documentos eu tenho",
        "meus clientes",
        "qual o estoque de parafusos",
    ):
        assert floor_fires(prompt), f"piso nao disparou para dados locais: {prompt!r}"


@pytest.mark.slow
@pytest.mark.real_model
def test_lexical_matches_are_never_dropped():
    # The hybrid must be a superset of the lexical result, case by case. This is
    # the regression that matters for "esconder ferramentas anteriormente
    # funcionais".
    lexical_by_id = {c.id: set(c.offered_tools) for c in _lexical().cases}
    from core.message_intent import classify_intent

    for case in _current().cases:
        if case.expect_no_tool or not classify_intent(case.prompt).operational:
            # A bare reference such as "e o preço dele?" does not justify the old
            # lexical web-search match. Unresolved context still counts against recall.
            assert not case.offered_tools
            continue
        missing = lexical_by_id[case.id] - set(case.offered_tools)
        assert not missing, f"{case.id} perdeu {sorted(missing)}"


@pytest.mark.slow
@pytest.mark.real_model
def test_broad_tool_flood_is_controlled():
    # A hard ceiling on what a single turn may carry, so precision cannot rot
    # silently as the registry grows.
    assert _current().metrics["tools_offered_avg"] <= 6.0


# â”€â”€ The blocker, named â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€


@pytest.mark.slow
@pytest.mark.real_model
def test_semantic_layer_is_not_silently_inert():
    """Fails while the embedding model cannot be loaded.

    ``atual`` must offer at least one tool that the lexical path alone does not,
    and it must be a real capability hit. Today every extra tool comes from the
    ``READ_CORE`` floor, so this fails — which is the point: the suite refuses to
    report Fase 1 as working while the encoder is dead.
    """
    import sys

    # Run lexical only to compare
    lexical_only = _lexical()
    lexical_by_id = {c.id: set(c.offered_tools) for c in lexical_only.cases}

    real_gains = []
    for case in _current().cases:
        extra = set(case.offered_tools) - lexical_by_id[case.id]
        real_gains.extend(extra & set(case.expected_tools))

    print(f"DEBUG: real_gains={len(real_gains)}", file=sys.stderr)
    if real_gains:
        print(f"DEBUG: gains sample={real_gains[:5]}", file=sys.stderr)
    # With encoder active, we should have significant real gains
    assert real_gains, (
        "nenhuma ferramenta capaz veio do retrieval semantico: o encoder esta inerte e o ganho atual e "
        "apenas o piso READ_CORE"
    )


@pytest.mark.slow
@pytest.mark.real_model
def test_paraphrases_are_not_solved_by_keywords():
    """Category E is the discriminator for semantic retrieval.

    If these pass with keywords alone, the semantic layer is not being
    exercised and the metrics are measuring the wrong thing.
    """
    paraphrases = {c.id for c in by_category("E")}
    hits = [c for c in _current().cases if c.id in paraphrases and c.recall_hit]

    # With semantic retrieval active, expect high hit rate on paraphrases
    assert len(hits) / len(paraphrases) >= 0.7, (
        f"apenas {len(hits)}/{len(paraphrases)} parafrases chegaram a uma "
        "ferramenta capaz; retrieval semantico inativo"
    )


@pytest.mark.slow
@pytest.mark.real_model
def test_baseline_is_recorded_with_its_measurement_path():
    # A report without its encoder state is not comparable to anything.
    report = harness.run("probe")
    assert isinstance(report.encoder_available, bool)
    assert report.embedding_model
