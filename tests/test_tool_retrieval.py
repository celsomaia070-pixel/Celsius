"""Recuperação híbrida de ferramentas: união semântica, trava de intenção e piso top-k.

O codificador é simulado com direções únicas e ortogonais para que um teste
diga exatamente qual ferramenta está "perto" da pergunta e prove qual sinal gerou
o resultado. O `tests/conftest.py` simula o SentenceTransformer com um codificador
*aleatório*; as notas que ele gera ficam perto de 0 (desvio de uns 0.05 para 384
dimensões), bem abaixo de `tool_retrieval_min_score` e `operational_intent_min_score`,
então os caminhos de produção seguem previsíveis mesmo com a simulação da suíte.
"""

from __future__ import annotations

import numpy as np
import pytest

from ai import react as ai_react
from ai import tool_retrieval
from ai.tools import REGISTRO_FERRAMENTAS
from core.agent_modes import READ_CORE

_DIM = 8


def _direction(index: int) -> np.ndarray:
    vector = np.zeros(_DIM)
    vector[index] = 1.0
    return vector


#: Direções ortogonais, então a similaridade de cosseno é 1.0 só para o par que
#: divide a direção e exatamente 0.0 para todo o resto.
DOCUMENTS = _direction(0)
STOCK = _direction(1)
CODE = _direction(2)
SCHOOL = _direction(3)
UNRELATED = _direction(7)


def _tool_direction(text: str) -> np.ndarray:
    """Mapeia o texto semântico da ferramenta para a direção que ela representa."""
    if "listar documentos rag" in text:
        return DOCUMENTS
    if "listar estoque" in text:
        return STOCK
    if "gerar relatorio local" in text:
        return SCHOOL
    return CODE


class FakeEncoder:
    """Substituto previsível do SentenceTransformer.

    Os textos das ferramentas passam por :func:`_tool_direction`; a pergunta passa
    por `query_direction`, então um teste descreve seu cenário nomeando uma
    direção em vez de escrever um resolvedor. Todo lote é guardado, deixando um
    teste verificar que os vetores estáticos foram codificados exatamente uma vez.
    """

    def __init__(self, query_direction):
        self._query_direction = query_direction
        self.batches: list[list[str]] = []

    def encode(self, texts):
        texts = list(texts)
        self.batches.append(texts)
        return np.array(
            [
                self._query_direction if text == self._query_text else _tool_direction(text)
                for text in texts
            ]
        )

    def for_query(self, text: str) -> FakeEncoder:
        self._query_text = text
        return self


@pytest.fixture
def fake_encoder(monkeypatch):
    """Instala um codificador falso e limpa os vetores guardados no teste."""

    def install(text: str, direction) -> FakeEncoder:
        encoder = FakeEncoder(direction).for_query(text)
        tool_retrieval.reset_tool_embeddings()
        monkeypatch.setattr(tool_retrieval, "get_embedding_model", lambda: encoder)
        return encoder

    yield install
    tool_retrieval.reset_tool_embeddings()


@pytest.fixture
def agent_settings(monkeypatch):
    """O `AgentModeSettings` **vivo**, não a cópia da sessão.

    O `core.settings.reset_settings()` (usado em `tests/test_settings.py`)
    reconstrói o objeto global, deixando a fixture `settings` da sessão com um
    objeto velho que o código de produção nunca vê. Resolver por teste mantém
    estas verificações honestas, e o `monkeypatch` desfaz tudo, então nada vaza.
    """
    from core.settings import get_settings

    return get_settings().agent


def _names(question: str, *, has_document: bool = False) -> set[str]:
    return {
        tool.nome for tool in ai_react._filtrar_ferramentas(question, has_document=has_document)
    }


def _lexical_names(question: str) -> set[str]:
    """O que só o mapa de palavras-chave decide, com a recuperação desligada."""
    return set(ai_react._keywords_para_ferramentas(question))


def _fold(value: str) -> str:
    return tool_retrieval._normalize(value)


