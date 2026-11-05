"""Development-only checks for a narrowly scoped Celsius temperature wording bridge."""

from types import SimpleNamespace

import pytest

from core.rag_answer_shadow import observe_answer
from core.rag_lexical_support import missing_requested_attribute
from scripts.evaluate_document_flow_answer import build_prediction


QUESTION = "Qual é a temperatura da câmara fria do Centro Canela?"
SUPPORT = "A câmara fria do Centro Canela opera a 4 graus Celsius."


def _predict(quote):
    return build_prediction(
        {"id": "dev-temperature"},
        [(QUESTION, [{"doc": "synthetic-temperature", "text": quote, "distance": 0.1}])],
    )


def test_dev_celsius_value_of_named_object_is_accepted_without_temperature_word():
    assert not missing_requested_attribute(QUESTION, SUPPORT)
    assert _predict(SUPPORT)["decision"] == "answer"
    snapshot = SimpleNamespace(
        source_id="chunk-dev",
        document_id="synthetic-temperature",
        owner_id="owner-dev",
        active=True,
        text=SUPPORT,
    )
    answer = f'Com base nas fontes: "{SUPPORT}" [synthetic-temperature]'
    assert (
        observe_answer(
            QUESTION,
            answer,
            [("synthetic-temperature", "chunk-dev")],
            lambda _chunk_id: snapshot,
            "owner-dev",
        )
        == "literal_checks_passed"
    )


@pytest.mark.parametrize(
    "passage",
    [
        "A câmara fria do Centro Canela tem paredes brancas.",
        "A câmara fria do Centro Canela opera a 4 horas por dia.",
        "A câmara fria do Centro Canela opera a 4 graus Fahrenheit.",
        "A câmara fria do Centro Canela está iluminada. O forno opera a 4 graus Celsius.",
        "A câmara fria do Centro Canela está iluminada e o forno opera a 4 graus Celsius.",
        "O forno do Centro Canela opera a 4 graus Celsius, e a câmara fria está desligada.",
        "A câmara fria do Centro Caju opera a 4 graus Celsius.",
    ],
)
def test_dev_celsius_wording_does_not_transfer_evidence_to_other_object(passage):
    assert _predict(passage)["decision"] == "abstain"


def test_dev_temperature_with_explicit_word_still_works():
    assert (
        _predict("A temperatura da câmara fria do Centro Canela é 4 graus.")["decision"] == "answer"
    )


def test_dev_bare_temperature_question_does_not_gain_implicit_answer():
    assert missing_requested_attribute("Qual é a temperatura?", SUPPORT)


def test_dev_implicit_temperature_must_not_be_assembled_across_citations():
    left = "A câmara fria do Centro Canela opera"
    right = "a 4 graus Celsius."
    sources = {
        "left": SimpleNamespace(
            source_id="chunk-left",
            document_id="left",
            owner_id="owner-dev",
            active=True,
            text=left,
        ),
        "right": SimpleNamespace(
            source_id="chunk-right",
            document_id="right",
            owner_id="owner-dev",
            active=True,
            text=right,
        ),
    }
    answer = f'Com base nas fontes: "{left}" [left] "{right}" [right]'
    assert (
        observe_answer(
            QUESTION,
            answer,
            [("left", "chunk-left"), ("right", "chunk-right")],
            lambda chunk_id: sources["left" if chunk_id == "chunk-left" else "right"],
            "owner-dev",
        )
        == "literal_checks_failed"
    )
