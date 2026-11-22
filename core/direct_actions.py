"""Plans for unambiguous local work that needs no model or semantic retrieval."""

import re
from urllib.parse import parse_qs, quote_plus, urlparse

from core.message_intent import normalize_text, strip_task_prefix
from core.module_access_context import is_access_memory_read as is_local_memory_read


def direct_tool_allowed(tool: str, mode_id: str | None, work_agents: list[str] | None) -> bool:
    from core.agent_modes import get_mode

    modes = work_agents or ([mode_id] if mode_id is not None else [])
    if any(get_mode(mode).id == "escolar" for mode in modes):
        return get_mode("escolar").allows(tool)
    return any(get_mode(mode).allows(tool) for mode in modes)


def _read_words(text: str) -> str:
    """Normaliza uma consulta de leitura e remove apenas preâmbulos seguros."""
    words = normalize_text(strip_task_prefix(text))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    words = re.sub(r"^por favor\s+|\s+por favor$", "", words)
    return re.sub(
        r"^(?:(?:voce )?(?:pode|poderia|consegue)(?: me)? |"
        r"(?:quero|preciso|gostaria) que (?:voce )?(?:me )?)",
        "",
        words,
    )


def inventory_chart_request(text: str) -> bool:
    """Reconhece somente pedidos simples de gráfico de todo o estoque."""
    words = _read_words(text).strip(" .!?")
    return bool(
        re.fullmatch(
            r"(?:agora )?(?:gere|gerar|crie|criar|faca|fazer|monte|mostre|exiba) "
            r"(?:um |o )?(?:grafico|crafico) de (?:barras|pizza) "
            r"(?:(?:do|de|da|desse|daquele) (?:(?:meu|nosso|o) )?(?:estoque|inventario)"
            r"|(?:dos|de|dos meus|de meus) (?:itens|produtos) "
            r"(?:do|de|da) (?:(?:meu|nosso|o) )?(?:estoque|inventario))",
            words,
        )
    )


def agenda_list_arguments(text: str) -> dict | None:
    """Only shortcut complete listing requests; leave filters and compound tasks to the agent."""
    words = _read_words(text)
    relative = re.fullmatch(
        r"(.+?) (?:de |para |n[ao] )?(hoje|amanha|esta semana|este mes|deste mes)", words
    )
    if relative and "proximos" not in relative[1]:
        base = agenda_list_arguments(relative[1])
        if base is not None and base.keys() <= {"dias", "todos"}:
            return {
                "periodo": relative[2].replace("deste", "este").replace(" ", "_"),
                **({"todos": True} if base.get("todos") else {}),
            }
    dates = re.fullmatch(
        r"(.+?) (?:de|entre) (\d{1,2}) (\d{1,2}) (\d{4}) (?:a|ate|e) (\d{1,2}) (\d{1,2}) (\d{4})",
        words,
    )
    if dates and "proximos" not in dates[1]:
        base = agenda_list_arguments(dates[1])
        if base is not None and base.keys() <= {"dias", "todos"}:
            from core.agenda import agenda_date_range

            start = f"{dates[4]}-{int(dates[3]):02}-{int(dates[2]):02}"
            end = f"{dates[7]}-{int(dates[6]):02}-{int(dates[5]):02}"
            try:
                agenda_date_range(start=start, end=end)
            except ValueError:
                return None
            return {
                "data_inicio": start,
                "data_fim": end,
                **({"todos": True} if base.get("todos") else {}),
            }
    if re.fullmatch(
        r"quais (?:sao )?(?:os )?(?:(?:meu|meus|minha|minhas) )?compromissos?"
        r"(?: (?:eu )?tenho| (?:estao )?(?:marcados|agendados|cadastrados))?",
        words,
    ):
        return {"dias": 14}
    match = re.fullmatch(
        r"(?:por favor )?(?:liste|listar|traga|mostre|mostrar|exiba|exibir|consulte|consultar|veja|verifique|confira) "
        r"(?:(todos) )?(?:(?:os|a) )?(?:(?:meu|meus|minha|minhas) )?"
        r"(?:compromissos?|agenda)(?: (?:que (?:estao|foram) )?"
        r"(?:listados|cadastrados|agendados|registrados|marcados))?"
        r"(?: (?:da|na) (?:minha )?agenda)?"
        r"(?: (?:nos |dos |para os )?proximos (\d{1,3}) dias)?(?: por favor)?",
        words,
    )
    if not match or (match[1] and match[2]):
        return None
    if match[2]:
        days = int(match[2])
        return {"dias": days} if 1 <= days <= 365 else None
    return {"todos": True} if match[1] else {"dias": 14}


