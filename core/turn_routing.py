"""Shared deterministic turn plan; planning never grants access or executes tools."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from core.direct_actions import (
    agenda_excel_arguments,
    customers_report_excel_arguments,
    direct_tool_allowed,
    inventory_excel_arguments,
    inventory_list_with_movements,
    inventory_report_arguments,
    inventory_report_excel_arguments,
    module_list_action,
    quotes_report_excel_arguments,
    simple_memory_lookup,
    simple_news_query,
    student_report_arguments,
    suppliers_report_excel_arguments,
    youtube_open_arguments,
)
from core.message_intent import MessageIntent, classify_intent

if TYPE_CHECKING:
    from core.module_access import ModuleAccessDecision


@dataclass(frozen=True)
class TurnPlan:
    intent: MessageIntent
    authorized_sources: frozenset[str]
    path: str = "model"
    tool: str = ""
    parameters: tuple[tuple[str, object], ...] = ()
    source: str = ""

    @property
    def arguments(self) -> dict:
        return dict(self.parameters)

    def skips_model(self, mode: str, agents: list[str] | None = None) -> bool:
        if self.path == "inventory_with_history":
            return all(
                direct_tool_allowed(tool, mode, agents)
                for tool in ("listar_estoque", "historico_movimentacoes")
            )
        return self.path in {"quick", "control", "capabilities_report"} or bool(
            self.tool and direct_tool_allowed(self.tool, mode, agents)
        )

    def independent_read(self, mode: str, agents: list[str] | None = None) -> bool:
        """Só listagens locais exatas podem passar ao lado da fila do modelo."""
        # Extrair arquivos pode demorar; não ocupa a fila de consultas rápidas da agenda/cadastros.
        return (
            self.path in {"read", "inventory_with_history"}
            and self.tool != "listar_alunos_documentos"
            and self.skips_model(mode, agents)
        )

    @property
    def general_answer(self) -> bool:
        return (
            self.path == "model"
            and self.intent.kind == "general"
            and not self.intent.explicit_task
            and not self.intent.needs_memory
            and not self.intent.needs_rag
            and not self.authorized_sources
        )


def plan_turn(
    text: str,
    *,
    has_attachment: bool = False,
    access: ModuleAccessDecision | None = None,
    intent_sources=(),
    allow_unscoped_reads: bool = True,
) -> TurnPlan:
    """Cria o plano barato de um turno sem executar ferramentas.

    `access` é um escopo já validado. `intent_sources` serve apenas para
    classificar o texto; nunca transforma uma sugestão em permissão.
    """
    sources = access.grant.modules if access is not None and not access.denial else frozenset()
    # Requested sources help transport routing; only a validated grant authorizes execution.
    hints = sources or frozenset(intent_sources)
    intent = classify_intent(text, has_attachment=has_attachment, source_modules=hints)
    # Saudações, identidade e capacidades conhecidas não precisam de modelo.
    if intent.quick_key:
        return TurnPlan(intent, sources, "quick")
    if intent.kind == "control":
        return TurnPlan(intent, sources, "control")
    if access is not None and access.denial:
        return TurnPlan(intent, sources)
    from core.local_analytics import analytics_action

    analytics = analytics_action(text, has_attachment=has_attachment)
    if analytics is not None:
        tool, args, source = analytics
        if has_attachment or source in sources or allow_unscoped_reads:
            intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
            path = "attachment_read" if has_attachment else "read"
            return TurnPlan(intent, sources, path, tool, tuple(args.items()), source)
    if has_attachment:
        return TurnPlan(intent, sources)
    if agenda_excel_arguments(text) is not None and ("agenda" in sources or allow_unscoped_reads):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(intent, sources, "read", "exportar_agenda_excel", source="agenda")
    if inventory_excel_arguments(text) is not None and (
        "inventory" in sources or allow_unscoped_reads
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(intent, sources, "read", "exportar_estoque_excel", source="inventory")
    if inventory_report_excel_arguments(text) is not None and (
        "inventory" in sources or allow_unscoped_reads
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(intent, sources, "read", "gerar_resumo_estoque_excel", source="inventory")
    if customers_report_excel_arguments(text) is not None and (
        "customers" in sources or allow_unscoped_reads
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "read", "gerar_relatorio_clientes_excel", source="customers"
        )
    if quotes_report_excel_arguments(text) is not None and (
        "quotes" in sources or allow_unscoped_reads
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "read", "gerar_relatorio_orcamentos_excel", source="quotes"
        )
    if suppliers_report_excel_arguments(text) is not None and (
        "suppliers" in sources or allow_unscoped_reads
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "read", "gerar_relatorio_fornecedores_excel", source="suppliers"
        )
    if (
        not intent.explicit_task
        and inventory_list_with_movements(text)
        and ("inventory" in sources or allow_unscoped_reads)
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "inventory_with_history", "listar_estoque", source="inventory"
        )
    student_report = student_report_arguments(text)
    if student_report is not None and (sources or allow_unscoped_reads):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent,
            sources,
            "student_report",
            "gerar_relatorio_alunos_documentos",
            tuple(student_report.items()),
            "knowledge",
        )
    # Uma leitura sem acesso estrito não entra no executor; o ingress responde
    # imediatamente com a instrução de liberar o módulo.
    listing = module_list_action(text, sources) if (sources or allow_unscoped_reads) else None
    if listing is not None:
        tool, args, source = listing
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(intent, sources, "read", tool, tuple(args.items()), source)
    from core.capabilities import capabilities_report_format

    if capabilities_report_format(text):
        return TurnPlan(intent, sources, "capabilities_report", "gerar_documento_local")
    report = inventory_report_arguments(text, source_modules=hints)
    if report is not None:
        return TurnPlan(
            intent, sources, "inventory_report", "gerar_relatorio_local", tuple(report.items())
        )
    browser = youtube_open_arguments(text)
    if browser is not None:
        return TurnPlan(intent, sources, "browser", "abrir_no_navegador", tuple(browser.items()))
    if simple_news_query(text):
        return TurnPlan(intent, sources, "news", "pesquisar_noticias")
    if not intent.explicit_task and simple_memory_lookup(text, source_modules=hints):
        return TurnPlan(intent, sources, "memory", "buscar_memoria", source="memory")
    return TurnPlan(intent, sources)


def resolve_turn_mode(
    plan: TurnPlan, *, requested: str | None = None, work_mode: bool = False
) -> str:
    """Escolhe a fila adequada sem classificação semântica adicional."""
    from core.agent_modes import get_mode, parse_mode_command, resolve_mode

    if plan.intent.quick_key:
        return "assistente"
    if plan.intent.kind == "control":
        return get_mode(requested).id
    if plan.intent.kind in {"conversation", "general"} and not plan.intent.explicit_task:
        return "assistente" if work_mode else get_mode(requested).id
    if plan.path in {"read", "student_report", "attachment_read", "inventory_with_history"}:
        from core.settings import get_settings

        # Uma fonte exata tem precedência sobre pistas como «hoje», que sugerem web.
        # A escolha explícita de outro modo e sua lista de ferramentas continuam valendo.
        default_mode = get_mode(get_settings().agent.default_mode).id
        if not parse_mode_command(plan.intent.text) and (
            not requested or get_mode(requested).id == default_mode
        ):
            candidate = {"inventory": "estoque", "knowledge": "documentos"}.get(
                plan.source, "executor"
            )
            if direct_tool_allowed(plan.tool, candidate, None):
                return candidate
    if plan.path == "inventory_report":
        from core.settings import get_settings

        # A fonte identificada é inequívoca; manter a faixa Estoque sem classificador.
        # Uma seleção explícita diferente do padrão continua tendo precedência.
        default_mode = get_mode(get_settings().agent.default_mode).id
        if not parse_mode_command(plan.intent.text) and (
            not requested or get_mode(requested).id == default_mode
        ):
            return "estoque"
    if plan.authorized_sources == {"knowledge"} and plan.intent.needs_rag:
        from core.settings import get_settings
        from core.web_research import is_web_lookup

        default_mode = get_mode(get_settings().agent.default_mode).id
        if (
            not parse_mode_command(plan.intent.text)
            and (not requested or get_mode(requested).id == default_mode)
            and not is_web_lookup(plan.intent.text)
        ):
            return "documentos"
    mode = resolve_mode(plan.intent.text, requested=requested, semantic=False)
    if work_mode and plan.intent.kind == "task" and mode == "assistente":
        return "executor"
    return mode