class TestSemanticText:
    def test_built_from_the_registered_tool(self):
        ferramenta = next(t for t in REGISTRO_FERRAMENTAS if t.nome == "listar_documentos_rag")

        texto = tool_retrieval.tool_semantic_text(ferramenta)

        assert "listar documentos rag" in texto
        assert _fold(ferramenta.descricao) in texto

    def test_includes_parameter_vocabulary(self):
        ferramenta = next(t for t in REGISTRO_FERRAMENTAS if t.nome == "buscar_item_estoque")

        texto = tool_retrieval.tool_semantic_text(ferramenta)

        parametros = list(ferramenta.schema.get("properties", {}))
        assert parametros
        assert any(nome.replace("_", " ") in texto for nome in parametros)

    def test_never_returns_empty(self):
        for ferramenta in REGISTRO_FERRAMENTAS:
            assert tool_retrieval.tool_semantic_text(ferramenta).strip()


class TestIntentGate:
    def test_general_question_is_not_operational(self):
        assert not tool_retrieval.is_operational("Explique energia solar")

    def test_local_data_noun_opens_the_gate(self):
        assert tool_retrieval.is_operational("quais documentos eu tenho")
        assert tool_retrieval.is_operational("qual o estoque de parafusos")
        assert tool_retrieval.is_operational("meus clientes")

    def test_empty_question_is_not_operational(self):
        assert not tool_retrieval.is_operational("")
        assert not tool_retrieval.is_operational("   ")

    def test_noun_must_match_on_word_boundaries(self):
        # "itensismo" contém "itens", mas não é um pedido de estoque.
        assert not tool_retrieval.is_operational("explique o itensismo da palavra")

    def test_high_similarity_alone_opens_the_gate(self):
        # A paráfrase não tem substantivo conhecido; só resta a confiança.
        assert tool_retrieval.is_operational("me mostre o que guardei", {"listar_estoque": 0.9})

    def test_weak_similarity_does_not_override_explicit_local_intent(self):
        assert tool_retrieval.is_operational("me mostre o que guardei", {"listar_estoque": 0.1})

    def test_high_similarity_never_makes_general_questions_operational(self):
        assert not tool_retrieval.is_operational("Explique energia solar", {"listar_estoque": 0.99})


class TestSelection:
    def test_lexical_map_alone_misses_the_paraphrase(self):
        # Mostra o erro que este módulo existe para corrigir: a frase não nomeia
        # nenhuma palavra-chave, então as ferramentas de documento nunca aparecem.
        assert "listar_documentos_rag" not in _lexical_names("quais documentos eu tenho")

    def test_semantic_retrieval_finds_the_hidden_tool(self, fake_encoder):
        fake_encoder("quais documentos eu tenho", DOCUMENTS)

        assert "listar_documentos_rag" in _names("quais documentos eu tenho")

    def test_general_question_keeps_zero_tools(self, fake_encoder):
        # Sem acerto léxico, sem substantivo do assunto, e o codificador diz que
        # a pergunta não tem nada a ver com as ferramentas: o modelo ainda precisa
        # ser chamado sem nada.
        fake_encoder("Explique energia solar", UNRELATED)

        assert _names("Explique energia solar") == set()

    def test_lexical_matches_are_never_dropped(self, fake_encoder):
        # O ranqueador não serve aqui (tudo fica com 0), então só o acerto de
        # palavra-chave pode manter esta ferramenta disponível.
        assert "listar_arquivos" in _lexical_names("liste os arquivos")

        fake_encoder("liste os arquivos", UNRELATED)

        assert "listar_arquivos" in _names("liste os arquivos")

    def test_top_k_bounds_the_semantic_contribution(
        self, fake_encoder, agent_settings, monkeypatch
    ):
        # Toda ferramenta fica com 1.0, então só o teto pode segurar. O acerto
        # léxico soma por fora do teto, por isso a união é top_k + 1.
        fake_encoder("liste os documentos do cliente", DOCUMENTS)
        monkeypatch.setattr(agent_settings, "tool_retrieval_top_k", 4)

        names = _names("liste os documentos do cliente")

        assert len(names - _lexical_names("liste os documentos do cliente")) <= 4
        assert len(names) < len(REGISTRO_FERRAMENTAS)

    def test_operational_request_without_any_signal_gets_the_floor(self, fake_encoder):
        # "componentes" é um substantivo conhecido do assunto, mas não está em
        # nenhuma palavra-chave de ferramenta, e o codificador é ortogonal a tudo.
        assert _lexical_names("quais componentes temos") == set()

        fake_encoder("quais componentes temos", UNRELATED)

        assert _names("quais componentes temos") == set(READ_CORE)

    def test_floor_is_never_applied_to_a_general_question(self, fake_encoder):
        fake_encoder("Explique energia solar", UNRELATED)

        assert _names("Explique energia solar") == set()

    def test_pedagogical_request_keeps_the_business_report_out(self, fake_encoder):
        # A similaridade máxima do gerador de relatório empresarial iria expô-lo,
        # mas ele responde dados de estoque/CRM, não documentos escolares.
        fake_encoder("Gere um relatorio pedagogico PEI do aluno", SCHOOL)

        names = _names("Gere um relatorio pedagogico PEI do aluno")

        assert "gerar_documento_local" in names
        assert "gerar_relatorio_local" not in names

    def test_attachment_discards_still_win_over_retrieval(self, fake_encoder):
        # O processar_arquivo é descartado de propósito para anexo já extraído,
        # mesmo quando o ranqueador o quer.
        fake_encoder("liste os documentos", DOCUMENTS)

        names = _names("liste os documentos", has_document=True)

        assert "processar_arquivo" not in names


