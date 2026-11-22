"""Hybrid semantic + lexical tool retrieval for a chat turn.

``ai.react._filtrar_ferramentas`` used to decide *only* on a lexical keyword
map. A request the model understood perfectly could still reach it with the
tool it needed hidden — "quais documentos eu tenho?" matched no keyword, so the
document tools were never shown, and the model could only answer from memory.

This module supplies the semantic half of that decision **without deleting the
lexical half**. The caller unions both signals; this module never decides alone.

Design constraints, all of them deliberate:

* **Static embeddings are computed once.** A tool's semantic text never
  changes at runtime, so re-encoding it every turn would be pure waste. The
  cache is keyed by the model id and by the tool names it holds.
* **A general-knowledge question still gets zero tools.** Semantic similarity
  alone cannot tell "Explique energia solar" from "liste meus documentos", so
  an operational-intent gate decides *whether* retrieval runs at all. Below the
  gate the caller keeps its lexical result, which is empty.
* **An operational request never degrades silently to no tools.** When the
  intent gate opens but no signal survived, a small introspection floor is
  applied so the model can at least discover what it can do.
* **Nothing here widens access.** This module only proposes candidates. Mode
  allowlists (``core.agent_modes.filter_tools``), the model tool policy and
  ``ContextBudget.trim_tools_to_budget`` all still run afterwards.

Every knob lives in ``core.settings.AgentModeSettings``; nothing in this module
hardcodes a top-k.
"""

from __future__ import annotations

import logging
import re
import threading
from typing import Any

from core.embeddings import (
    encode_retrieval_query,
    try_get_sentence_transformer,
)
from core.operation_control import OperationTimeoutError
from core.settings import get_settings

logger = logging.getLogger(__name__)

# ── Operational intent ──────────────────────────────────────────
# Domain *nouns* only, not tool names and not action verbs. This is the gate
# that separates "the user wants something done with my data" from "the user is
# asking a general question", and it must stay deliberately narrower than the
# per-tool keyword map: a false positive here only widens what the model may
# try, while a false negative is the exact bug this module exists to fix.
_DOMAIN_TERMS: tuple[str, ...] = (
    # estoque / inventario
    "estoque",
    "inventario",
    "item",
    "itens",
    "peca",
    "pecas",
    "componente",
    "componentes",
    "quantidade",
    "quantidades",
    "movimentacao",
    "movimentacoes",
    "reposicao",
    # registros educacionais
    "aluno",
    "alunos",
    "estudante",
    "estudantes",
    "turma",
    "escolar",
    # documentos
    "documento",
    "documentos",
    "formulario",
    "formularios",
    "contrato",
    "contratos",
    "docx",
    "anexo",
    "anexos",
    "planilha",
    "planilhas",
    # agenda
    "agenda",
    "compromisso",
    "compromissos",
    "visita",
    "visitas",
    "lembrete",
    "lembretes",
    "prazo",
    "prazos",
    "vencimento",
    "vencimentos",
    # cadastros
    "cliente",
    "clientes",
    "fornecedor",
    "fornecedores",
    "orcamento",
    "orcamentos",
    "proposta",
    "propostas",
    "processo",
    "processos",
    "catalogo",
    "sku",
    # web
    "pesquisa",
    "noticia",
    "noticias",
    "internet",
    "youtube",
    # codigo
    "codigo",
    "script",
    "python",
    "algoritmo",
    "funcao",
    "funcoes",
    "programa",
    "programar",
    # arquivos
    "arquivo",
    "arquivos",
    "pasta",
    "pastas",
    "diretorio",
    "diretorios",
    # memoria
    "memorias",
    # entregaveis
    "relatorio",
    "relatorios",
    "grafico",
    "graficos",
    "dashboard",
    "kpi",
)

#: Terms that name *the user's own data* rather than a topic to discuss.
#:
#: The distinction exists because a topic word opens a much weaker door than a
#: data word. "qual a diferenca entre lista e tupla em Python?" contains
#: "python" and asks nothing about local data; "quais clientes eu tenho?"
#: contains "clientes" and asks exactly that. Both matched the single flat list
#: before, so a purely conceptual question was handed introspection tools.
#:
#: A weak term is still allowed to *propose* tools when the encoder is working —
#: retrieval is cheap and the downstream policy filters it. It is not allowed to
#: trigger the caller-side floor, which is what actually put tools in the prompt.
_TOPIC_TERMS: tuple[str, ...] = (
    # codigo
    "codigo",
    "script",
    "python",
    "algoritmo",
    "funcao",
    "funcoes",
    "programa",
    "programar",
    # web
    "pesquisa",
    "noticia",
    "noticias",
    "internet",
    "youtube",
    # entregaveis
    "relatorio",
    "relatorios",
    "grafico",
    "graficos",
    "dashboard",
    "kpi",
)