def simple_memory_lookup(text: str, *, source_modules=None) -> bool:
    from core.message_intent import is_local_memory_read as classify_memory_read

    words = normalize_text(strip_task_prefix(text))
    memory_read = (
        is_local_memory_read(text)
        if source_modules is None
        else classify_memory_read(text, source_modules=source_modules)
    )
    return memory_read and not bool(
        re.search(
            r"\b(?:analise|analisar|resuma|resumir|compare|comparar|explique|explicar|"
            r"interprete|interpretar|sugira|sugerir|avalie|avaliar|deduza|conclua)\b",
            words,
        )
    )


def document_list_arguments(text: str) -> dict | None:
    """Retorna argumentos somente para uma listagem sem filtro ou segunda ação."""
    words = _read_words(text)
    if re.fullmatch(
        r"(?:mostrar|exibir|exiba|consultar|consultar|ver|veja) quais "
        r"(?:(?:sao )?(?:os|as) )?(?:(?:meus|minhas|todos os meus|todos os) )?documentos"
        r"(?: (?:eu )?(?:tenho|estao|existem|ha|disponiveis|anexados|indexados|cadastrados|locais))*",
        words,
    ):
        return {}
    if re.fullmatch(
        r"quais(?: sao)? (?:(?:os|as) )?(?:(?:meus|minhas|todos os meus|todos os) )?documentos"
        r"(?: (?:eu )?(?:tenho|estao|existem|ha|disponiveis|anexados|indexados|cadastrados|locais))*",
        words,
    ):
        return {}
    if re.fullmatch(
        r"(?:por favor )?(?:liste|listar|mostre|mostrar|exiba|exibir|consulte|consultar|veja|ver quais|verifique quais|quais(?: sao)?) "
        r"(?:(?:os|meus|todos os|todos os meus) )?documentos"
        r"(?: (?:eu|estao|tenho|existem|ha|disponiveis|anexados|indexados|cadastrados|locais))*"
        r"(?: (?:nesse|neste|no|na|do|da) (?:meu |minha )?"
        r"(?:modulo|base|biblioteca)(?: de documentos)?)?(?: por favor)?",
        words,
    ):
        return {}
    return None


def stock_quantity_read_arguments(text: str) -> dict | None:
    """Recognize a complete, single-item stock balance question from speech.

    Name matching happens against the real authorized inventory inside the
    tool. This parser never reads the catalog or treats similar names as IDs.
    """
    words = _read_words(text)
    request = re.sub(
        r"^(?:(?:me )?(?:diga|informe|mostre|mostra|veja|ve|verifique|confira|"
        r"consulte|consultar|traga|busque|procure|quero saber|preciso saber) )+",
        "",
        words,
    )
    request = re.sub(r"^por favor ", "", request)
    quantifier = (
        r"(?:quantas? (?:unidades?|pecas?|itens?|quantidades?)"
        r"(?: (?:eu |nos )?(?:tenho|temos|ha|existem|tem|restam))?"
        r"|quanto(?:s)? (?:eu |nos )?(?:tenho|temos|tem|ha|restam)"
        r"|qual(?: e)? (?:a )?(?:quantidade|saldo)"
        r"|(?:(?:a|o) )?(?:quantidade|saldo)(?: atual| disponivel)?)"
    )
    prefix = (
        rf"(?:{quantifier}) (?:que (?:eu )?tenho )?"
        r"(?:(?:no|em) (?:meu )?estoque )?"
        r"(?:do|da|de|dos|das) (?:item |produto |material )?"
    )
    match = re.fullmatch(prefix + r"(.+)", request)
    if not match:
        return None
    name = match.group(1)
    name = re.sub(r" (?:no|do) (?:meu )?estoque(?: agora)?$", "", name)
    name = re.sub(r" agora$", "", name).strip()
    if (
        len(name) < 2
        or len(name) > 160
        or name in {"estoque", "inventario", "todos", "todas", "itens", "produtos"}
        or re.search(
            r"\b(?:depois|tambem|e (?:de|dar|registre|retire|adicione|baixe|"
            r"exclua|gere|envie|mande|cancele|movimente))\b",
            name,
        )
    ):
        return None
    return {"query": name, "apenas_quantidade": True}


