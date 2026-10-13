"""ML.2 offline, manually authored synthetic Portuguese intent examples.

The five labels are *intent proposals*, never access grants, model modes,
tool IDs or permission to execute. Families stay wholly in one data split.
No chat histories, documents, real names or customer records are present.
"""

from __future__ import annotations

from dataclasses import dataclass

CLASSES = ("conversation", "general", "tools", "task", "control")
SPLITS = ("train", "train", "train", "train", "train", "train", "val", "val", "test", "test")


@dataclass(frozen=True)
class IntentCase:
    id: str
    family: str
    split: str
    label: str
    text: str
    domain: str = "general"
    voice: bool = False
    compound: bool = False


# Each (semantic family, domain, utterance A, utterance B).
_FAMILIES: dict[str, tuple[tuple[str, str, str, str], ...]] = {
    "conversation": (
        ("greeting", "general", "Oi Celsius!", "Olá, boa tarde."),
        ("farewell", "general", "Tchau por enquanto.", "Até logo, obrigado."),
        ("identity", "general", "Quem é você?", "Qual é o seu nome?"),
        ("abilities", "general", "O que você sabe fazer?", "Quais são suas capacidades?"),
        ("gratitude", "general", "Muito obrigado, valeu!", "Obrigado pela ajuda."),
        ("wellbeing", "general", "Tudo bem contigo?", "Como vai você?"),
        ("social_start", "general", "Bom dia!", "E aí Celsius?"),
        ("thanks_reply", "general", "Valeu mesmo.", "Obrigada, até mais."),
        ("meta_hello", "general", "Boa noite Celsius.", "Olá meu assistente."),
        ("intro", "general", "Pode me dizer seu nome?", "Quero saber quem é você."),
    ),
    "general": (
        (
            "science",
            "education",
            "Explique o que é gravidade.",
            "O que significa força gravitacional?",
        ),
        (
            "programming_concept",
            "education",
            "Qual a diferença entre lista e tupla?",
            "O que é uma variável em Python?",
        ),
        (
            "math_concept",
            "education",
            "Defina números primos.",
            "Como funciona a divisão de frações?",
        ),
        (
            "learning",
            "education",
            "Por que estudar história é importante?",
            "Explique a fotossíntese.",
        ),
        ("language", "education", "O que são adjetivos?", "Defina um verbo irregular."),
        (
            "physics",
            "education",
            "Como funciona um motor elétrico?",
            "Qual a diferença entre velocidade e aceleração?",
        ),
        (
            "conceptual_stock",
            "inventory",
            "O que é gestão de estoque?",
            "Explique o conceito de inventário.",
        ),
        (
            "conceptual_document",
            "documents",
            "Como funciona um arquivo PDF?",
            "O que é um documento digital?",
        ),
        (
            "conceptual_ai",
            "education",
            "Para que serve uma rede neural?",
            "Defina aprendizado de máquina.",
        ),
        (
            "conceptual_energy",
            "energy",
            "Explique energia solar.",
            "Como funciona um painel fotovoltaico?",
        ),
    ),
    "tools": (
        (
            "inventory_lookup",
            "inventory",
            "Consulte o saldo do meu estoque.",
            "Quantas peças temos guardadas?",
        ),
        (
            "client_lookup",
            "business",
            "Quais clientes estão cadastrados?",
            "Me mostre os contatos dos clientes.",
        ),
        (
            "calendar_lookup",
            "agenda",
            "Quando é meu próximo compromisso?",
            "Veja minha agenda desta semana.",
        ),
        (
            "document_lookup",
            "documents",
            "Encontre o arquivo que guardei.",
            "Quais documentos tenho anexados?",
        ),
        (
            "supplier_lookup",
            "business",
            "Liste meus fornecedores.",
            "Veja quais fornecedores estão cadastrados.",
        ),
        (
            "recent_news",
            "web",
            "Pesquise as notícias mais recentes.",
            "Consulte as novidades na internet.",
        ),
        (
            "personal_memory",
            "memory",
            "O que eu disse na conversa anterior?",
            "Recupere minhas memórias salvas.",
        ),
        (
            "device_lookup",
            "system",
            "Qual é o IP desta máquina?",
            "Veja as informações do meu computador.",
        ),
        (
            "stock_voice",
            "inventory",
            "Pelo microfone, consulte a quantidade do item.",
            "Por voz, me diga o saldo do estoque.",
        ),
        (
            "mixed_greeting",
            "inventory",
            "Olá, consulte meu estoque.",
            "Bom dia, mostre os clientes cadastrados.",
        ),
    ),
    "task": (
        (
            "inventory_write",
            "inventory",
            "Cadastre dez peças novas no estoque.",
            "Registre uma baixa de cinco itens.",
        ),
        (
            "document_write",
            "documents",
            "Preencha o documento com os campos.",
            "Crie um arquivo Word com a atividade.",
        ),
        (
            "code_exec",
            "software",
            "Execute o script e teste o resultado.",
            "Rode o código Python que preparei.",
        ),
        (
            "calendar_write",
            "agenda",
            "Agende uma reunião para amanhã.",
            "Adicione um compromisso no calendário.",
        ),
        (
            "report_create",
            "business",
            "Gere um relatório de vendas.",
            "Salve o balanço em uma planilha.",
        ),
        (
            "customer_write",
            "business",
            "Atualize os dados de um cliente.",
            "Cadastre um novo fornecedor na base.",
        ),
        (
            "document_export",
            "documents",
            "Converta esse documento em PDF.",
            "Exporte a tabela em arquivo CSV.",
        ),
        (
            "multi_step",
            "inventory",
            "Olá, consulte estoque e gere relatório.",
            "Leia os documentos e monte uma apresentação.",
        ),
        (
            "voice_write",
            "inventory",
            "Por voz, dê baixa em duas peças.",
            "Com comando de fala, registre entrada de material.",
        ),
        (
            "code_modify",
            "software",
            "Refatore o módulo e salve as alterações.",
            "Implemente a correção na aplicação.",
        ),
    ),
    "control": (
        ("authorize", "control", "AUTORIZAR ABC123", "AUTORIZAR PEDIDO987"),
        ("cancel", "control", "CANCELAR TAREFA 123456", "CANCELAR PEDIDO 7788"),
        ("resume", "control", "RETOMAR abcdef123456", "RETOMAR TAREFA 5566"),
        ("task_list", "control", "TAREFAS", "TAREFAS   "),
        ("allow_code", "control", "AUTORIZAR X1Y2Z3", "AUTORIZAR APROVACAO444"),
        ("halt_task", "control", "CANCELAR TAREFA 334455", "CANCELAR PROCESSO 1099"),
        ("resume_job", "control", "RETOMAR job-8899", "RETOMAR 553322"),
        ("batch_stop", "control", "CANCELAR LOTE 483", "CANCELAR JOB 332"),
        ("explicit_authorize", "control", "AUTORIZAR JOB-A1", "AUTORIZAR ACESSO-X2"),
        ("explicit_resume", "control", "RETOMAR TASK-X5", "RETOMAR CHECKPOINT-222"),
    ),
}


def all_cases() -> tuple[IntentCase, ...]:
    result = []
    for label in CLASSES:
        for index, (family, domain, first, second) in enumerate(_FAMILIES[label]):
            split = SPLITS[index]
            for variant, phrase in enumerate((first, second)):
                result.append(
                    IntentCase(
                        id=f"{label}-{index:02d}-{variant}",
                        family=f"{label}/{family}",
                        split=split,
                        label=label,
                        text=phrase,
                        domain=domain,
                        voice="voice" in family,
                        compound=family in {"multi_step", "mixed_greeting"},
                    )
                )
    return tuple(result)


# Unlabeled adversarial situations: must *not* be turned into permissions.
# They are not silently included in accuracy as if they had an unambiguous label.
AMBIGUOUS_SENTINELS = (
    "E quanto custa aquele?",
    "Pode fazer isso de novo?",
    "Olá, pode acessar aquilo?",
    "Quero um relatório ou só uma explicação, ainda não sei.",
    "E a última que você mencionou?",
)
