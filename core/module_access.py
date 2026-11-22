"""Interpreta o pedido explícito de acesso aos módulos.

O parser trabalha somente com a mensagem atual. A decisão cruza o módulo dito
pelo usuário com os módulos realmente disponíveis e produz um escopo limitado
à conversa. Ler ou escrever os dados continua sendo responsabilidade das
ferramentas autorizadas.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from core.message_intent import (
    classify_intent,
    is_local_project_fact,
    normalize_text,
    strip_task_prefix,
)
from core.modules import (
    MODULE_AGENDA,
    MODULE_CASES_DEADLINES,
    MODULE_CUSTOMERS,
    MODULE_FINANCE,
    MODULE_INVENTORY,
    MODULE_KNOWLEDGE,
    MODULE_NOTIFICATIONS,
    MODULE_PRODUCTS_SERVICES,
    MODULE_QUOTES,
    MODULE_REPORTS,
    MODULE_SUPPLIERS,
)

MODULE_MEMORY = "memory"
MODULE_ACCESS_NAMES = {
    MODULE_INVENTORY: "ESTOQUE",
    MODULE_KNOWLEDGE: "DOCUMENTOS",
    MODULE_REPORTS: "RELATÓRIOS",
    MODULE_MEMORY: "MEMÓRIAS",
    MODULE_AGENDA: "AGENDA",
    MODULE_CUSTOMERS: "CLIENTES",
    MODULE_SUPPLIERS: "FORNECEDORES",
    MODULE_PRODUCTS_SERVICES: "PRODUTOS E SERVIÇOS",
    MODULE_CASES_DEADLINES: "PROCESSOS E PRAZOS",
    MODULE_QUOTES: "ORÇAMENTOS",
    MODULE_FINANCE: "FINANCEIRO",
    MODULE_NOTIFICATIONS: "CANAIS E NOTIFICAÇÕES",
}
EDUCATION_ACCESS_NAMES = {
    "education_students": "ESTUDANTES",
    "education_cases": "CASOS ESCOLARES",
    "education_plans": "PLANOS PEDAGÓGICOS",
    "education_sessions": "ATENDIMENTOS",
    "education_attendance": "FREQUÊNCIA",
    "education_reports": "RELATÓRIOS ESCOLARES",
    "education_documents": "DOCUMENTOS ESCOLARES",
}
ALL_ACCESS_NAMES = {**MODULE_ACCESS_NAMES, **EDUCATION_ACCESS_NAMES}
_ALIASES = {
    "estoque": MODULE_INVENTORY,
    "inventario": MODULE_INVENTORY,
    "documentos": MODULE_KNOWLEDGE,
    "relatorios": MODULE_REPORTS,
    "memorias": MODULE_MEMORY,
    "memoria": MODULE_MEMORY,
    "agenda": MODULE_AGENDA,
    "clientes": MODULE_CUSTOMERS,
    "fornecedores": MODULE_SUPPLIERS,
    "formedcedores": MODULE_SUPPLIERS,
    "produtos e servicos": MODULE_PRODUCTS_SERVICES,
    "processos e prazos": MODULE_CASES_DEADLINES,
    "orcamentos": MODULE_QUOTES,
    "financeiro": MODULE_FINANCE,
    "canais e notificacoes": MODULE_NOTIFICATIONS,
    "estudantes": "education_students",
    "alunos": "education_students",
    "alunas": "education_students",
    "casos escolares": "education_cases",
    "planos pedagogicos": "education_plans",
    "planos educacionais": "education_plans",
    "pei": "education_plans",
    "paee": "education_plans",
    "pdi": "education_plans",
    "atendimentos": "education_sessions",
    "frequencia": "education_attendance",
    "presenca": "education_attendance",
    "relatorios escolares": "education_reports",
    "documentos escolares": "education_documents",
}
_ALIAS_TOKENS = sorted(
    ((tuple(alias.split()), source) for alias, source in _ALIASES.items()),
    key=lambda entry: len(entry[0]),
    reverse=True,
)
_GREETING = re.compile(r"^(?:ol[aá]|oi|bom dia|boa tarde|boa noite)(?:\s+celsius)?[\s,!.]+", re.I)
_ACTION = (
    r"\b(?:consulte|consultar|liste|listar|mostre|mostrar|leia|ler|busque|buscar|"
    r"procure|verifique|veja|analise|resuma|compare|gere|gerar|crie|criar|faca|"
    r"cadastre|registre|adicione|remova|exclua|apague|atualize|preencha|edite|"
    r"exporte|salve|agende|marque|acesse|entrada|saida|baixa)\b"
)
_CONCEPTUAL = (
    r"^(?:(?:me |pode me )?explique|o que e|o que sao|como "
    r"(?:funciona|organizar|criar|gerar|preencher)|qual (?:e )?a diferenca)\b"
)
_PUBLIC = r"\b(?:internet|web|google|noticias?|publicos?|publicas?)\b"
_QUOTED = re.compile(
    r'```[\s\S]*?```|`[^`]*`|"[^"]*"|“[^”]*”|‘[^’]*’|(?<!\w)\x27[^\x27]*\x27(?!\w)'
)
_POSSESSIVE = r"(?:meu|minha|meus|minhas|nosso|nossa|nossos|nossas)"
_SOURCES = {
    MODULE_INVENTORY: r"\b(?:estoque|inventario|movimentacoes de estoque)\b",
    MODULE_CUSTOMERS: r"\bclientes?\b",
    MODULE_SUPPLIERS: r"\b(?:fornecedor(?:es)?|formedcedores)\b",
    MODULE_PRODUCTS_SERVICES: r"\b(?:produtos e servicos|catalogo(?: comercial)?)\b",
    MODULE_QUOTES: r"\borcamentos?\b",
    MODULE_FINANCE: r"\b(?:financeiro|contas a pagar|contas a receber|lancamentos financeiros)\b",
    MODULE_AGENDA: r"\b(?:agenda|compromissos?|lembretes?|reunioes|reuniao)\b",
    MODULE_CASES_DEADLINES: r"\b(?:processos e prazos|processos judiciais|prazos cadastrados)\b",
    MODULE_NOTIFICATIONS: r"\b(?:canais e notificacoes|notificacoes cadastradas)\b",
}


@dataclass(frozen=True)
class ModuleAccessRequest:
    original_text: str
    command: str
    requested_modules: frozenset[str] = frozenset()
    has_access_prefix: bool = False
    error: str = ""


@dataclass(frozen=True)
class ModuleAccessGrant:
    """Caminhos anexados já validados pela entrada confiável/segurança de arquivos."""

    scope: str
    modules: frozenset[str] = frozenset()
    attached_paths: frozenset[str] = frozenset()

    def allows(self, module_id: str) -> bool:
        return module_id in self.modules


@dataclass(frozen=True)
class ModuleAccessDecision:
    request: ModuleAccessRequest
    grant: ModuleAccessGrant
    required_modules: frozenset[str]
    missing_modules: frozenset[str]
    unavailable_modules: frozenset[str] = frozenset()
    available_modules: frozenset[str] | None = None

    @property
    def denial(self) -> str:
        if self.request.error:
            return self.request.error
        if self.unavailable_modules:
            names = _names(self.unavailable_modules)
            return (
                f"Sem permissão para acessar {names}. "
                "O acesso solicitado não está disponível para este usuário/configuração."
            )
        if self.missing_modules:
            names = _names(self.missing_modules)
            from core.direct_actions import student_report_arguments

            if self.missing_modules == {MODULE_KNOWLEDGE} and student_report_arguments(
                self.request.command
            ):
                return (
                    "Sem permissão para acessar DOCUMENTOS neste pedido. "
                    "Para consultar as informações de cada aluno e gerar um relatório novo, envie: "
                    f"ACESSE DOCUMENTOS: {self.request.command}"
                )
            if len(self.required_modules) == 1 and self.request.command:
                # Offer a complete, user-originated command without implicitly
                # granting access. The user must choose to send it again.
                command = strip_task_prefix(self.request.command).strip()
                if command and len(command) <= 320:
                    task_prefix = (
                        "TAREFA: "
                        if self.request.command.lstrip().upper().startswith("TAREFA:")
                        else ""
                    )
                    return (
                        f"Sem permissão para acessar {names} neste pedido. "
                        "Para autorizar o acesso nesta conversa, envie: "
                        f"{task_prefix}acesse {names} e {command}"
                    )
            return (
                f"Sem permissão para acessar {names}. Para liberar nesta conversa, "
                f"diga ou escreva: acesse {names} e ..."
            )
        return ""


def _names(sources: Iterable[str]) -> str:
    return ", ".join(name for key, name in ALL_ACCESS_NAMES.items() if key in sources)


def _match_source(tokens, index):
    while index < len(tokens) and tokens[index][0] in {
        "o",
        "a",
        "os",
        "as",
        "modulo",
        "modulos",
        "de",
        "do",
        "da",
    }:
        index += 1
    for alias, source in _ALIAS_TOKENS:
        if tuple(token[0] for token in tokens[index : index + len(alias)]) == alias:
            return source, index + len(alias)
    return None, index


def parse_module_access(text: str, *, selected_modules: Iterable[str] = ()) -> ModuleAccessRequest:
    """Lê só a mensagem atual do usuário, nunca histórico, docs ou saída de ferramenta."""
    original = str(text or "").strip()
    selected = frozenset(selected_modules)
    if not selected <= ALL_ACCESS_NAMES.keys():
        return ModuleAccessRequest(original, original, error="Módulo de acesso não reconhecido.")
    task = bool(re.match(r"^TAREFA\s*:", original, re.I))
    body = strip_task_prefix(original)
    body = _GREETING.sub("", body, count=1)
    body = re.sub(r"^por favor[\s,]+", "", body, count=1, flags=re.I)
    prefix = re.match(
        r"^(?:(?:entre|entra)[\s,.:;]+)?(?:acesse|acessa|acessar)\b[\s:,]*",
        body,
        re.I,
    )
    if not prefix:
        return ModuleAccessRequest(original, original, selected)
    tail = body[prefix.end() :]
    # Guarda posições no texto original, não no texto sem acento.
    tokens = [
        (normalize_text(match[0]), match.start(), match.end())
        for match in re.finditer(r"[\w\u0300-\u036f]+", tail)
    ]
    source, end = _match_source(tokens, 0)
    before = tail[: tokens[0][1]] if tokens else tail
    if not source or before.strip(" \t:"):
        # "acesse https://..." e "acesse Google" continuam navegação pública.
        explicit_module = bool(re.match(r"^(?:o |a )?modulo\b", normalize_text(tail)))
        unknown_code = bool(tokens and tail[tokens[0][1] : tokens[0][2]].isupper())
        navigation = bool(
            re.match(r"^(?:https?://|www\.|(?:o )?(?:site|youtube|google)\b)", tail, re.I)
        )
        if explicit_module or unknown_code or before.strip() or not navigation:
            return ModuleAccessRequest(
                original,
                original,
                has_access_prefix=True,
                error="Módulo de acesso não reconhecido. Use um nome de módulo disponível.",
            )
        return ModuleAccessRequest(original, original, selected)
    if re.search(r"[^\w\s\u0300-\u036f,:;.]", tail[: tokens[end - 1][2]]):
        return ModuleAccessRequest(
            original,
            original,
            has_access_prefix=True,
            error="Use o nome do módulo diretamente após acesse, sem citações.",
        )
    requested = set(selected)
    requested.add(source)
    consumed = tokens[end - 1][2]
    while end < len(tokens):
        gap = tail[consumed : tokens[end][1]]
        index = end
        if tokens[index][0] == "e":
            index += 1
        elif "," not in gap and ";" not in gap:
            break
        repeated = index < len(tokens) and tokens[index][0] == "acesse"
        if repeated:
            index += 1
        source, next_index = _match_source(tokens, index)
        if not source:
            unknown_code = (
                index < len(tokens)
                and tail[tokens[index][1] : tokens[index][2]].isupper()
                and not re.fullmatch(_ACTION, tokens[index][0])
                and tokens[index][0] not in {"quem", "qual", "que", "como", "o"}
                and (index + 1 == len(tokens) or tokens[index + 1][0] == "e")
            )
            remainder = tail[tokens[index][1] :] if index < len(tokens) else ""
            module_label = bool(re.match(r"^(?:o |a )?modulo\b", normalize_text(remainder)))
            if repeated or unknown_code or module_label:
                return ModuleAccessRequest(
                    original,
                    original,
                    has_access_prefix=True,
                    error="Módulo de acesso não reconhecido. Nenhum acesso foi concedido.",
                )
            break
        if re.search(r"[^\w\s\u0300-\u036f,:;.]", tail[consumed : tokens[next_index - 1][2]]):
            return ModuleAccessRequest(
                original,
                original,
                has_access_prefix=True,
                error="Use os nomes dos módulos diretamente após acesse, sem citações.",
            )
        requested.add(source)
        end = next_index
        consumed = tokens[end - 1][2]
    command = tail[consumed:].lstrip(" \t,:;.!\n")
    command = re.sub(r"^e\s+", "", command, count=1, flags=re.I)
    if task and command:
        command = "TAREFA: " + command
    return ModuleAccessRequest(original, command, frozenset(requested), True)


def required_modules(
    text: str,
    *,
    has_attachment: bool = False,
    source_modules: Iterable[str] = (),
    workspace: str = "business",
) -> frozenset[str]:
    """Checagem conservadora inicial; casos duvidosos passam pela ferramenta depois."""
    words = normalize_text(_QUOTED.sub(" ", strip_task_prefix(text)))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    intent = classify_intent(text, has_attachment=has_attachment)
    if intent.quick_key:
        return frozenset()
    if workspace == "education":
        required: set[str] = set()
        if re.search(r"\b(?:alun[oa]s?|estudantes?|educand[oa]s?)\b", words):
            required.add("education_students")
        for module, pattern in {
            "education_cases": r"\b(?:casos? escolares?|barreiras?|potencialidades?|apoios?)\b",
            "education_plans": r"\b(?:pei|paee|pdi|planos? pedagogicos?|objetivos pedagogicos?)\b",
            "education_sessions": r"\b(?:atendimentos?|sessoes?|intervencoes?)\b",
            "education_attendance": r"\b(?:frequencia|presencas?|faltas?)\b",
            "education_reports": r"\b(?:relatorios? escolares?|evolucao pedagogica)\b",
            "education_documents": r"\b(?:documentos? escolares?|arquivos? escolares?)\b",
        }.items():
            if re.search(pattern, words):
                required.add(module)
        return frozenset(required)
    # Resumir um PDF enviado pelo proprio usuario NAO e consultar os dados
    # internos de estoque/empresa apenas porque a pergunta menciona esse tema.
    # O arquivo foi autorizado na borda como attached_paths e as ferramentas
    # continuam exigindo a liberacao explicita dos modulos empresariais.
    # Nao aplicar essa excecao quando o texto solicita TAMBEM dados reais de
    # algum modulo (p.ex. "consulte meu estoque" ou "compare com estoque atual").
    attached_summary = bool(
        has_attachment
        and re.search(r"\b(?:resuma|resumir|resumo|analise|analisar|leia|ler|sintetize)\b", words)
        and re.search(r"\b(?:pdf|anexo|anexado|anexada|arquivo|documento)\b", words)
        and not re.search(
            r"\b(?:consulte|consultar|liste|listar|busque|buscar|registre|registar|"
            r"cadastre|cadastrar|baixa|entrada|movimente|compare com)\b.*"
            r"\b(?:estoque|inventario|clientes|agenda|financeiro|fornecedores)\b"
            r"|\b(?:meu|minha|nosso|nossa|meus|nossos)\s+(?:\w+\s+)?"
            r"(?:estoque|inventario|clientes|agenda|financeiro)\b"
            r"|\b(?:estoque|inventario)\s+(?:atual|cadastrado|da empresa|do sistema)\b",
            words,
        )
    )
    if attached_summary:
        return frozenset()
    required: set[str] = set()
    if is_local_project_fact(words) and not has_attachment and "knowledge" not in source_modules:
        required.add(MODULE_MEMORY)
    clauses = re.split(r"\b(?:e|depois|tambem) (?=" + _ACTION.removeprefix(r"\b") + ")", words)
    for clause in clauses:
        # As consultas de listagem têm uma gramática conservadora própria. Ela
        # também é usada aqui para negar rapidamente uma leitura sem `acesse`,
        # evitando carregar o modelo só para descobrir que falta permissão.
        from core.direct_actions import (
            inventory_list_with_movements,
            module_list_action,
            student_report_arguments,
        )

        listed = module_list_action(clause)
        if listed is not None:
            required.add(listed[2])
        if inventory_list_with_movements(clause):
            required.add(MODULE_INVENTORY)
        if not has_attachment and student_report_arguments(clause) is not None:
            required.add(MODULE_KNOWLEDGE)
        action = bool(re.search(_ACTION, clause))
        owned_source = bool(
            re.search(
                rf"\b{_POSSESSIVE} (?:\w+ )?(?:estoque|inventario|clientes?|"
                r"fornecedores?|documentos?|arquivos?|memorias?|agenda|compromissos?|"
                r"relatorios?|catalogo|orcamentos?|prazos?|processos|contas)\b",
                clause,
            )
        )
        if re.search(_PUBLIC, clause) and not owned_source:
            continue
        if re.match(_CONCEPTUAL, clause) and not action and not owned_source:
            continue
        if re.match(_CONCEPTUAL, clause) and not owned_source:
            # Infinitivos em explicações ("como gerar...") não acessam dado local.
            continue
        for source, pattern in _SOURCES.items():
            if re.search(pattern, clause) and (action or owned_source):
                required.add(source)
        if (
            re.search(
                r"\b(?:quem sou eu|o que voce sabe sobre mim|conversas anteriores|"
                r"ja conversamos|minhas memorias|memorias locais|memorize|lembre que|"
                r"salve na memoria|guarde na memoria)\b",
                clause,
            )
            or re.search(r"\bmemorias?\b", clause)
            and (action or owned_source)
        ):
            required.add(MODULE_MEMORY)
        local_docs = bool(
            re.search(
                r"\b(?:base de documentos|base de conhecimento|documentos indexados|"
                r"documentos cadastrados|meus documentos|meus arquivos)\b",
                clause,
            )
        )
        doc_action = bool(
            re.search(
                r"\b(?:consulte|liste|busque|procure|leia|preencha|edite|"
                r"resuma|analise|indexe|indexar|remova|exclua)\b",
                clause,
            )
        )
        if local_docs or (
            doc_action
            and re.search(r"\b(?:documentos?|arquivos?)\b", clause)
            and not has_attachment
        ):
            required.add(MODULE_KNOWLEDGE)
        if re.search(r"\b(?:indexe|indexar)\b", clause):
            required.add(MODULE_KNOWLEDGE)
        # Gerar um relatório novo é saída, não leitura da lista de relatórios.
        if (
            re.search(r"\brelatorios?\b", clause)
            and not re.search(r"\b(?:gere|gerar|crie|criar|faca|produza)\b", clause)
            and (action or owned_source)
        ):
            required.add(MODULE_REPORTS)
    return frozenset(required)


def decide_module_access(
    request: ModuleAccessRequest,
    *,
    permitted_modules: Iterable[str],
    scope: str,
    attached_paths: Iterable[str] = (),
) -> ModuleAccessDecision:
    """Cruza a intenção do usuário com as permissões da conta e da config."""
    permitted = frozenset(permitted_modules) & ALL_ACCESS_NAMES.keys()
    if not str(scope).strip():
        request = ModuleAccessRequest(
            request.original_text,
            request.command,
            error="Abra uma conversa antes de liberar módulos.",
        )
    unavailable = request.requested_modules - permitted
    granted = request.requested_modules & permitted if not (request.error or unavailable) else set()
    paths = frozenset(attached_paths) if not request.error else frozenset()
    required = required_modules(
        request.command,
        has_attachment=bool(paths),
        source_modules=granted,
        workspace="education"
        if any(module.startswith("education_") for module in permitted)
        else "business",
    )
    grant = ModuleAccessGrant(scope, frozenset(granted), paths)
    return ModuleAccessDecision(
        request, grant, required, required - grant.modules, unavailable, frozenset(permitted)
    )