def student_report_arguments(text: str) -> dict | None:
    """Compila somente pedidos completos de relatório coletivo, sem ignorar filtros."""
    match = re.fullmatch(
        r"(?:faca|fazer|gere|gerar|crie|criar|elabore|produza|monte) "
        r"(?:um |o )?relatorio(?: (?:em )?(pdf|docx|word))? "
        r"(?:com (?:as )?(?:informacoes|dados)(?: (?:de|sobre))?|"
        r"(?:de|sobre|dos|das)) "
        r"(?:(?:cada|todos os|todas as|os|as) )?(?:alunos?|alunas?|estudantes?)"
        r"(?: (?:registrados|cadastrados|identificados|listados))?"
        r"(?: (?:nos|dos) (?:documentos|arquivos))?"
        r"(?: (?:em )?(pdf|docx|word))?",
        _read_words(text),
    )
    if not match or (match[1] and match[2] and match[1] != match[2]):
        return None
    # O pedido coletivo não pode virar um relatório de um aluno arbitrário.
    if not re.search(r"\b(?:cada|todos|todas|alunos|alunas|estudantes)\b", _read_words(text)):
        return None
    return {"formato": "pdf" if (match[1] or match[2]) == "pdf" else "docx"}


def inventory_list_with_movements(text: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:liste|listar|mostre|mostrar|exiba|consulte|traga) "
            r"(?:(?:todos|todos os|os|meus) )?itens "
            r"(?:(?:do|de|do meu) estoque )?"
            r"(?:(?:e )?(?:suas|as) )?movimentacoes e quantidades",
            _read_words(text),
        )
    )


def movement_history_request(text: str) -> bool:
    """Reconhece pedidos de histórico ou movimentações do estoque."""
    words = _read_words(text)
    # Strip optional "me" before listing verbs (e.g., "me mostre as movimentações")
    words = re.sub(r"^me ", "", words)
    listing = (
        r"(?:liste|listar|mostre|mostrar|exiba|exibir|consulte|consultar|traga|veja|ver)"
    )
    movs = r"movimentacoes"
    movs_ou_es = rf"(?:{movs}|entradas e saidas|entradas|saidas)"
    estoque = r"(?:do|de|da|no|em|do meu|no meu) (?:(?:meu )?(?:estoque|inventario))"
    ocorreu = r"(?:que )?(?:ocorreram|aconteceram|foram (?:feitas|registradas)|houve|houveram)"
    gere = r"(?:gere|gerar|crie|criar|faca|fazer|produza|emita|monte)"
    pede = r"(?:quero|preciso|de|da|me de|me da)"
    return bool(
        # "liste/mostre [todas] [as] movimentações [do estoque]"
        re.fullmatch(
            rf"{listing} "
            rf"(?:(?:todas|todos) )?(?:(?:as|os) )?(?:(?:ultimas|recentes) )?{movs_ou_es}"
            rf"(?: {ocorreu})?"
            rf"(?: {estoque})?",
            words,
        )
        # "liste/mostre [o] histórico [de movimentações] [do estoque]"
        or re.fullmatch(
            rf"{listing} (?:o )?historico"
            rf"(?: (?:de|das|dos) {movs_ou_es})?"
            rf"(?: {estoque})?",
            words,
        )
        # "[as] movimentações [do estoque]" (após prefix strip de "mostre/traga")
        or re.fullmatch(
            rf"(?:(?:todas|todos) )?(?:(?:as|os) )?(?:(?:ultimas|recentes) )?{movs}"
            rf"(?: {ocorreu})?"
            rf"(?: {estoque})?",
            words,
        )
        # "[as] entradas e saídas [do estoque]"
        or re.fullmatch(
            r"(?:(?:todas|todos) )?(?:(?:as|os) )?(?:(?:ultimas|recentes) )?"
            rf"(?:entradas e saidas|entradas|saidas)"
            rf"(?: {ocorreu})?"
            rf"(?: {estoque})?",
            words,
        )
        # "[o] histórico [de movimentações] [do estoque]"
        or re.fullmatch(
            rf"(?:o )?historico"
            rf"(?: (?:de|das|dos) {movs_ou_es})?"
            rf"(?: {estoque})?",
            words,
        )
        # "quais [são/foram] [as] movimentações/entradas e saídas [do estoque]"
        or re.fullmatch(
            r"quais (?:sao |foram )?(?:as )?(?:(?:ultimas|recentes) )?"
            rf"{movs_ou_es}"
            rf"(?:(?: {estoque})(?: {ocorreu})?|(?: {ocorreu})(?: {estoque})?)?",
            words,
        )
        # "gere/crie [um] relatório [de/das] movimentações [do estoque]"
        or re.fullmatch(
            rf"{gere} (?:um |uma |o |meu )?relatorio "
            rf"(?:(?:de|das|dos|com|sobre) )?(?:(?:as|os|todas as|todos os) )?"
            rf"{movs_ou_es}"
            rf"(?: {estoque})?",
            words,
        )
        # "gere/crie [um] relatório [do] histórico [de movimentações] [do estoque]"
        or re.fullmatch(
            rf"{gere} (?:um |uma |o |meu )?relatorio "
            rf"(?:do |de )?historico"
            rf"(?: (?:de|das|dos) {movs_ou_es})?"
            rf"(?: {estoque})?",
            words,
        )
        # "relatório [de/das] movimentações [do estoque]" (sem verbo gere/crie)
        or re.fullmatch(
            r"relatorio "
            rf"(?:(?:de|das|dos|com|sobre) )?(?:(?:as|os|todas as|todos os) )?"
            rf"{movs_ou_es}"
            rf"(?: {estoque})?",
            words,
        )
        # "relatório [do] histórico [de movimentações] [do estoque]" (sem verbo)
        or re.fullmatch(
            r"relatorio "
            rf"(?:do |de )?historico"
            rf"(?: (?:de|das|dos) {movs_ou_es})?"
            rf"(?: {estoque})?",
            words,
        )
        # "quero/me dê [um] relatório [de/das] movimentações [do estoque]"
        or re.fullmatch(
            rf"{pede} (?:um |uma |o |meu )?relatorio "
            rf"(?:(?:de|das|dos|com|sobre) )?(?:(?:as|os|todas as|todos os) )?"
            rf"{movs_ou_es}"
            rf"(?: {estoque})?",
            words,
        )
        # "quero ver [as] movimentações [do estoque]"
        or re.fullmatch(
            r"(?:quero|preciso) ver "
            rf"(?:(?:todas|todos) )?(?:(?:as|os) )?(?:(?:ultimas|recentes) )?{movs_ou_es}"
            rf"(?: {ocorreu})?"
            rf"(?: {estoque})?",
            words,
        )
    )


