"""Checa a origem das ferramentas do agente; aprovar nunca libera dado sozinho."""

from __future__ import annotations

from functools import wraps
from ipaddress import ip_address
from urllib.parse import urlparse

from core.message_intent import normalize_text
from core.module_access import MODULE_ACCESS_NAMES
from core.module_access_context import access_policy_enabled, current_access
from core.operation_control import check_control


def require_sources(*sources: str) -> None:
    check_control()
    from core.resource_access import require_module

    for source in sources:
        require_module(source)
    decision = current_access()
    if decision is None:
        return
    if decision.denial:
        raise PermissionError(decision.denial)
    missing = set(sources) - decision.grant.modules
    if missing:
        labels = ", ".join(MODULE_ACCESS_NAMES.get(source, source) for source in sorted(missing))
        raise PermissionError(
            f"Sem permissão para acessar {labels}. Para liberar neste pedido, "
            f"diga ou escreva: acesse {labels} e ..."
        )


def protect_source(source: str, *, action: str = "read"):
    def decorate(function):
        @wraps(function)
        def guarded(*args, **kwargs):
            require_sources(source)
            from core.resource_access import require_module

            require_module(source, action)
            if action != "write":
                return function(*args, **kwargs)
            from core.store_audit import record_write
            from core.transaction_audit import audit_operation

            settings = getattr(args[0], "settings", None) if args else None
            try:
                with audit_operation(source, function.__name__):
                    result = function(*args, **kwargs)
            except BaseException:
                record_write(settings, source, function.__name__, "raised")
                raise
            record_write(
                settings,
                source,
                function.__name__,
                "no_change" if result is False else "returned",
                value=result,
            )
            return result

        return guarded

    return decorate


def protect_service(source: str):
    """Protege a criação e o uso público, incluindo instâncias já guardadas."""

    def decorate(cls):
        for name, member in tuple(vars(cls).items()):
            if name in {"close", "shutdown", "add_listener"}:
                continue
            if (name == "__init__" or not name.startswith("_")) and callable(member):
                read = name == "__init__" or name.startswith(
                    (
                        "get",
                        "list",
                        "search",
                        "format",
                        "resolve",
                        "referenced",
                        "max_bytes",
                        "buscar",
                    )
                )
                read = read or name in {
                    "upcoming",
                    "due_reminders",
                    "prompt_context",
                    "document_summaries",
                    "warmup",
                    "itens_estoque_baixo",
                }
                setattr(
                    cls, name, protect_source(source, action="read" if read else "write")(member)
                )
            elif isinstance(member, property) and member.fget and not name.startswith("_"):
                setattr(cls, name, property(protect_source(source)(member.fget)))
        return cls

    return decorate


def report_sources(source: str) -> frozenset[str]:
    key = normalize_text(source)
    sources = set()
    if any(term in key for term in ("estoque", "execut", "operacional")):
        sources.add("inventory")
    if "cliente" in key or "execut" in key:
        sources.add("customers")
    if "fornecedor" in key or "execut" in key:
        sources.add("suppliers")
    if any(term in key for term in ("venda", "orcamento", "execut")):
        sources.add("quotes")
    if any(term in key for term in ("process", "prazo", "execut")):
        sources.add("cases_deadlines")
    return frozenset(sources)


_SOURCE_TOOLS = {
    "inventory": {
        "exportar_estoque_excel",
        "gerar_resumo_estoque_excel",
        "listar_estoque",
        "buscar_item_estoque",
        "entrada_estoque",
        "saida_estoque",
        "adicionar_item_estoque",
        "itens_estoque_baixo",
        "historico_movimentacoes",
    },
    "customers": {
        "listar_clientes",
        "cadastrar_cliente",
        "consultar_totais_clientes",
        "gerar_relatorio_clientes_excel",
    },
    "suppliers": {
        "listar_fornecedores",
        "cadastrar_fornecedor",
        "gerar_relatorio_fornecedores_excel",
    },
    "products_services": {"listar_produtos_servicos", "cadastrar_produto_servico"},
    "quotes": {
        "listar_orcamentos",
        "cadastrar_orcamento",
        "consultar_totais_orcamentos",
        "gerar_relatorio_orcamentos_excel",
    },
    "cases_deadlines": {"listar_processos_prazos", "cadastrar_processo_prazo"},
    "agenda": {
        "listar_agenda",
        "exportar_agenda_excel",
        "criar_compromisso_agenda",
        "marcar_lembrete_agenda",
    },
    "memory": {"salvar_memoria", "buscar_memoria"},
    "knowledge": {
        "indexar_documento",
        "listar_documentos_rag",
        "listar_alunos_documentos",
        "gerar_relatorio_alunos_documentos",
        "remover_documento",
    },
}
_TOOL_SOURCES = {tool: source for source, names in _SOURCE_TOOLS.items() for tool in names}
_PUBLIC_TOOLS = {
    "gerar_documento_local",
    "gerar_grafico",
    "informacoes_sistema",
    "pesquisar_web",
    "pesquisar_google",
    "pesquisar_noticias",
    "navegar_web",
    "abrir_no_navegador",
}
_FILE_TOOLS = {
    "ler_ultima_pagina_pdf",
    "analisar_csv",
    "processar_arquivo",
    "inspecionar_formulario_documento",
    "preencher_documento",
    "preencher_documento_com_fontes",
    "listar_arquivos",
    "ler_arquivo",
    "criar_editar_arquivo",
}


