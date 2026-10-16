"""Controle do limite de tokens da janela de contexto do LLM.

Estima o uso de tokens e organiza o contexto para não estourar.
Usa estimativa por caracteres (1 token ~ 4 letras em inglês, ~2 em CJK).

A fase 5 adiciona:
- WorkingMemory: espaços explícitos mostrados ao modelo (fatos, tarefas, resultados)
- Resumo via LLM ao passar de 70% do limite (opcional, com reserva local)
- Corte por relevância (não só FIFO cego)
- Conta correta: sistema + ferramentas + usuário + assistente + memória ≤ num_ctx
"""

import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core.settings import get_settings

# Letras aproximadas por token (muda com idioma e tokenizador)
CHARS_PER_TOKEN = 3.5

# Limites de uso do contexto
MAX_CONTEXT_USE = 0.85  # Use at most 85% of context window
WARN_CONTEXT_USE = 0.70  # Warn when exceeding 70%
SUMMARIZE_TRIGGER = 0.70  # Trigger LLM summarization at 70%

# Orçamento da memória de trabalho (porcentagem dos tokens livres)
WORKING_MEMORY_MAX_RATIO = 0.15  # 15% of available tokens for working memory


@dataclass
class WorkingMemory:
    """Espaços explícitos de memória de trabalho mostrados ao modelo.

    Em vez de esconder fatos no histórico, o modelo recebe um
    "rascunho" com três partes que ele lê e o sistema escreve:
    - fatos_confirmados: fatos que o usuário disse ou as ferramentas provaram
    - tarefas_pendentes: próximos passos que o modelo declarou
    - resultados_recentes: saídas curtas das ferramentas dos últimos turnos
    """

    fatos_confirmados: list[str] = field(default_factory=list)
    tarefas_pendentes: list[str] = field(default_factory=list)
    resultados_recentes: list[str] = field(default_factory=list)

    MAX_ITENS = 8  # per slot
    MAX_CHARS_ITEM = 300

    def adicionar_fato(self, fato: str) -> None:
        if fato and fato not in self.fatos_confirmados:
            self.fatos_confirmados.append(fato[: self.MAX_CHARS_ITEM])
            if len(self.fatos_confirmados) > self.MAX_ITENS:
                self.fatos_confirmados.pop(0)

    def adicionar_tarefa(self, tarefa: str) -> None:
        if tarefa and tarefa not in self.tarefas_pendentes:
            self.tarefas_pendentes.append(tarefa[: self.MAX_CHARS_ITEM])
            if len(self.tarefas_pendentes) > self.MAX_ITENS:
                self.tarefas_pendentes.pop(0)

    def adicionar_resultado(self, resultado: str) -> None:
        if resultado:
            self.resultados_recentes.append(resultado[: self.MAX_CHARS_ITEM])
            if len(self.resultados_recentes) > self.MAX_ITENS:
                self.resultados_recentes.pop(0)

    def limpar_concluidas(self, tarefas_feitas: list[str]) -> None:
        """Tira as tarefas concluídas da lista de pendentes."""
        self.tarefas_pendentes = [t for t in self.tarefas_pendentes if t not in tarefas_feitas]

    def para_system_prompt(self) -> str | None:
        """Monta o bloco de mensagem de sistema. Devolve None se vazio."""
        partes = []
        if self.fatos_confirmados:
            partes.append("Fatos confirmados:\n- " + "\n- ".join(self.fatos_confirmados))
        if self.tarefas_pendentes:
            partes.append("Tarefas pendentes:\n- " + "\n- ".join(self.tarefas_pendentes))
        if self.resultados_recentes:
            partes.append("Resultados recentes:\n- " + "\n- ".join(self.resultados_recentes))
        return "\n\n".join(partes) if partes else None

    def estimate_tokens(self) -> int:
        texto = self.para_system_prompt() or ""
        return max(0, int(len(texto) / CHARS_PER_TOKEN)) + 4  # +4 do cabeçalho


def estimate_tokens(text: str) -> int:
    """Estima os tokens de um texto.

    Usa estimativa por caracteres com ajuste de espaços e pontuação.
    """
    if not text:
        return 0
    return max(1, int(len(text) / CHARS_PER_TOKEN))


def estimate_message_tokens(message: dict) -> int:
    """Estima os tokens de uma única mensagem de chat."""
    role_tokens = 4  # Message framing tokens
    content_tokens = estimate_tokens(message.get("content", ""))

    # Chamadas de ferramenta gastam tokens extras
    tool_calls = message.get("tool_calls")
    if tool_calls:
        content_tokens += estimate_tokens(str(tool_calls))

    return role_tokens + content_tokens


