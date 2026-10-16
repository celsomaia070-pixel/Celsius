"""Orçamento por pedido, sem classificação por LLM ou leitura de fontes privadas."""

import re
from dataclasses import dataclass

from core.conversation_context import is_follow_up
from core.message_intent import normalize_text, prefers_brief_answer


@dataclass(frozen=True)
class ResponseBudget:
    kind: str
    max_tokens: int
    seconds: int
    allow_reasoning: bool = True


def general_response_budget(question: str, settings) -> ResponseBudget:
    text = normalize_text(question)
    detailed = not prefers_brief_answer(question) and bool(
        re.search(r"\b(detalhadamente|detalhado|detalhada|aprofundado|aprofundada)\b", text)
        or "passo a passo" in text
        or "em detalhes" in text
        or (
            not text.startswith(("o que e", "defina ", "qual e"))
            and bool(
                re.search(
                    r"\b(analise|relatorio|parecer|comparacao)\b|sugestao de compra|plano de acao",
                    text,
                )
            )
        )
    )
    agent = settings.agent
    definition = re.fullmatch(
        r"(?:o que e (?:um |uma |o |a )?|defina |qual e (?:a capital de |o significado de ))"
        r"(?P<topic>[\w ]+)",
        text,
    )
    simple = (
        not detailed
        and not is_follow_up(question)
        and len(text.split()) <= 12
        and bool(definition)
        and not re.search(
            r"\b(e|ou|compare|diferenca|relacao|prove|demonstre|porque)\b",
            definition.group("topic") if definition else "",
        )
    )
    # Um teto explícito de geração continua valendo, inclusive para raciocínio oculto.
    tokens = agent.detailed_chat_max_tokens if detailed else agent.chat_max_tokens
    explicit = agent.model_fields_set
    if detailed and "chat_max_tokens" in explicit and "detailed_chat_max_tokens" not in explicit:
        tokens = agent.chat_max_tokens
    seconds = agent.detailed_chat_timeout_seconds if detailed else agent.chat_timeout_seconds
    return ResponseBudget(
        "detailed" if detailed else "simple" if simple else "standard",
        min(settings.num_predict, tokens),
        seconds,
        allow_reasoning=not (prefers_brief_answer(question) or simple),
    )


def agent_response_tokens(question: str, settings, *, task: bool = False) -> int:
    policy = general_response_budget(question, settings)
    baseline = settings.agent.task_max_tokens if task else settings.agent.chat_max_tokens
    return min(settings.num_predict, max(baseline, policy.max_tokens))


def continuation_token_limit(settings, requested: int, *, task: bool = False) -> int:
    fields = settings.agent.model_fields_set
    explicit = {"task_max_tokens"} if task else {"chat_max_tokens", "detailed_chat_max_tokens"}
    # Respeitar tetos configurados explicitamente; a continuação reparte a janela disponível.
    return requested if fields & explicit else min(settings.num_predict, requested * 3)


def available_output_tokens(context: int, prompt_tokens: int, requested: int) -> int:
    """Reserva margem de template; não interpreta estimativa como contagem nativa."""
    return max(0, min(requested, context - prompt_tokens - 64))
