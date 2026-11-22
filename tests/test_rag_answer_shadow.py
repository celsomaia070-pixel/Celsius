from types import SimpleNamespace

import pytest

from core.rag_answer_shadow import observe_answer
from core.settings import RagSettings


@pytest.fixture
def snapshot():
    return SimpleNamespace(
        source_id="chunk-1",
        document_id="record-1",
        owner_id="owner",
        active=True,
        text="A temperatura da sala Azul é 18 graus.",
    )


def test_shadow_is_opt_in_and_never_certifies_natural_language(snapshot):
    assert RagSettings().experimental_answer_shadow is False
    assert (
        observe_answer(
            "Qual a temperatura da sala Azul?",
            "São 18 graus.",
            [("record-1", "chunk-1")],
            lambda _: snapshot,
            "owner",
        )
        == "unsupported_format"
    )
    assert (
        observe_answer("Pergunta", "Resposta", [], lambda _: snapshot, "owner")
        == "no_managed_sources"
    )


def test_shadow_requires_retrieved_current_account_scoped_literal_source(snapshot):
    question = "Qual a temperatura da sala Azul?"
    answer = f'Com base nas fontes: "{snapshot.text}" [record-1]'
    candidates = [("record-1", "chunk-1")]
    assert (
        observe_answer(question, answer, candidates, lambda _: snapshot, "owner")
        == "literal_checks_passed"
    )
    assert observe_answer(question, answer, [], lambda _: snapshot, "owner") == "no_managed_sources"
    assert (
        observe_answer(question, answer, candidates, lambda _: None, "owner")
        == "unresolved_citation"
    )
    assert (
        observe_answer(question, answer, candidates, lambda _: snapshot, "other")
        == "literal_checks_failed"
    )
    assert (
        observe_answer(
            question,
            answer.replace("18 graus", "19 graus"),
            candidates,
            lambda _: snapshot,
            "owner",
        )
        == "unresolved_citation"
    )


def test_shadow_reports_irrelevant_literal_source_as_failed(snapshot):
    answer = f'Com base nas fontes: "{snapshot.text}" [record-1]'
    assert (
        observe_answer(
            "Quantas caixas estão na sala Azul?",
            answer,
            [("record-1", "chunk-1")],
            lambda _: snapshot,
            "owner",
        )
        == "literal_checks_failed"
    )


def test_shadow_rechecks_source_after_citation_resolution(snapshot):
    calls = 0

    def revoked_between_reads(_chunk_id):
        nonlocal calls
        calls += 1
        return snapshot if calls == 1 else None

    answer = f'Com base nas fontes: "{snapshot.text}" [record-1]'
    assert (
        observe_answer(
            "Qual a temperatura da sala Azul?",
            answer,
            [("record-1", "chunk-1")],
            revoked_between_reads,
            "owner",
        )
        == "literal_checks_failed"
    )
    assert calls == 2


def test_shadow_numbered_source_labels_are_not_answer_numbers(snapshot):
    snapshot.document_id = "record-2026"
    answer = f'Com base nas fontes: "{snapshot.text}" [record-2026]'
    candidates = [("record-2026", "chunk-1")]
    resolve = lambda _chunk_id: snapshot
    assert (
        observe_answer("Qual a temperatura da sala Azul?", answer, candidates, resolve, "owner")
        == "literal_checks_passed"
    )
    assert (
        observe_answer(
            "Qual era a temperatura da sala Azul em 2026?", answer, candidates, resolve, "owner"
        )
        == "literal_checks_failed"
    )


def test_shadow_preserves_numbers_inside_quoted_brackets(snapshot):
    snapshot.text = "A temperatura da sala Azul [77] é 18 graus."
    answer = f'Com base nas fontes: "{snapshot.text}" [record-1]'
    assert (
        observe_answer(
            "Qual a temperatura da sala Azul?",
            answer,
            [("record-1", "chunk-1")],
            lambda _chunk_id: snapshot,
            "owner",
        )
        == "literal_checks_passed"
    )