def estimate_messages_tokens(messages: list[dict]) -> int:
    """Estima o total de tokens de uma lista de mensagens."""
    total = 0
    for msg in messages:
        total += estimate_message_tokens(msg)
    return total


class ContextBudget:
    """Controla a divisão do limite da janela de contexto.

    Divide os tokens entre:
    - Prompt de sistema
    - Conteúdo dos documentos
    - Histórico da sessão
    - Esquemas das ferramentas
    - Resposta (reservado)
    """

    def __init__(self, num_ctx: int | None = None):
        settings = get_settings()
        self.num_ctx = num_ctx or settings.num_ctx
        self.reserved_tokens = int(self.num_ctx * 0.15)  # 15% guardado p/ resposta
        self.available_tokens = self.num_ctx - self.reserved_tokens

        # Divisão do orçamento (% dos tokens livres)
        self.system_prompt_max = int(self.available_tokens * 0.12)  # ~12%
        self.document_max = int(self.available_tokens * 0.25)  # ~25%
        self.history_max = int(self.available_tokens * 0.35)  # ~35%
        self.tools_max = int(self.available_tokens * 0.10)  # ~10%
        self.memories_max = int(self.available_tokens * 0.08)  # ~8%
        self.working_memory_max = int(self.available_tokens * WORKING_MEMORY_MAX_RATIO)  # ~15%

    def analyze_messages(
        self, messages: list[dict], working_memory: WorkingMemory | None = None
    ) -> dict:
        """Analisa as mensagens atuais e devolve o resumo do orçamento."""
        system_tokens = 0
        history_tokens = 0
        doc_tokens = 0
        tool_tokens = 0

        for msg in messages:
            role = msg.get("role", "")
            tokens = estimate_message_tokens(msg)
            content = msg.get("content", "")

            if role == "system":
                if "Documento Anexado" in content:
                    doc_tokens += tokens
                elif "Ferramentas Disponiveis" in content:
                    tool_tokens += tokens
                elif (
                    "Fatos confirmados" in content
                    or "Tarefas pendentes" in content
                    or "Resultados recentes" in content
                ):
                    # Memória de trabalho injetada como mensagem de sistema
                    pass  # contada à parte pela estimativa da working_memory
                else:
                    system_tokens += tokens
            elif role in ("user", "assistant"):
                history_tokens += tokens
            else:
                history_tokens += tokens

        wm_tokens = working_memory.estimate_tokens() if working_memory else 0
        total_used = system_tokens + history_tokens + doc_tokens + tool_tokens + wm_tokens
        utilization = total_used / self.num_ctx if self.num_ctx > 0 else 0

        return {
            "system_tokens": system_tokens,
            "document_tokens": doc_tokens,
            "history_tokens": history_tokens,
            "tool_tokens": tool_tokens,
            "working_memory_tokens": wm_tokens,
            "total_used": total_used,
            "available": self.available_tokens,
            "utilization": utilization,
            "over_budget": utilization > MAX_CONTEXT_USE,
            "warnings": self._get_warnings(
                system_tokens, doc_tokens, history_tokens, tool_tokens, wm_tokens
            ),
        }

    def _get_warnings(self, system: int, doc: int, history: int, tools: int, wm: int) -> list[str]:
        """Gera avisos sobre o uso do orçamento."""
        warnings = []
        if system > self.system_prompt_max:
            warnings.append(
                f"System prompt ({system} tokens) exceeds budget ({self.system_prompt_max})"
            )
        if doc > self.document_max:
            warnings.append(f"Document ({doc} tokens) exceeds budget ({self.document_max})")
        if history > self.history_max:
            warnings.append(f"History ({history} tokens) exceeds budget ({self.history_max})")
        if tools > self.tools_max:
            warnings.append(f"Tools ({tools} tokens) exceeds budget ({self.tools_max})")
        if wm > self.working_memory_max:
            warnings.append(
                f"Working memory ({wm} tokens) exceeds budget ({self.working_memory_max})"
            )
        return warnings

    @staticmethod
    def _schema_tokens(tool: Any) -> int:
        """Estima quantos tokens um esquema de ferramenta gasta no envio."""
        schema = tool.para_openai() if hasattr(tool, "para_openai") else tool
        return estimate_tokens(str(schema))

    def trim_tools_to_budget(self, tools: list[Any], *, tools_max: int | None = None) -> list[Any]:
        """Corta esquemas do fim até caber no orçamento das ferramentas.

        As ferramentas mais importantes vêm primeiro em ``REGISTRO_FERRAMENTAS``,
        então o corte mantém o começo. Pelo menos uma ferramenta é mantida,
        mesmo que um esquema sozinho passe do limite.
        """
        if not tools:
            return tools
        limit = self.tools_max if tools_max is None else max(0, tools_max)
        if limit <= 0:
            return tools
        sizes = [self._schema_tokens(tool) for tool in tools]
        total = sum(sizes)
        keep = len(tools)
        while keep > 1 and total > limit:
            total -= sizes[keep - 1]
            keep -= 1
        return tools[:keep]

    def _relevance_score(self, msg: dict, query_terms: set[str] | None = None) -> float:
        """Dá nota de relevância para manter a mensagem.

        Maior = mais relevante. Considera:
        - Novidade (mensagens recentes valem mais)
        - Papel (resultado de ferramenta > assistente > usuário)
        - Palavras em comum com o pedido (se houver)
        """
        role = msg.get("role", "")
        content = msg.get("content", "") or ""

        # Nota base pelo papel
        if role == "tool":
            base = 1.0  # Resultados de ferramenta são fatos
        elif role == "assistant":
            base = 0.5  # Afirmações antigas do modelo podem estar erradas.
        else:
            base = 0.7  # Guarda a pergunta e as correções do usuário.

        # Bônus por palavras em comum
        bonus = 0.0
        if query_terms:
            words = set(content.lower().split())
            overlap = len(words & query_terms)
            bonus = min(0.3, overlap * 0.05)

        return base + bonus

    def trim_history(
        self,
        messages: list[dict],
        target_reduction: int = 0,
        *,
        query_terms: set[str] | None = None,
        working_memory: WorkingMemory | None = None,
    ) -> list[dict]:
        """Corta o histórico para caber no orçamento usando relevância, não FIFO.

        Estratégia:
        1. Mantém mensagens de sistema (inclui a memória de trabalho)
        2. Dá nota às mensagens da conversa pela relevância
        3. Remove primeiro as menos relevantes
        4. Sempre guarda pelo menos as 2 últimas trocas
        """
        if not messages:
            return messages

        system_msgs = [m for m in messages if m.get("role") == "system"]
        conv_msgs = [m for m in messages if m.get("role") != "system"]

        current_tokens = estimate_messages_tokens(conv_msgs)

        if target_reduction <= 0 and current_tokens <= self.history_max:
            return messages

        limit = self.history_max
        if target_reduction > 0:
            limit = min(limit, max(0, current_tokens - target_reduction))
        # Remove trocas inteiras: um resultado não pode perder a chamada que o originou.
        groups = conversation_groups(conv_msgs)
        user_groups = [group for group in groups if conv_msgs[group[0]].get("role") == "user"]
        protected_start = (
            user_groups[-min(2, len(user_groups))][0]
            if user_groups
            else len(conv_msgs) - min(2, len(conv_msgs))
        )
        scored = [
            (max(self._relevance_score(conv_msgs[i], query_terms) for i in group), group)
            for group in groups
            if group[-1] < protected_start
        ]
        removed_indexes = set()
        for _, group in sorted(scored):
            if current_tokens <= limit:
                break
            removed_indexes.update(group)
            current_tokens -= sum(estimate_message_tokens(conv_msgs[i]) for i in group)
        return system_msgs + [
            m for index, m in enumerate(conv_msgs) if index not in removed_indexes
        ]

    def summarize_if_needed(
        self,
        messages: list[dict],
        summarize_fn: Callable[[str], str] | None = None,
        *,
        working_memory: WorkingMemory | None = None,
        query_terms: set[str] | None = None,
    ) -> list[dict]:
        """Resume mensagens antigas se passar de 70% do orçamento.

        Gatilho: uso >= SUMMARIZE_TRIGGER (70%) ou over_budget (85%).
        Usa resumo via LLM se summarize_fn for dada; senão usa resumo
        mecânico local; por fim usa corte por relevância.

        Args:
            messages: lista de mensagens do chat
            summarize_fn: função opcional de resumo via LLM (texto -> texto)
            working_memory: WorkingMemory para entrar na conta de tokens
            query_terms: termos do pedido atual para a nota de relevância

        Returns:
            lista de mensagens otimizada
        """
        budget = self.analyze_messages(messages, working_memory)

        trigger = budget["utilization"] >= SUMMARIZE_TRIGGER or budget["over_budget"]
        if not trigger:
            return messages

        # Separa sistema da conversa
        system_msgs = [m for m in messages if m.get("role") == "system"]
        conv_msgs = [m for m in messages if m.get("role") != "system"]

        if len(conv_msgs) <= 4:
            return messages

        # Divide: antigas para resumir, recentes para guardar (6 últimas)
        split_point = next(
            group[0] for group in conversation_groups(conv_msgs) if group[-1] >= len(conv_msgs) - 6
        )
        if split_point == 0:
            return messages
        old_msgs = conv_msgs[:split_point]
        recent_msgs = conv_msgs[split_point:]

        # Gera o resumo das mensagens antigas
        old_text = "\n".join(
            f"{m.get('role', 'unknown')}: {m.get('content', '')[:200]}"
            for m in old_msgs
            if m.get("content")
        )

        summary = None
        if summarize_fn is not None:
            with contextlib.suppress(Exception):
                summary = summarize_fn(old_text)

        if summary is None:
            # Reserva mecânica local
            summary = _simple_summarize(old_text)

        summary_msg = {"role": "system", "content": f"Resumo da conversa anterior:\n{summary}"}
        return system_msgs + [summary_msg] + recent_msgs

    def inject_working_memory(
        self, messages: list[dict], working_memory: WorkingMemory
    ) -> list[dict]:
        """Injeta a memória de trabalho como mensagem de sistema se não vazia."""
        wm_text = working_memory.para_system_prompt()
        if not wm_text:
            return messages
        # Insere após as mensagens de sistema, antes da conversa
        system_msgs = [m for m in messages if m.get("role") == "system"]
        conv_msgs = [m for m in messages if m.get("role") != "system"]
        wm_msg = {"role": "system", "content": f"Memória de trabalho:\n{wm_text}"}
        return system_msgs + [wm_msg] + conv_msgs

    def get_stats(self) -> dict:
        """Devolve a configuração atual do orçamento."""
        return {
            "num_ctx": self.num_ctx,
            "reserved_tokens": self.reserved_tokens,
            "available_tokens": self.available_tokens,
            "system_prompt_max": self.system_prompt_max,
            "document_max": self.document_max,
            "history_max": self.history_max,
            "tools_max": self.tools_max,
            "memories_max": self.memories_max,
            "working_memory_max": self.working_memory_max,
        }