def is_authorized_local_consultation(name: str, arguments: dict) -> bool:
    """Uma liberação confiável dispensa nova aprovação para só leitura."""
    from core.tool_policy import Risk, assess_tool

    decision = current_access()
    if decision is None or decision.denial or not decision.grant.modules:
        return False
    assessment = assess_tool(name, arguments)
    if assessment.requires_confirmation or assessment.risk not in {Risk.READ, Risk.DERIVED}:
        return False
    source = _TOOL_SOURCES.get(name)
    if source:
        return decision.grant.allows(source)
    if name == "gerar_relatorio_local":
        sources = report_sources(str(arguments.get("fonte") or "Executivo"))
        return bool(sources) and sources <= decision.grant.modules
    if name in _FILE_TOOLS:
        return bool(decision.grant.modules & {"knowledge", "reports"})
    return name in {"gerar_documento_local", "gerar_grafico"}


def tool_available(name: str) -> bool:
    decision = current_access()
    if decision is None:
        return True
    if decision.denial:
        return False
    if name in _TOOL_SOURCES:
        return decision.grant.allows(_TOOL_SOURCES[name])
    if name == "gerar_relatorio_local":
        return bool(decision.grant.modules & report_sources("Executivo"))
    if name in _FILE_TOOLS:
        from core.tool_policy import Risk, assess_tool

        report_read = decision.grant.allows("reports") and assess_tool(name).risk is Risk.READ
        return bool(
            decision.grant.attached_paths or decision.grant.allows("knowledge") or report_read
        )
    return name in _PUBLIC_TOOLS


def enforce_tool_access(name: str, arguments: dict, *, settings=None) -> None:
    from core.agent_modes import get_mode
    from core.file_security import validate_agent_path
    from core.module_access_context import current_agent_modes
    from core.settings import get_settings

    check_control()
    from core.resource_access import require_module

    modes = current_agent_modes()
    if modes and not any(get_mode(mode).allows(name) for mode in modes):
        raise PermissionError("Ferramenta fora dos modos autorizados para este pedido.")

    if name in _TOOL_SOURCES:
        # O relatório cria só uma saída derivada; não modifica a biblioteca consultada.
        read = name.startswith(("listar_", "buscar_", "itens_", "historico_", "consultar_")) or (
            name
            in {
                "gerar_relatorio_alunos_documentos",
                "exportar_agenda_excel",
                "exportar_estoque_excel",
                "gerar_resumo_estoque_excel",
                "gerar_relatorio_clientes_excel",
                "gerar_relatorio_orcamentos_excel",
                "gerar_relatorio_fornecedores_excel",
            }
        )
        require_module(_TOOL_SOURCES[name], "read" if read else "write")
    elif name in {"executar_codigo", "criar_editar_arquivo", "abrir_no_navegador"}:
        require_module("knowledge", "execute")
    settings = settings or get_settings()
    decision = current_access()
    if decision is None:
        if access_policy_enabled(settings):
            raise PermissionError("Ferramenta sem contexto de autorização deste pedido.")
        return
    require_sources()
    if name in _TOOL_SOURCES:
        require_sources(_TOOL_SOURCES[name])
    elif name == "gerar_relatorio_local":
        source = str(arguments.get("fonte") or "Executivo")
        needed = report_sources(source)
        if not needed:
            raise PermissionError("Selecione uma fonte operacional válida para o relatório.")
        require_sources(*needed)
    elif name == "executar_codigo":
        # Job Objects e filtros de import não isolam arquivos privados do PC.
        raise PermissionError(
            "Execução de código indisponível no acesso restrito a módulos: "
            "o isolamento dos arquivos privados ainda precisa ser validado."
        )
    elif name not in _FILE_TOOLS and name not in _PUBLIC_TOOLS:
        raise PermissionError("Ferramenta sem política de acesso definida.")

    for key in ("caminho", "caminho_modelo", "diretorio"):
        if key in arguments:
            validate_agent_path(
                arguments[key],
                settings=settings,
                write=name == "criar_editar_arquivo",
            )
    if name == "listar_arquivos" and "diretorio" not in arguments:
        validate_agent_path(settings.base_dir, settings=settings)
    for path in arguments.get("caminhos_fontes", ()):
        validate_agent_path(path, settings=settings)
    for key in ("caminho_saida",):
        if arguments.get(key):
            validate_agent_path(arguments[key], settings=settings, write=True)
    if name in {"navegar_web", "abrir_no_navegador"}:
        url = str(arguments.get("url", ""))
        parsed = urlparse(url)
        if parsed.scheme.casefold() not in {"http", "https"}:
            raise PermissionError("A navegação restrita aceita somente páginas HTTP/HTTPS.")
        if parsed.hostname and parsed.hostname.casefold() in {"localhost", "127.0.0.1", "::1"}:
            raise PermissionError("Serviços locais não são fontes web públicas neste pedido.")
        if parsed.username is not None or parsed.password is not None:
            raise PermissionError("URLs com credenciais não são permitidas.")
        try:
            address = ip_address(parsed.hostname or "")
        except ValueError:
            address = None
        if address is not None and not address.is_global:
            raise PermissionError("Endereços privados não são fontes web públicas neste pedido.")
