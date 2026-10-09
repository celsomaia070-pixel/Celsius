"""Roteamento de modos: palavras-chave, classificação semântica e prioridade.

O erro coberto aqui: o `detect_mode` era documentado, mas usava um conjunto
vazio de palavras-chave, então uma mensagem nunca escolhia um modo sozinha, e
uma tarefa longa decidia seu caminho de novo a cada turno.

O codificador é simulado com uma direção própria por modo, então um teste declara
o vencedor nomeando uma direção e todos os outros modos ficam com 0.0 exato.
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from core import agent_modes
from core.agent_modes import (
    DEFAULT_MODE_ID,
    MODES,
    classify_mode,
    detect_mode,
    parse_mode_command,
    reset_mode_embeddings,
    resolve_mode,
)

_DIM = 8
_MODES = [mode.id for mode in MODES]


def _direction(mode_id: str) -> np.ndarray:
    vector = np.zeros(_DIM)
    vector[_MODES.index(mode_id)] = 1.0
    return vector


class FakeEncoder:
    """Codifica cada perfil de modo numa direção, e uma pergunta conhecida.

    Qualquer texto que não seja perfil de modo nem a pergunta registrada vira
    uma direção ortogonal, que é o que um codificador real faz com uma frase
    sem relação: cosseno 0.0 contra todos os modos.
    """

    def __init__(self, query_text: str, query_vector):
        self._query_text = query_text
        self._query_vector = query_vector
        self.batches: list[list[str]] = []

    def encode(self, texts):
        texts = list(texts)
        self.batches.append(texts)
        vectors = []
        for text in texts:
            if text == self._query_text:
                vectors.append(self._query_vector)
            elif text in _MODE_PROFILE_TO_ID:
                vectors.append(_direction(_MODE_PROFILE_TO_ID[text]))
            else:
                vectors.append(_UNRELATED)
        return np.array(vectors)


#: Ortogonal a toda direção de modo, então não gera nenhuma similaridade.
_UNRELATED = np.zeros(_DIM)

#: Um eixo ortogonal de verdade, usado para montar perguntas meio alinhadas.
_OFF_AXIS = np.zeros(_DIM)
_OFF_AXIS[_DIM - 1] = 1.0

#: Montado dos perfis reais para o simulado acompanhar o módulo sem
#: recodificar o texto do modo à mão.
_MODE_PROFILE_TO_ID = {agent_modes.mode_profile_text(mode): mode.id for mode in MODES}


@pytest.fixture
def fake_encoder(monkeypatch):
    """Instala um codificador falso, limpando o cache de modos no teste."""

    def install(text: str, mode_id: str | None = None, *, weight: float = 1.0):
        """Aponta o *text* para a direção do *mode_id*.

        Um `weight` abaixo de 1.0 mistura um componente ortogonal, criando uma
        nota parcial de verdade para testar o limite.
        """
        if mode_id is None:
            query_vector = _UNRELATED
        else:
            # cos(weight) == weight, então a nota final é exatamente *weight*.
            angle = math.acos(weight)
            query_vector = weight * _direction(mode_id) + math.sin(angle) * _OFF_AXIS
        encoder = FakeEncoder(text, query_vector)
        reset_mode_embeddings()
        monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", lambda _n: encoder)
        return encoder

    yield install
    reset_mode_embeddings()


@pytest.fixture
def agent_settings():
    """O `AgentModeSettings` **vivo**, não a cópia da sessão.

    O `core.settings.reset_settings()` reconstrói o objeto global, então a fixture
    `settings` da sessão pode guardar um objeto velho que o código de produção
    nunca vê. Resolver por teste mantém estas verificações honestas.
    """
    from core.settings import get_settings

    return get_settings().agent


def test_every_mode_declares_keywords():
    # Um modo sem palavra-chave é inalcançável sem comando: o estado anterior
    # do módulo.
    for mode in MODES:
        assert mode.keywords, f"mode {mode.id} has no keywords"


class TestDetectMode:
    def test_finds_a_mode_from_its_keyword(self):
        assert detect_mode("quero ver o estoque") == "estoque"

    def test_matches_on_word_boundaries(self):
        assert detect_mode("explique o itensismo da palavra") is None

    def test_returns_none_when_nothing_matches(self):
        assert detect_mode("Explique energia solar") is None

    def test_empty_text_is_not_a_mode(self):
        assert detect_mode("") is None
        assert detect_mode("   ") is None

    def test_is_case_and_accent_insensitive(self):
        assert detect_mode("QUERO VER O ESTOQUE") == "estoque"
        assert detect_mode("quero um SCRIPT em Python") == "desenvolvedor"


class TestClassifyMode:
    def test_encoding_timeout_propagates_without_choosing_a_mode(self, monkeypatch):
        from core.operation_control import OperationTimeoutError

        class Encoder:
            def encode(self, texts):
                raise OperationTimeoutError()

        monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", lambda *a: Encoder())
        reset_mode_embeddings()
        with pytest.raises(OperationTimeoutError):
            classify_mode("me mostre o que guardei")
        reset_mode_embeddings()

    def test_semantic_tie_does_not_force_a_specialist(self, monkeypatch):
        from core import embeddings

        text = "me mostre o que guardei"
        encoder = FakeEncoder(text, _direction("estoque") + _direction("documentos"))
        monkeypatch.setattr(embeddings, "try_get_sentence_transformer", lambda *a: encoder)
        reset_mode_embeddings()
        mode, score = classify_mode(text)
        assert score > 0.5 and mode is None
        reset_mode_embeddings()

    def test_threshold_blocks_a_weak_match(self, fake_encoder):
        # Uma pergunta meio alinhada fica abaixo da barra padrão de 0.5.
        fake_encoder("meu estoque", "estoque", weight=0.4)

        modo, score = classify_mode("meu estoque")

        assert score == pytest.approx(0.4, abs=1e-6)
        assert modo is None

    def test_strong_match_wins(self, fake_encoder):
        fake_encoder("meu estoque", "estoque")

        modo, score = classify_mode("meu estoque")

        assert modo == "estoque"
        assert score == pytest.approx(1.0)

    def test_orthogonal_query_clears_no_mode(self, fake_encoder):
        fake_encoder("meu estoque", "estoque")

        modo, score = classify_mode("texto sem relacao com nenhum modo")

        assert modo is None
        assert score == pytest.approx(0.0)

    def test_disabled_router_reports_nothing(self, fake_encoder, agent_settings, monkeypatch):
        fake_encoder("meu estoque", "estoque")
        monkeypatch.setattr(agent_settings, "auto_route_enabled", False)

        assert classify_mode("meu estoque") == (None, 0.0)

    def test_missing_encoder_reports_nothing(self, monkeypatch):
        monkeypatch.setattr("core.embeddings.try_get_sentence_transformer", lambda _name: None)
        reset_mode_embeddings()

        assert classify_mode("meu estoque") == (None, 0.0)

    def test_empty_text_is_not_classified(self):
        assert classify_mode("") == (None, 0.0)


class TestResolveMode:
    def test_document_object_wins_over_a_client_mentioned_as_reference(self):
        assert resolve_mode("busque o contrato do cliente X e salve num arquivo") == "documentos"

    def test_public_research_with_report_deliverable_keeps_research_mode(self):
        assert (
            resolve_mode("pesquise tendências de mercado e salve como relatório") == "pesquisador"
        )

    def test_explicit_command_beats_everything(self, fake_encoder):
        fake_encoder("meu estoque", "estoque")

        resolvido = resolve_mode("modo pesquisador", pinned="documentos", requested="executor")

        assert resolvido == "pesquisador"

    def test_pinned_mode_beats_classification(self, fake_encoder):
        # O caso de oscilação: uma tarefa que decidiu "documentos" precisa ficar lá
        # mesmo quando um trecho seguinte parece de outro caminho.
        fake_encoder("meu estoque", "estoque")

        assert resolve_mode("meu estoque", pinned="documentos") == "documentos"

    def test_explicit_non_default_request_beats_classification(self, fake_encoder):
        fake_encoder("meu estoque", "estoque")

        assert resolve_mode("meu estoque", requested="executor") == "executor"

    def test_default_request_does_not_pin(self, fake_encoder):
        # `requested == default` é o que a interface manda quando o usuário nunca
        # escolheu um caminho, então não pode parar o roteador.
        fake_encoder("meu estoque", "estoque")

        assert resolve_mode("meu estoque", requested=DEFAULT_MODE_ID) == "estoque"

    def test_clear_lexical_intent_avoids_semantic_misrouting(self, fake_encoder):
        fake_encoder("quero ver o estoque", "documentos")

        assert resolve_mode("quero ver o estoque") == "estoque"

    def test_lexical_is_the_fallback_when_classification_fails(self, fake_encoder):
        fake_encoder("texto sem relacao", "estoque")

        assert resolve_mode("quero ver o estoque") == "estoque"

    def test_falls_back_to_the_requested_mode(self, fake_encoder):
        # O codificador aponta para outra frase, então esta fica com 0.0
        # e sem palavra-chave: o padrão precisa vencer.
        fake_encoder("texto sem relacao", "estoque")

        assert resolve_mode("Explique energia solar") == DEFAULT_MODE_ID

    def test_never_returns_an_invalid_mode(self, fake_encoder):
        fake_encoder("meu estoque", "estoque")

        assert resolve_mode("meu estoque", pinned="modo-inexistente") in _MODES

    def test_honours_an_explicit_default(self, fake_encoder):
        fake_encoder("texto sem relacao", "estoque")

        assert resolve_mode("Explique energia solar", default="pesquisador") == "pesquisador"


class TestParseModeCommand:
    def test_accepts_a_switch_phrase(self):
        assert parse_mode_command("modo estoque") == "estoque"

    def test_ignores_an_ordinary_question(self):
        assert parse_mode_command("quero ver o estoque") is None

    def test_ignores_an_unknown_mode(self):
        assert parse_mode_command("modoinexistente qualquer") is None