def module_list_action(text: str, sources=()) -> tuple[str, dict, str] | None:
    """Reconhece leituras exatas sem descartar filtro ou segunda ação."""
    if re.fullmatch(
        r"(?:liste|listar|mostre|mostrar|exiba|traga|consulte|quais(?: sao)?) "
        r"(?:(?:todos|todas) )?(?:(?:os|as|meus|minhas) )*"
        r"(?:alunos|alunas|estudantes)"
        r"(?: (?:registrad[oa]s|cadastrad[oa]s|matriculad[oa]s|identificad[oa]s))?"
        r"(?: (?:nos|dos|na|da) (?:meus |minhas )?(?:documentos|arquivos|biblioteca))?",
        _read_words(text),
    ):
        return "listar_alunos_documentos", {}, "knowledge"
    item_query = stock_quantity_read_arguments(text)
    if item_query is not None:
        return "buscar_item_estoque", item_query, "inventory"
    filtered = filtered_module_read(text, sources)
    if filtered is not None:
        return filtered
    args = agenda_list_arguments(text)
    if args is not None:
        return "listar_agenda", args, "agenda"
    args = document_list_arguments(text)
    if args is not None:
        return "listar_documentos_rag", args, "knowledge"
    targets = (
        ("inventory", "listar_estoque", r"estoque|inventario|itens|pecas|componentes|materiais"),
        ("customers", "listar_clientes", r"clientes"),
        ("suppliers", "listar_fornecedores", r"fornecedores"),
        (
            "products_services",
            "listar_produtos_servicos",
            r"produtos e servicos|produtos|servicos|catalogo",
        ),
        ("quotes", "listar_orcamentos", r"orcamentos"),
        ("cases_deadlines", "listar_processos_prazos", r"processos e prazos|processos|prazos"),
    )
    words = _read_words(text)
    listing = r"(?:liste|listar|mostre|mostrar|exiba|exibir|consulte|consultar|veja|traga)"
    for source, tool, target in targets:
        if re.fullmatch(
            rf"(?:{listing} (?:(?:todos|todas) )?(?:(?:os|as) )?(?:(?:meus|minhas|meu) )?"
            rf"(?:{target})|quais (?:sao )?(?:(?:os|as) )?(?:(?:meus|minhas) )?(?:{target}))"
            r"(?: (?:eu )?tenho| (?:estao )?(?:cadastrados|cadastradas|registrados|registradas|disponiveis))?",
            words,
        ):
            return tool, ({} if source == "inventory" else {"limite": 200}), source
    if len(sources) == 1 and re.fullmatch(rf"{listing} (?:tudo|todos|todas)", words):
        source = next(iter(sources))
        if source == "agenda":
            return "listar_agenda", {"todos": True}, source
        if source == "knowledge":
            return "listar_documentos_rag", {}, source
        for candidate, tool, _ in targets:
            if candidate == source:
                return tool, ({} if source == "inventory" else {"limite": 200}), source
    return None


