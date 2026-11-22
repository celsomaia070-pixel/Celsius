"""Shared deterministic turn plan; planning never grants access or executes tools."""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from core.direct_actions import (
    business_spreadsheet_arguments,
    direct_tool_allowed,
    inventory_chart_request,
    inventory_list_with_movements,
    inventory_report_arguments,
    module_list_action,
    movement_history_request,
    simple_memory_lookup,
    simple_news_query,
    student_report_arguments,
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
        if self.path == "inventory_chart":
            return all(
                direct_tool_allowed(tool, mode, agents)
                for tool in ("listar_estoque", "gerar_grafico")
            )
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
            # A autorização do usuário não torna uma pergunta geral operacional.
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
    if (
        not intent.explicit_task
        and inventory_list_with_movements(text)
        and ("inventory" in sources or allow_unscoped_reads)
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "inventory_with_history", "listar_estoque", source="inventory"
        )
    if (
        not intent.explicit_task
        and movement_history_request(text)
        and ("inventory" in sources or allow_unscoped_reads)
    ):
        intent = replace(intent, kind="tools", needs_rag=False, needs_memory=False)
        return TurnPlan(
            intent, sources, "read", "historico_movimentacoes", source="inventory"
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
    if inventory_chart_request(text) and ("inventory" in sources or allow_unscoped_reads):
        return TurnPlan(intent, sources, "inventory_chart", "gerar_grafico", source="inventory")
    report = inventory_report_arguments(text, source_modules=hints)
    if report is not None:
        return TurnPlan(
            intent, sources, "inventory_report", "gerar_relatorio_local", tuple(report.items())
        )
    business_sheet = business_spreadsheet_arguments(text, source_modules=hints)
    if business_sheet is not None:
        origin = {
            "Agenda": "agenda",
            "Fornecedores": "suppliers",
            "Clientes": "customers",
        }[business_sheet["fonte"]]
        return TurnPlan(
            intent,
            sources,
            "business_report",
            "gerar_relatorio_local",
            tuple(business_sheet.items()),
            origin,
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
    from core.agent_modes import detect_mode, get_mode, parse_mode_command, resolve_mode

    if plan.intent.quick_key:
        return "assistente"
    if plan.intent.kind == "control":
        return get_mode(requested).id
    if plan.intent.kind in {"conversation", "general"} and not plan.intent.explicit_task:
        return "assistente" if work_mode else get_mode(requested).id
    if (
        plan.path == "student_report"
        and detect_mode(plan.intent.text) == "escolar"
        and not parse_mode_command(plan.intent.text)
    ):
        from core.settings import get_settings

        default_mode = get_mode(get_settings().agent.default_mode).id
        requested_mode = get_mode(requested).id if requested else default_mode
        if requested_mode == default_mode and re.search(
            r"\b(?:aluno|aluna|estudante|educando|educanda)\s+[a-z0-9]",
            plan.intent.text.casefold(),
        ):
            return "escolar"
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
    if plan.path == "business_report":
        from core.settings import get_settings

        default_mode = get_mode(get_settings().agent.default_mode).id
        if not parse_mode_command(plan.intent.text) and (
            not requested or get_mode(requested).id == default_mode
        ):
            return "executor"
    if plan.path in {"inventory_report", "inventory_chart"}:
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
