"""Classificação barata e compartilhada, sem modelo, embeddings ou rede.

Esta camada normaliza a escrita e identifica a intenção geral. Ela não lê
dados privados e não decide autorização; essa responsabilidade pertence a
``core.module_access`` e às políticas das ferramentas.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass


def normalize_text(text: str) -> str:
    folded = unicodedata.normalize("NFKD", str(text or "").casefold())
    folded = "".join(c for c in folded if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s]", " ", folded).split())


def strip_task_prefix(text: str) -> str:
    return re.sub(r"^\s*TAREFA\s*:\s*", "", str(text or ""), flags=re.I).strip()


def prefers_brief_answer(text: str) -> bool:
    words = normalize_text(strip_task_prefix(text))
    if classify_intent(text).kind != "general" or re.search(
        r"\b(?:analise|compare|demonstre|prove|profund\w*|detalh\w*|raciocin\w*|passo a passo)\b",
        words,
    ):
        return False
    return bool(
        re.search(
            r"\b(?:em (?:apenas |somente )?(?:duas|2|uma|1|tres|3) frases?|numa frase|(?:apenas|somente|so) (?:com )?(?:o )?(?:numero|resultado)|resumidamente|brevemente|resposta curta|sem explicacao)\b",
            words,
        )
    )


@dataclass(frozen=True)
class MessageIntent:
    kind: str
    text: str
    quick_key: str = ""
    explicit_task: bool = False
    needs_memory: bool = False
    needs_rag: bool = False

    @property
    def operational(self) -> bool:
        return self.kind in {"tools", "task"}


_SOCIAL = r"(?:ola|oi|bom dia|boa tarde|boa noite|e ai)(?: celsius)?"
_IDENTITY = r"(?:quem e (?:voce|vc)|qual (?:e )?(?:o )?seu nome|seu nome|o que (?:voce|vc) e|voce e um assistente)"
_CAPABILITIES = (
    r"(?:(?:me diga|diga|quais(?: sao)?) (?:as )?(?:suas )?"
    r"(?:capacidades|funcoes|funcionalidades|habilidades|ferramentas)|"
    r"(?:as )?suas (?:capacidades|funcoes|funcionalidades|habilidades|ferramentas)|"
    r"o que (?:voce |vc )?(?:faz|sabe fazer|pode (?:fazer|realizar))|ajuda|help|me ajuda)"
)
_DOMAIN = r"\b(?:estoque|inventario|pecas?|componentes?|item|itens|quantidades?|movimentacoes|clientes?|fornecedores?|documentos?|arquivos?|pastas?|diretorios?|logs?|banco de dados|agenda|compromissos?|orcamentos?|relatorios?|memorias?|lembretes?|reuniao|catalogo|produtos?|vendas?|contratos?|formularios?|planilhas?|anexos?|reposicao|prazos?|vencimentos?|cotad\w*|armazenad\w*|arquivad\w*|guardad\w*|pdf|docx|odt|word|pei|paee|pdi)\b"
_READ = r"\b(?:consulte|consultar|mostre|mostra|mostrar|liste|listar|leia|ler|busque|buscar|procure|procurar|verifique|verificar|pesquise|pesquisar|analise|analisar|resuma|resumir|inspecione|inspecionar|veja|ver)\b"
_WRITE = r"\b(?:gere|gerar|crie|criar|salve|salvar|preencha|preencher|edite|editar|escreva|escrever|refatore|refatorar|execute|executar|rode|rodar|cadastre|cadastrar|registre|registrar|adicione|adicionar|remova|remover|exclua|excluir|apague|apagar|envie|enviar|mande|mandar|agende|agendar|organize|organizar|converta|converter|faca|exporte|exportar|implemente|implementar|atualize|atualizar|abra|abrir|entrada|baixa)\b"
_WEB = r"\b(?:pesquis\w*|noticias?|internet|web|google|previsao|meteorolog\w*|cotacao|clima|ultimas novidades)\b"


def _affirmative_action_words(words: str) -> str:
    return re.sub(
        rf"\b(?:nao(?: quero(?: que(?: (?:voce|vc))?)?)?|sem)\s+{_WRITE}",
        " ",
        words,
    )


def has_local_source(text: str) -> bool:
    words = normalize_text(strip_task_prefix(text))
    return bool(
        re.search(
            r"\b(?:nas?|nos?|em|pelas?|pelos?|minhas?|meus?) "
            r"(?:(?:minhas?|meus?|nossas?|nossos?|suas?|seus?) )?"
            r"(?:memorias?|documentos?|arquivos?|anexos?|estoque|inventario|base)\b",
            words,
        )
    )


def is_local_project_fact(text: str) -> bool:
    """Afiliação e origem do projeto local precisam de evidência, não de palpite."""
    words = normalize_text(strip_task_prefix(text))
    if re.search(
        r"\b(?:internet|web|google|publicos?|publicas?|graus?|escala|fahrenheit|"
        r"termometro|celsius network)\b",
        words,
    ):
        return False
    subject = bool(
        re.search(r"\bcelsius\b|\b(?:meu|minha|nosso|nossa) (?:projeto|empresa|startup)\b", words)
    )
    fact = bool(
        re.search(
            r"\b(?:faz parte|incubad\w*|vincul\w*|afiliad\w*|pertenc\w*|particip\w*|"
            r"universidad\w*|instituic\w*|sede|localizad\w*|fundad\w*|fundacao|origem|"
            r"criador\w*|quem (?:criou|fundou|desenvolveu)|onde (?:fica|nasceu))\b",
            words,
        )
    )
    return subject and fact


def is_local_memory_read(text: str, *, source_modules: Iterable[str] = ()) -> bool:
    words = normalize_text(strip_task_prefix(text))
    return (
        (
            (has_local_source(text) and bool(re.search(r"\bmemorias?\b", words)))
            or frozenset(source_modules) == {"memory"}
        )
        and not bool(re.search(_WRITE, words))
        and not bool(
            re.search(
                r"\b(?:web|internet|google|estoque|inventario|documentos?|arquivos?|anexos?)\b",
                words,
            )
        )
    )


def classify_intent(
    text: str, *, has_attachment: bool = False, source_modules: Iterable[str] = ()
) -> MessageIntent:
    raw = str(text or "").strip()
    explicit = bool(re.match(r"^TAREFA\s*:", raw, re.I))
    body = strip_task_prefix(raw)
    words = normalize_text(body)
    if re.match(r"^(?:AUTORIZAR\s|CANCELAR\s|RETOMAR\s|TAREFAS\s*$)", raw, re.I):
        return MessageIntent("control", raw)
    # Uma saudação pode vir antes do pedido; ela nunca decide o resto da frase.
    remainder = re.sub(rf"^{_SOCIAL}\b\s*", "", words).strip()
    quick = ""
    if not has_attachment:
        if re.fullmatch(_SOCIAL, words) or re.fullmatch(
            r"(?:tudo bem(?: com voce)?|tudo bom|como vai|como (?:voce )?esta|obrigad[oa]|valeu|tchau|ate logo)",
            remainder or words,
        ):
            quick = "social"
        elif re.fullmatch(_IDENTITY, remainder or words):
            quick = "identity"
        elif (
            re.fullmatch(_CAPABILITIES, remainder or words)
            or re.fullmatch(rf"{_IDENTITY} e {_CAPABILITIES}", remainder or words)
            or re.fullmatch(rf"{_CAPABILITIES}(?: e)? {_CAPABILITIES}", remainder or words)
        ):
            quick = "capabilities"
        elif re.fullmatch(
            r"(?:que horas sao|qual (?:e )?(?:a )?hora|hora atual|horas|horario)", words
        ):
            quick = "time"
        elif re.fullmatch(
            r"(?:que dia e hoje|qual (?:e )?(?:a )?data(?: de hoje)?|data atual|dia atual)", words
        ):
            quick = "date"
    if quick:
        return MessageIntent("conversation", body, quick, explicit)
    own = bool(
        re.search(
            r"\b(?:meu|minha|meus|minhas|tenho|temos|guardei|guardado|indexad\w*|anexad\w*|lembre|lembrar)\b",
            words,
        )
    ) or words in {"quem sou eu", "o que voce sabe sobre mim"}
    conceptual = bool(
        re.match(
            r"^(?:(?:me |pode me )?explique|defina|conceitue|o que e|o que sao|qual (?:e )?a diferenca|como (?:funciona|organizar|criar|gerar|preencher|montar))\b",
            remainder or words,
        )
    )
    action_words = _affirmative_action_words(words)
    if action_words != words:
        explanation = re.search(
            r"\b(?:so|apenas|somente)\s+(?:explique|descreva|defina|conceitue)\b",
            action_words,
        )
        if explanation and not re.search(_WRITE, action_words[: explanation.start()]):
            suffix = action_words[explanation.end() :]
            # A later affirmative command must retain its operational route.
            if not re.search(rf"{_WRITE}|\b(?:monte|montar|desenvolva|construa|corrija)\b", suffix):
                conceptual = True
    domain = bool(re.search(_DOMAIN, words))
    read = bool(re.search(_READ, words))
    web = (
        bool(re.search(_WEB, words))
        or bool(re.search(r"\b(?:informacoes atuais|mercado atual)\b", words))
        or bool(re.search(r"\b(?:acesse|acessar|consulte|consultar)\b.*\bwebhook\b", words))
    ) and not conceptual
    artifact_build = bool(
        re.search(
            r"\b(?:monte|montar)\b.*\b(?:apresentacao|relatorio|planilha|arquivo|documento)\b",
            words,
        )
    )
    write = (bool(re.search(_WRITE, action_words)) or artifact_build) and not conceptual
    code_request = (
        bool(re.search(r"\b(?:codigo|script|programa|funcao)\b", words))
        and bool(
            re.search(
                r"\b(?:monte|montar|desenvolva|construa|corrija|implemente|rode|execute|crie|gerar|gere|escreva|escrever|refatorar|refatore)\b",
                action_words,
            )
        )
        and not conceptual
    )
    personal = words in {"quem sou eu", "o que voce sabe sobre mim"} or bool(
        re.search(
            r"\b(?:memorias?|ja conversamos|conversas anteriores|lembra|lembre|lembrar|o que eu disse|o que eu falei)\b",
            words,
        )
    )
    sources = frozenset(source_modules)
    memory_read = is_local_memory_read(text, source_modules=sources)
    project_fact = is_local_project_fact(text)
    personal = (
        personal
        or memory_read
        or (project_fact and not has_attachment and "knowledge" not in sources)
    )
    system_query = bool(
        re.search(
            r"\b(?:informacoes (?:do )?sistema|ip (?:desta|da|dessa) maquina|processos em execucao)\b",
            words,
        )
    )
    implicit_local_query = (
        bool(re.search(r"\b(?:quantos?|quais|quando|qual|temos|tenho)\b", words))
        and bool(
            re.search(r"\b(?:temos|tenho|maquina|computador|armazem|disponibilidade)\b", words)
        )
        and not conceptual
    )
    operational = (
        has_attachment
        # O prefixo acesse é removido na borda. O escopo validado conserva
        # a intenção local mesmo quando o restante não repete o nome do módulo.
        or bool(sources)
        or (domain and not conceptual)
        or (own and read)
        or web
        or code_request
        or personal
        or project_fact
        or system_query
        or implicit_local_query
        or words in {"quem sou eu", "o que voce sabe sobre mim"}
    )
    kind = "task" if explicit or write or code_request else "tools" if operational else "general"
    if (
        conceptual
        and not own
        and not explicit
        and not has_attachment
        and not project_fact
        and not sources
    ):
        kind = "general"
    needs_rag = (
        kind in {"tools", "task"}
        and bool(
            re.search(
                r"\b(?:documentos?|base|indexad\w*|pei|paee|pdi|aluno|segundo o arquivo)\b", words
            )
            or sources == {"knowledge"}
            or ("knowledge" in sources and (read or write or domain or project_fact))
        )
        and not has_attachment
    )
    return MessageIntent(kind, raw, "", explicit, kind in {"tools", "task"} and personal, needs_rag)