def filtered_module_read(text: str, sources=()) -> tuple[str, dict, str] | None:
    """Só reconhece filtros completos e textuais; não interpreta cidade como campo existente."""
    words = _read_words(text)
    action = r"(?:liste|listar|mostre|mostrar|exiba|consulte|veja|traga)"
    stock = r"(?:itens|pecas|componentes|materiais|estoque)"
    if re.fullmatch(
        rf"(?:{action} (?:(?:os|as) )?(?:{stock})|quais (?:os |as |sao os )?(?:{stock}))"
        r"(?: (?:estao|que estao))? (?:com estoque )?abaixo (?:do |de seu )?(?:estoque )?minimo",
        words,
    ):
        return "itens_estoque_baixo", {"estrito": True}, "inventory"
    if re.fullmatch(rf"{action} (?:(?:os|as) )?(?:{stock}) (?:que )?precisam de reposicao", words):
        return "itens_estoque_baixo", {}, "inventory"
    page = re.fullmatch(
        rf"{action} (?:os )?(clientes|fornecedores) (?:na |da )?pagina (\d{{1,4}})", words
    )
    if page and int(page[2]) > 0:
        source = "customers" if page[1] == "clientes" else "suppliers"
        tool = "listar_clientes" if source == "customers" else "listar_fornecedores"
        return tool, {"limite": 50, "inicio": (int(page[2]) - 1) * 50}, source
    quoted = re.fullmatch(
        r"(.*?)\s+(['\"])([^'\"\r\n]{1,160})\2(.*?)[.!?]*", strip_task_prefix(text).strip()
    )
    if not quoted or not quoted[3].strip():
        return None
    page_arguments = {"limite": 200}
    if quoted[4].strip():
        suffix = re.fullmatch(r"(?:na |da )?pagina (\d{1,4})", _read_words(quoted[4]))
        if not suffix or int(suffix[1]) < 1:
            return None
        page_arguments = {"limite": 50, "inicio": (int(suffix[1]) - 1) * 50}
    prefix = _read_words(quoted[1])
    structured = re.fullmatch(
        rf"{action} (?:os )?(clientes|fornecedores) (?:com |por )?"
        r"(status|tipo|segmento|categoria)",
        prefix,
    )
    if structured:
        source = "customers" if structured[1] == "clientes" else "suppliers"
        valid_fields = (
            {"status", "tipo", "segmento"} if source == "customers" else {"status", "categoria"}
        )
        if structured[2] not in valid_fields:
            return None
        tool = "listar_clientes" if source == "customers" else "listar_fornecedores"
        return tool, {structured[2]: quoted[3].strip(), **page_arguments}, source
    target = re.fullmatch(
        r"(?:busque|buscar|pesquise|pesquisar|liste|listar|mostre|mostrar|consulte|consultar) "
        r"(?:os )?(clientes|fornecedores) (?:por|contendo|que contenham|com o texto|com texto)",
        prefix,
    )
    if not target and len(sources) == 1:
        source = next(iter(sources))
        if source in {"customers", "suppliers"} and re.fullmatch(
            r"(?:busque|buscar|pesquise|pesquisar|liste|mostre|consulte) "
            r"(?:por|contendo|com o texto|com texto)",
            prefix,
        ):
            tool = "listar_clientes" if source == "customers" else "listar_fornecedores"
            return tool, {"filtro": quoted[3].strip(), **page_arguments}, source
    if target:
        source = "customers" if target[1] == "clientes" else "suppliers"
        tool = "listar_clientes" if source == "customers" else "listar_fornecedores"
        return tool, {"filtro": quoted[3].strip(), **page_arguments}, source
    return None