class TestCaching:
    def test_subsets_and_order_changes_reuse_vectors_without_exposing_other_tools(
        self, fake_encoder
    ):
        encoder = fake_encoder("meus documentos", DOCUMENTS)
        first, second = REGISTRO_FERRAMENTAS[:2]
        assert set(tool_retrieval._tool_embeddings([first])) == {first.nome}
        assert set(tool_retrieval._tool_embeddings([second, first])) == {first.nome, second.nome}
        assert set(tool_retrieval._tool_embeddings([second])) == {second.nome}
        assert len(encoder.batches) == 2
        assert len(encoder.batches[-1]) == 1

    def test_changed_tool_description_invalidates_only_its_vector(self, fake_encoder, monkeypatch):
        encoder = fake_encoder("meus documentos", DOCUMENTS)
        tools = REGISTRO_FERRAMENTAS[:2]
        tool_retrieval._tool_embeddings(tools)
        monkeypatch.setattr(tools[0], "descricao", "Descrição alterada")
        tool_retrieval._tool_embeddings(tools)
        assert [len(batch) for batch in encoder.batches] == [2, 1]

    def test_model_change_invalidates_tool_vectors(self, fake_encoder, monkeypatch):
        from core.settings import get_settings

        encoder = fake_encoder("meus documentos", DOCUMENTS)
        tools = REGISTRO_FERRAMENTAS[:2]
        tool_retrieval._tool_embeddings(tools)
        monkeypatch.setattr(get_settings().model, "embedding_model", "other-model")
        tool_retrieval._tool_embeddings(tools)
        assert len(encoder.batches) == 2

    def test_disabled_retrieval_never_loads_the_encoder(self, monkeypatch, agent_settings):
        monkeypatch.setattr(agent_settings, "tool_retrieval_enabled", False)
        monkeypatch.setattr(tool_retrieval, "get_embedding_model", lambda: pytest.fail("encoder"))
        assert tool_retrieval.score_tools("liste meus documentos") == {}

    def test_timeout_does_not_publish_partial_tool_vectors(self, fake_encoder, monkeypatch):
        from core.operation_control import OperationTimeoutError

        encoder = fake_encoder("meus documentos", DOCUMENTS)

        def timeout(*a, **kw):
            raise OperationTimeoutError()

        monkeypatch.setattr(encoder, "encode", timeout)
        with pytest.raises(OperationTimeoutError):
            tool_retrieval._tool_embeddings(REGISTRO_FERRAMENTAS[:2])
        assert not tool_retrieval._embeddings

    def test_static_tool_embeddings_are_encoded_once(self, fake_encoder):
        encoder = fake_encoder("quais documentos eu tenho", DOCUMENTS)

        ai_react._filtrar_ferramentas("quais documentos eu tenho")
        ai_react._filtrar_ferramentas("qual o estoque de parafusos")
        ai_react._filtrar_ferramentas("meus clientes")

        descriptions = {tool_retrieval.tool_semantic_text(t) for t in REGISTRO_FERRAMENTAS}
        encoded = [text for batch in encoder.batches for text in batch if text in descriptions]
        assert encoded and len(encoded) == len(set(encoded))

    def test_reset_clears_the_cache(self, fake_encoder):
        encoder = fake_encoder("quais documentos eu tenho", DOCUMENTS)
        ai_react._filtrar_ferramentas("quais documentos eu tenho")

        tool_retrieval.reset_tool_embeddings()
        ai_react._filtrar_ferramentas("quais documentos eu tenho")

        descriptions = {tool_retrieval.tool_semantic_text(t) for t in REGISTRO_FERRAMENTAS}
        encoded = [text for batch in encoder.batches for text in batch if text in descriptions]
        assert encoded and all(encoded.count(text) == 2 for text in set(encoded))

    def test_read_query_does_not_semantically_propose_mutations(self, monkeypatch):
        seen = []

        def score(text, tools):
            seen.extend(tool.nome for tool in tools)
            return {tool.nome: 1.0 for tool in tools}

        monkeypatch.setattr(tool_retrieval, "score_tools", score)
        ai_react._filtrar_ferramentas("o que já está armazenado aqui?")
        assert "listar_documentos_rag" in seen
        assert not {"saida_estoque", "salvar_memoria", "remover_documento"} & set(seen)

    def test_attached_explicit_template_skips_cold_semantic_encoder(self, monkeypatch):
        def forbidden(*_args, **_kwargs):
            pytest.fail("Explicit attached template should not initialize semantic ranking")

        monkeypatch.setattr(ai_react, "_expandir_ferramentas_por_semantica", forbidden)
        selected = _names(
            "Preencha modelo.docx com as informações de origem.docx",
            has_document=True,
        )
        assert "preencher_documento_com_fontes" in selected
        assert "preencher_documento" in selected
        assert "gerar_documento_local" not in selected

    def test_other_document_requests_still_use_semantic_tool_ranking(self, monkeypatch):
        seen = []

        def semantic(_text, lexical):
            seen.append(set(lexical))
            return set(lexical)

        monkeypatch.setattr(ai_react, "_expandir_ferramentas_por_semantica", semantic)
        _names("Analise o arquivo anexado e descreva as evidências", has_document=True)
        assert len(seen) == 1

    def test_missing_encoder_degrades_to_the_lexical_path(self, monkeypatch):
        monkeypatch.setattr(tool_retrieval, "get_embedding_model", lambda: None)
        pergunta = "Gere um relatorio do estoque em PDF"

        assert _names(pergunta) == _lexical_names(pergunta)

    def test_disabling_retrieval_restores_lexical_only(
        self, fake_encoder, agent_settings, monkeypatch
    ):
        fake_encoder("quais documentos eu tenho", DOCUMENTS)
        monkeypatch.setattr(agent_settings, "tool_retrieval_enabled", False)

        names = _names("quais documentos eu tenho")

        assert "listar_documentos_rag" not in names
        assert names == _lexical_names("quais documentos eu tenho")


class TestRanking:
    def test_top_tools_orders_by_score(self):
        scores = {"a": 0.9, "b": 0.5, "c": 0.1}

        assert [nome for nome, _ in tool_retrieval.top_tools(scores, top_k=10, min_score=0.3)] == [
            "a",
            "b",
        ]

    def test_top_tools_respects_an_explicit_cap(self):
        scores = {f"t{index}": 0.9 for index in range(20)}

        assert len(tool_retrieval.top_tools(scores, top_k=3, min_score=0.0)) == 3

    def test_top_tools_drops_everything_below_the_floor(self):
        scores = {"a": 0.2, "b": 0.1}

        assert tool_retrieval.top_tools(scores, top_k=10, min_score=0.34) == []

    def test_top_tools_of_nothing_is_empty(self):
        assert tool_retrieval.top_tools(None) == []
        assert tool_retrieval.top_tools({}) == []