def _simple_summarize(text: str) -> str:
    """Resumo local simples: extrai as frases principais."""
    sentences = [s.strip() for s in text.split(".") if s.strip()]
    if len(sentences) <= 3:
        return text
    # Guarda primeira, do meio e última
    keep = [sentences[0], sentences[len(sentences) // 2], sentences[-1]]
    return ". ".join(keep) + "."


def get_budget(num_ctx: int | None = None) -> ContextBudget:
    """Devolve uma instância de ContextBudget."""
    return ContextBudget(num_ctx)


def conversation_groups(messages: list[dict]) -> list[list[int]]:
    """Agrupa uma pergunta com suas chamadas, resultados e resposta, sem mudar a ordem."""
    groups: list[list[int]] = []
    for index, message in enumerate(messages):
        if not groups or message.get("role") == "user":
            groups.append([])
        groups[-1].append(index)
    return groups


def prepare_agent_context(
    messages,
    tools,
    model,
    requested_output,
    *,
    num_ctx,
    working_memory=None,
    should_cancel=None,
    deadline=None,
    query_terms=None,
    preserve_history=False,
):
    """Reserva saída em cada iteração, contabilizando ferramentas e memória de trabalho."""
    import json

    from core.model_messages import normalize_model_messages
    from core.operation_control import check_control
    from core.response_budget import available_output_tokens

    runtime: dict[str, Any] = getattr(model, "runtime_info", lambda: {})()
    context = runtime.get("effective_context") if isinstance(runtime, dict) else None
    if not isinstance(context, int) or isinstance(context, bool) or context <= 0:
        context = num_ctx
    budget = get_budget(context)
    messages = normalize_model_messages(messages)
    if working_memory is not None:
        messages = normalize_model_messages(budget.inject_working_memory(messages, working_memory))
    original_count = len(messages)
    counter = getattr(model, "prompt_token_count", None)
    schema_tokens = estimate_tokens(json.dumps(tools, ensure_ascii=False)) if tools else 0
    while True:
        check_control(should_cancel, deadline)
        counted = (
            counter(messages, tools=tools or None, should_cancel=should_cancel, deadline=deadline)
            if callable(counter)
            else None
        )
        native = isinstance(counted, int) and not isinstance(counted, bool) and counted >= 0
        prompt_tokens = (
            counted
            if native and isinstance(counted, int)
            else estimate_messages_tokens(messages) + schema_tokens
        )
        output = available_output_tokens(context, prompt_tokens, requested_output)
        if output == requested_output or preserve_history:
            break
        reduced = budget.trim_history(
            messages, target_reduction=requested_output - output, query_terms=query_terms
        )
        if len(reduced) == len(messages):
            break
        messages = reduced
    check_control(should_cancel, deadline)
    return (
        messages,
        output,
        {
            "kind": "agent",
            "context_tokens": context,
            "prompt_tokens": prompt_tokens,
            "count_source": "native_template" if native else "estimate",
            "requested_output_tokens": requested_output,
            "output_tokens": output,
            "history_messages_removed": original_count - len(messages),
            "tool_count": len(tools),
        },
    )