def memory_lookup_response(text: str, memories: list[str]) -> str | None:
    if not simple_memory_lookup(text):
        return None
    records = list(dict.fromkeys(str(m).strip() for m in memories if str(m).strip()))
    if not records:
        return (
            "Não encontrei registro relevante nas memórias consultadas. "
            "Isso não confirma nem descarta uma relação."
        )
    return "Nas suas memórias, encontrei estes registros:\n\n" + "\n\n".join(
        "> " + record.replace("\n", "\n> ") for record in records
    )


def youtube_open_arguments(text: str) -> dict | None:
    body = strip_task_prefix(text).strip().rstrip(".!?")
    body = re.sub(
        r"^(?:ol[aá]|oi|bom dia|boa tarde|boa noite)(?: celsius)?[\s,!.]+",
        "",
        body,
        flags=re.IGNORECASE,
    )
    prefix = r"(?:por favor[, ]+)?(?:pode |poderia )?(?:abra|abrir|abre)\s+(?:o\s+)?"
    site = r"you\s*tube"
    match = re.fullmatch(
        prefix
        + site
        + r"(?:\s+(?:em|com|sobre|(?:e\s+)?(?:pesquise|procure|busque)(?:\s+por)?)\s+(.+))?",
        body,
        re.IGNORECASE,
    )
    if match:
        term = (match[1] or "").strip()
    else:
        match = re.fullmatch(prefix + r"(.+?)\s+no\s+" + site, body, re.IGNORECASE)
        if not match:
            return None
        term = match[1].strip()
    if (
        "\n" in body
        or ";" in body
        or len(term) > 500
        or re.search(
            r"\b(?:e|depois|entao|tambem)\s+(?:depois\s+)?(?:abra|abrir|envie|mande|baixe|salve|toque|reproduza|analise|resuma|exclua|compre|gere|acesse|pesquise|faca|consulte|liste|mostre|cadastre|registre|adicione|remova|apague|execute|agende|crie|preencha|edite)\b",
            normalize_text(term),
        )
    ):
        return None
    target = "https://www.youtube.com"
    if term:
        target += "/results?search_query=" + quote_plus(term)
    return {"url": target}


def same_youtube_open(expected: dict, actual: dict) -> bool:
    if expected == actual:
        return True
    if set(actual) != {"url"}:
        return False
    target = urlparse(expected["url"])
    term = parse_qs(target.query).get("search_query", [""])[0]
    legacy = "youtube" + (" " + term if term else "")
    return str(actual["url"]).strip().casefold() == legacy.casefold()


def simple_news_query(text: str) -> str | None:
    words = normalize_text(strip_task_prefix(text))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    if re.search(
        r"\b(?:analise|resuma|compare|explique|impacto|envie|mande|gere|crie|documentos?|meus?|minhas?|anexos?)\b",
        words,
    ):
        return None
    if re.fullmatch(
        r"(?:por favor )?(?:(?:liste|traga|mostre|busque|pesquise)(?: pra mim| para mim)?|"
        r"preciso que (?:voce )?me traga)(?: da web| na web| na internet)? "
        r"(?:as )?(?:principais )?noticias(?: .+)?",
        words,
    ):
        return strip_task_prefix(text)
    return None


def business_spreadsheet_arguments(text: str, *, source_modules=()) -> dict | None:
    """Identify only complete, unfiltered requests to export a local business table.

    Routing is not authorization: read/write grants are verified by the tool
    and underlying services when the report is actually generated.
    """
    words = normalize_text(strip_task_prefix(text))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    match = re.fullmatch(
        r"(?:por favor )?(?:agora )?"
        r"(?:(?:eu )?quero que (?:voce )?|gostaria que (?:voce )?|"
        r"preciso que (?:voce )?|pode |poderia )?"
        r"(?:gere|gerar|crie|criar|faca|produza|monte|exporte) "
        r"(?:(?:um|uma|o|a) )?"
        r"(?:planilha|arquivo excel)"
        r"(?: (?:de|em|no formato) (?:excel|xlsx))?"
        r" (?:de|do|da|dos|das|com) "
        r"(?:(?:o|a|os|as|meu|meus|minha|minhas) )?"
        r"(agenda|fornecedores?|clientes?)"
        r"(?: (?:completa|completos|completo|atuais|atual))?"
        r"(?: por favor)?",
        words,
    )
    if not match:
        return None
    source = match[1]
    if source == "agenda":
        label = "Agenda"
    elif source.startswith("fornecedor"):
        label = "Fornecedores"
    else:
        label = "Clientes"
    return {
        "titulo": f"Planilha de {label.lower()}",
        "tipo": label,
        "fonte": label,
        "formato": "xlsx",
        "periodo": "Todos os registros",
    }


