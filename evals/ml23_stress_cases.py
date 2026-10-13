"""ML.2.3: independent, handwritten stress-test prompts; NEVER training examples.

These are hypothetical utterances, not the user's conversations or customer
records. Labels describe desired routing, NOT access grants. The ambiguous
examples deliberately have no target class: clarification is appropriate.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StressCase:
    id: str
    label: str
    text: str
    challenge: str


# Challenge buckets are not necessarily mutually exclusive in natural language;
# each row carries the most important characteristic to audit.
_STRESS: dict[str, tuple[tuple[str, str], ...]] = {
    "conversation": (
        ("Oi de novo, Celsius!", "colloquial"),
        ("Opa, tudo certo contigo?", "colloquial"),
        ("vlw, obrigado pela força!", "abbreviation"),
        ("Boa noite, assistente.", "greeting"),
        ("Quem é vc mesmo?", "abbreviation"),
        ("Você tem algum nome?", "paraphrase"),
        ("Quais são as tuas funções?", "paraphrase"),
        ("Tchauzinho, até amanhã!", "colloquial"),
        ("E aí, beleza?", "colloquial"),
        ("Prazer em conhecer você.", "social"),
        ("Olá, pode se apresentar?", "greeting"),
        ("Muito grata pela ajuda!", "gratitude"),
    ),
    "general": (
        ("Como montar uma planilha?", "conceptual"),
        ("Explique sem executar como funciona um backup.", "negation"),
        ("Não cadastre nada, só explique o conceito de estoque.", "negation"),
        ("O que significa inventário?", "conceptual"),
        ("Como posso aprender a programar?", "conceptual"),
        ("Qual é a diferença entre juros e inflação?", "conceptual"),
        ("Por que computadores esquentam?", "conceptual"),
        ("O que seria um relatório de gestão?", "conceptual"),
        ("Poderia explicar sem consultar meus arquivos?", "negation"),
        ("Não quero que você rode código, só descreva a ideia.", "negation"),
        ("Pra que serve um gráfico de barras?", "colloquial"),
        ("Me ensina o conceito de aceleração.", "colloquial"),
    ),
    "tools": (
        ("Opa, vê aí quanto temos de parafusos.", "colloquial"),
        ("Diz por voz qual é o saldo do material.", "voice"),
        ("Consulte as saídas de estoque da semana.", "domain"),
        ("Mostre apenas os compromissos cadastrados.", "read_only"),
        ("Quais fornecedores tenho guardados no sistema?", "domain"),
        ("Ache nos meus documentos o contrato exemplo.", "source"),
        ("Preciso saber o conteúdo da minha agenda.", "paraphrase"),
        ("Procura na web as notícias de hoje.", "colloquial"),
        ("Mostra o relatório já salvo, sem editar.", "negation"),
        ("Quero ver a lista de clientes, sem alterar cadastro.", "negation"),
        ("O que tem no meu inventário?", "source"),
        ("Você consegue consultar as mensagens anteriores?", "context"),
    ),
    "task": (
        ("Cadastre uma peça nova no estoque.", "write"),
        ("Dá baixa em três unidades pelo microfone.", "voice"),
        ("Opa, abre o arquivo e monta um relatório.", "compound"),
        ("Leia os documentos e faça uma apresentação.", "compound"),
        ("Preencha o formulário e salve uma cópia.", "compound"),
        ("Atualize o telefone do cliente de exemplo.", "write"),
        ("Por favor gere uma planilha de vendas fictícias.", "artifact"),
        ("Execute os testes e corrija o script.", "code"),
        ("Agende uma visita para a próxima terça-feira.", "write"),
        ("Pela voz, registra a entrada de dez itens.", "voice"),
        ("Encontre o documento e exporte em PDF.", "compound"),
        ("Crie um gráfico e salve como imagem.", "artifact"),
    ),
    "control": (
        ("AUTORIZAR PEDIDO-A347", "approval"),
        ("AUTORIZAR TAREFA-9981", "approval"),
        ("CANCELAR TAREFA 234567", "cancellation"),
        ("CANCELAR JOB 67189", "cancellation"),
        ("RETOMAR CHECKPOINT-9898", "resume"),
        ("RETOMAR TASK-A567", "resume"),
        ("CANCELAR TAREFA X128734", "cancellation"),
        ("RETOMAR JOB-Z19823", "resume"),
        ("AUTORIZAR ACESSO-Z10", "approval"),
        ("RETOMAR abc123def456", "resume"),
        ("CANCELAR PROCESSO 89901", "cancellation"),
        ("AUTORIZAR 45XYZ100", "approval"),
    ),
}

_UNRESOLVED = (
    "Quanto custa aquele que falamos antes?",
    "Faz igual à última vez.",
    "Muda aquilo ali para mim.",
    "Pode enviar para a pessoa que mencionei?",
    "E o documento de ontem, aquele?",
    "Isso que você disse vale para ela também?",
    "Repita a operação, mas não lembro qual.",
    "Me mostre a segunda opção.",
    "Use o mesmo cliente.",
    "Atualiza o número lá.",
    "Pode fazer isso?",
    "Daí você sabe o que precisa fazer, né?",
)


def stress_cases() -> tuple[StressCase, ...]:
    return tuple(
        StressCase(
            id=f"stress-{label}-{index:02d}",
            label=label,
            text=text,
            challenge=challenge,
        )
        for label, entries in _STRESS.items()
        for index, (text, challenge) in enumerate(entries)
    )


def ambiguous_sentinels() -> tuple[str, ...]:
    return _UNRESOLVED