#: ``_DOMAIN_TERMS`` minus the topical words above.
_LOCAL_DATA_TERMS: tuple[str, ...] = tuple(
    term for term in _DOMAIN_TERMS if term not in set(_TOPIC_TERMS)
)


def _pattern(terms: tuple[str, ...]) -> re.Pattern[str]:
    """Word-boundary safe matcher: "item" must not fire inside "itemizar"."""
    return re.compile(r"(?<!\w)(?:" + "|".join(re.escape(term) for term in terms) + r")(?!\w)")


_TERM_PATTERN = _pattern(_DOMAIN_TERMS)
_LOCAL_DATA_PATTERN = _pattern(_LOCAL_DATA_TERMS)

# ── Semantic text ──────────────────────────────────────────────


def _normalize(value: Any) -> str:
    """Fold accents so Portuguese queries match the ASCII tool vocabulary."""
    from core.message_intent import normalize_text

    return normalize_text(value)


def _schema_terms(schema: Any, *, depth: int = 0) -> list[str]:
    """Collect parameter names, descriptions and enum values from a JSON schema.

    Deep enough for the one level of nesting the Celsius tool schemas use, and
    bounded so a pathological schema cannot produce an unbounded embedding text.
    """
    terms: list[str] = []
    if depth > 3 or not isinstance(schema, dict):
        return terms

    properties = schema.get("properties")
    if isinstance(properties, dict):
        for name, spec in properties.items():
            terms.append(_normalize(name).replace("_", " "))
            if not isinstance(spec, dict):
                continue
            description = spec.get("description")
            if isinstance(description, str):
                terms.append(_normalize(description))
            enum_values = spec.get("enum")
            if isinstance(enum_values, list):
                terms.extend(_normalize(value) for value in enum_values)
            terms.extend(_schema_terms(spec, depth=depth + 1))
    return terms


def tool_semantic_text(ferramenta: Any) -> str:
    """Build the text embedded for one tool.

    Derived entirely from the tool's own registered data — name, description and
    parameter schema — so a new tool becomes retrievable the moment it is
    registered, with no second list to maintain. Underscores become spaces so
    ``listar_documentos_rag`` reads as ``listar documentos rag`` to the encoder.
    """
    nome = _normalize(getattr(ferramenta, "nome", "")).replace("_", " ")
    descricao = _normalize(getattr(ferramenta, "descricao", ""))
    schema = getattr(ferramenta, "schema", None)
    params = _schema_terms(schema)
    partes = [nome, descricao, *params]
    seen: set[str] = set()
    unicos: list[str] = []
    for parte in partes:
        limpa = " ".join(parte.split())
        if limpa and limpa not in seen:
            seen.add(limpa)
            unicos.append(limpa)
    return " | ".join(unicos)


# ── Cached encoder + static embeddings ─────────────────────────

_model_lock = threading.Lock()
_model: Any | None = None
_model_loaded = False
_model_name = ""
_embeddings: dict[str, list[float]] = {}
_embeddings_model: str = ""
_embedding_texts: dict[str, str] = {}


def get_embedding_model():
    """Shared encoder, loaded lazily. ``None`` when unavailable."""
    global _model, _model_loaded, _model_name
    model_name = get_settings().embedding_model
    if _model_loaded and _model_name == model_name:
        return _model
    from core.operation_control import cancellable_lock

    with cancellable_lock(_model_lock):
        if not _model_loaded or _model_name != model_name:
            _model = try_get_sentence_transformer(model_name)
            _model_loaded = True
            _model_name = model_name
    return _model


def preload_tool_embeddings() -> None:
    """Warm the encoder and the static tool embeddings on a background-free path.

    Mirrors ``ai.agents.preload_embedding_model`` so the model is resident before
    the first chat turn; both calls share one cached instance.
    """
    model = get_embedding_model()
    if model is None:
        return
    try:
        from ai.tools import REGISTRO_FERRAMENTAS

        _tool_embeddings(REGISTRO_FERRAMENTAS)
    except Exception as exc:
        logger.debug("Falha ao pre-carregar embeddings de ferramentas: %s", exc)


def _tool_embeddings(ferramentas: list[Any]) -> dict[str, list[float]]:
    """Embed every tool once per model id, then reuse for the process lifetime."""
    global _embeddings, _embeddings_model
    if not ferramentas:
        return {}

    model = get_embedding_model()
    if model is None:
        return {}

    settings = get_settings()
    model_name = settings.embedding_model
    texts = {tool.nome: tool_semantic_text(tool) for tool in ferramentas}

    from core.operation_control import cancellable_lock

    with cancellable_lock(_model_lock):
        if _embeddings_model != model_name:
            _embeddings = {}
            _embedding_texts.clear()
            _embeddings_model = model_name
        missing = [
            name
            for name, text in texts.items()
            if name not in _embeddings or _embedding_texts.get(name) != text
        ]
        if not missing:
            return {name: _embeddings[name] for name in texts}
        try:
            from core.static_embedding_cache import encode_catalog_descriptions
            from core.turn_metrics import phase

            with phase("tool_catalog_embedding"):
                vectors = encode_catalog_descriptions(
                    model, [texts[name] for name in missing], catalog="tools", model_name=model_name
                )
            updates = {name: vector.tolist() for name, vector in zip(missing, vectors, strict=True)}
            _embeddings.update(updates)
            _embedding_texts.update({name: texts[name] for name in missing})
        except OperationTimeoutError:
            raise
        except Exception as exc:
            logger.warning("Falha ao calcular embeddings de ferramentas: %s", exc)
            return {}
        return {name: _embeddings[name] for name in texts}