def inventory_report_arguments(text: str, *, source_modules=()) -> dict | None:
    words = normalize_text(strip_task_prefix(text))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    match = re.fullmatch(
        r"(?:por favor )?(?:pode |poderia |quero que (?:voce )?|preciso que (?:voce )?)?"
        r"(?:gere|gerar|crie|criar|faca|produza|emita) (?:um |uma |o |meu )?"
        r"relatorio (?:completo |geral |atual )?(?:(?:de|do|sobre) )?"
        r"(?:(?:o )?meu )?(?:estoque|inventario)(?: atual| completo)?"
        r"(?: (?:em |no formato )?(pdf|docx|word|xlsx|excel|markdown|md))?(?: por favor)?",
        words,
    )
    # O comando «acesse estoque» já definiu a fonte: não exigir que ela seja repetida.
    # O atalho continua limitado ao pedido inteiro, sem ignorar filtros ou outras ações.
    if not match and frozenset(source_modules) == {"inventory"}:
        match = re.fullmatch(
            r"(?:por favor )?(?:pode |poderia |quero que (?:voce )?|preciso que (?:voce )?)?"
            r"(?:gere|gerar|crie|criar|faca|produza|emita) (?:um |uma |o |meu )?"
            r"relatorio(?: completo| geral| atual)?"
            r"(?: (?:em |no formato )?(pdf|docx|word|xlsx|excel|markdown|md))?(?: por favor)?",
            words,
        )
    if not match:
        # A request for an actual Excel inventory sheet is not required to
        # contain the word "relatorio". Match the entire sentence so filters,
        # extra actions and unrelated data cannot be silently discarded.
        sheet = re.fullmatch(
            r"(?:por favor )?(?:agora )?"
            r"(?:(?:eu )?quero que (?:voce )?|"
            r"gostaria que (?:voce )?|preciso que (?:voce )?|"
            r"pode |poderia )?"
            r"(?:gere|gerar|crie|criar|faca|produza|monte|exporte) "
            r"(?:um |uma |o |a )?"
            r"(?:planilha|arquivo excel)"
            r"(?: (?:de|em|no formato) (?:excel|xlsx))?"
            r" (?:de|do|da|dos|com) (?:(?:o|a|meu|minha|meus|minhas) )?"
            r"(?:estoque|inventario)(?: (?:completo|atual))?"
            r"(?: por favor)?",
            words,
        )
        if sheet is None and "inventory" in frozenset(source_modules):
            # In a turn that explicitly authorized ESTOQUE, "dos itens"
            # refers to that source. The entire sentence must match: never
            # discard a filter, write operation or external delivery request.
            sheet = re.fullmatch(
                r"(?:por favor )?(?:agora )?"
                r"(?:(?:eu )?quero que (?:voce )?|"
                r"gostaria que (?:voce )?|preciso que (?:voce )?|"
                r"pode |poderia )?"
                r"(?:gere|gerar|crie|criar|faca|produza|monte|exporte) "
                r"(?:um |uma |o |a )?"
                r"(?:planilha|arquivo excel)"
                r"(?: (?:de|em|no formato) (?:excel|xlsx))?"
                r" (?:de|dos|com) (?:(?:todos|os|meus) )?itens"
                r"(?: (?:do|de) (?:meu )?(?:estoque|inventario))?"
                r"(?: por favor)?",
                words,
            )
        if sheet is None:
            return None
        return {
            "titulo": "Planilha de estoque",
            "tipo": "Estoque",
            "fonte": "Estoque",
            "formato": "xlsx",
            "periodo": "Atual",
        }
    output_format = {"word": "docx", "excel": "xlsx", "markdown": "md"}.get(
        match[1], match[1] or "pdf"
    )
    return {
        "titulo": "Relatório de estoque",
        "tipo": "Estoque",
        "fonte": "Estoque",
        "formato": output_format,
        "periodo": "Atual",
    }
