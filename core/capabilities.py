"""Relatórios de capacidade com base na config e no catálogo local de ferramentas."""

import re

from core.message_intent import normalize_text, strip_task_prefix


def capabilities_report_format(text: str) -> str | None:
    words = normalize_text(strip_task_prefix(text))
    words = re.sub(r"^(?:ola|oi|bom dia|boa tarde|boa noite)(?: celsius)?\s+", "", words)
    subject = (
        r"(?:(?:as )?(?:suas|tuas) (?:funcionalidades?|funcinalidades?|funcoes|capacidades?|"
        r"habilidades|ferramentas|recursos)|(?:as )?(?:funcionalidades?|capacidades?|ferramentas) "
        r"do celsius|(?:tudo )?(?:o )?que (?:voce|vc|o celsius) "
        r"(?:e capaz de (?:fazer|realizar)|pode (?:fazer|realizar)|faz|sabe fazer))"
    )
    match = re.fullmatch(
        r"(?:por favor )?(?:pode |poderia |quero que (?:voce )?|preciso que (?:voce )?)?"
        r"(?:faca|fazer|gere|gerar|crie|criar|elabore|elaborar|produza|monte) "
        r"(?:pra mim |para mim |me )?(?:um |o )?relatorio (?:completo |detalhado )?"
        r"(?:sobre |das |de |do |com )?"
        + subject
        + r"(?: (?:em |no formato )?(pdf|docx|word))?(?: por favor)?",
        words,
    )
    if not match:
        return None
    return "docx" if match[1] in {"docx", "word"} else "pdf"


def build_capabilities_report(settings) -> str:
    from ai.tools import REGISTRO_FERRAMENTAS
    from core.agent_modes import list_modes

    sections = [
        "# Funcionalidades do Celsius",
        "Relatório baseado no catálogo de ferramentas e nas configurações locais do Celsius.",
        "## Conversação e tarefas",
        "Responde perguntas por meio de um modelo local. Consultas simples sobre identidade "
        "e capacidades têm respostas diretas. Tarefas podem executar ferramentas em etapas, "
        "pedir confirmação, salvar progresso e ser canceladas. Um arquivo só deve ser "
        "entregue depois de sua criação ser verificada.",
        f"Execução de agentes configurada: {'habilitada' if settings.agent.enabled else 'desabilitada'}.",
        "## Recursos configurados",
    ]
    resources = (
        (
            "document_processing",
            "Documentos",
            "Ler documentos, inspecionar formulários e preencher cópias de Word/PDF com dados fornecidos.",
        ),
        (
            "report_generation",
            "Relatórios",
            "Gerar novos arquivos PDF/DOCX e relatórios dos assuntos solicitados.",
        ),
        ("rag", "Base de documentos", "Indexar e consultar documentos locais para obter contexto."),
        ("memory", "Memória", "Guardar e consultar informações registradas localmente."),
        (
            "inventory",
            "Estoque",
            "Consultar itens e movimentações; registrar entradas e saídas com as permissões exigidas.",
        ),
        (
            "web_search",
            "Pesquisa web",
            "Consultar fontes públicas e notícias; apresentar links obtidos pelas ferramentas.",
        ),
        (
            "web_browser",
            "Navegação",
            "Consultar páginas e solicitar abertura de sites no navegador do computador.",
        ),
        (
            "code_execution",
            "Código",
            "Analisar código e executar Python no ambiente de execução autorizado.",
        ),
        (
            "image_analysis",
            "Imagens",
            "Analisar imagens quando o modelo visual e os recursos necessários estiverem disponíveis.",
        ),
        ("voice_input", "Entrada por voz", "Transcrever áudio com os recursos de voz instalados."),
        ("voice_output", "Saída por voz", "Produzir voz com o serviço configurado."),
        (
            "multi_agent",
            "Trabalho com vários agentes",
            "Combinar agentes selecionados para tarefas que precisem dessa colaboração.",
        ),
    )
    for flag, label, description in resources:
        enabled = getattr(settings.features, flag, False)
        sections.append(f"- {label} — {'habilitado' if enabled else 'desabilitado'}: {description}")
    sections.extend(
        [
            "Habilitado indica a configuração do recurso. A execução depende também das "
            "permissões do modo e dos módulos selecionados. Isso não comprova que todas as "
            "dependências, modelos, conexões ou integrações estejam disponíveis agora.",
            "## Modos de trabalho",
        ]
    )
    for mode in list_modes():
        sections.append(f"- {mode['label']}: {mode['summary']}")
    sections.extend(
        [
            "As ferramentas executáveis dependem do modo escolhido, dos agentes selecionados "
            "e das permissões. Módulos empresariais podem ser desativados ou ocultados na interface.",
            "## Ferramentas registradas",
            "Este catálogo descreve recursos implementados; não executa essas ferramentas. "
            "A presença no catálogo não concede permissão para usá-las em qualquer modo.",
        ]
    )
    sections.extend(
        f"- {tool.nome.replace('_', ' ').capitalize()}" for tool in REGISTRO_FERRAMENTAS
    )
    sections.extend(
        [
            "## Interfaces e integração",
            "Pode receber pedidos pela interface local, web e celular. A integração WhatsApp "
            "depende de pareamento e conexão ativos. Tarefas recebidas por esses canais são "
            "processadas no computador; entregas dependem do canal e da conexão.",
            "## Limites e confirmações",
            "O processamento de documentos, memória, RAG e inferência é local. Pesquisa web "
            "e WhatsApp utilizam rede quando solicitados. Alterações de dados e ações externas "
            "seguem a política de confirmação. O modelo pode errar: respostas precisam se apoiar "
            "nas fontes consultadas e no resultado verificado das ferramentas. Velocidade e "
            "qualidade dependem do modelo, hardware e complexidade do pedido.",
        ]
    )
    return "\n\n".join(sections)