def reset_tool_embeddings() -> None:
    """Drop cached embeddings and the encoder (isolated tests)."""
    global _model, _model_loaded, _model_name, _embeddings, _embeddings_model
    from core.operation_control import cancellable_lock

    with cancellable_lock(_model_lock):
        _model = None
        _model_loaded = False
        _model_name = ""
        _embeddings = {}
        _embeddings_model = ""
        _embedding_texts.clear()


# ── Ranking ────────────────────────────────────────────────────


def _cosine(query_vector: Any, target_vector: list[float]) -> float:
    import numpy as np

    alvo = np.asarray(target_vector, dtype=float)
    norma = float(np.linalg.norm(alvo))
    if norma == 0:
        return 0.0
    return float(query_vector @ alvo / (float(np.linalg.norm(query_vector)) * norma))


def score_tools(pergunta: str, ferramentas: list[Any] | None = None) -> dict[str, float]:
    """Cosine similarity between the question and each tool.

    Returns an empty mapping when the encoder is unavailable, so every caller
    degrades to its lexical path instead of failing the turn.
    """
    texto = str(pergunta or "").strip()
    if not texto:
        return {}

    from core.message_intent import classify_intent

    if not get_settings().agent.tool_retrieval_enabled or not classify_intent(texto).operational:
        return {}

    if ferramentas is None:
        from ai.tools import REGISTRO_FERRAMENTAS

        ferramentas = list(REGISTRO_FERRAMENTAS)

    from core.module_tool_access import tool_available

    embeddings = _tool_embeddings([tool for tool in ferramentas if tool_available(tool.nome)])
    if not embeddings:
        return {}

    model = get_embedding_model()
    if model is None:
        return {}

    try:
        import numpy as np

        bruto = encode_retrieval_query(model, texto)
        consulta = bruto / np.linalg.norm(bruto)
    except OperationTimeoutError:
        raise
    except Exception as exc:
        logger.warning("Falha ao codificar a pergunta para recuperacao: %s", exc)
        return {}

    scores: dict[str, float] = {}
    for nome, vetor in embeddings.items():
        try:
            scores[nome] = _cosine(consulta, vetor)
        except Exception:
            continue
    return scores


def top_tools(
    scores: dict[str, float] | None,
    *,
    top_k: int | None = None,
    min_score: float | None = None,
) -> list[tuple[str, float]]:
    """Best tools from precomputed *scores*, capped at top-k.

    Split out from :func:`rank_tools` so a caller that already needs the scores
    for the operational-intent gate does not pay for a second query encoding.
    """
    if not scores:
        return []

    settings = get_settings()
    if not settings.agent.tool_retrieval_enabled:
        return []

    limite = max(1, int(settings.agent.tool_retrieval_top_k if top_k is None else top_k))
    piso = float(settings.agent.tool_retrieval_min_score if min_score is None else min_score)
    ordenados = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    return [(nome, score) for nome, score in ordenados if score >= piso][:limite]


def rank_tools(pergunta: str, ferramentas: list[Any] | None = None) -> list[tuple[str, float]]:
    """Convenience wrapper: encode the question once, then rank."""
    return top_tools(score_tools(pergunta, ferramentas))


# ── Conversational gate ──────────────────────────────────────────
# Phrases that indicate a purely conversational turn. These must NOT
# trigger the operational gate even if semantic similarity is high.
def _is_conversational(texto: str) -> bool:
    """Return True if the normalized text is a conversational phrase."""
    from core.message_intent import classify_intent

    return classify_intent(texto).kind == "conversation"


def is_operational(pergunta: str, scores: dict[str, float] | None = None) -> bool:
    """Use the shared intent decision; similarity ranks tools, never grants intent."""
    from core.message_intent import classify_intent

    return classify_intent(pergunta).operational


def asks_about_local_data(pergunta: str) -> bool:
    """Whether the message names the user's own data.

    Stronger than :func:`is_operational`: a topical word such as "python" or
    "relatorio" is not enough. Callers that *add* tools when retrieval comes up
    empty must use this, otherwise a conceptual question ("a diferenca entre
    lista e tupla em Python?") receives tools it has no use for.
    """
    texto = _normalize(pergunta)
    if not texto.strip():
        return False
    return bool(_LOCAL_DATA_PATTERN.search(texto))
