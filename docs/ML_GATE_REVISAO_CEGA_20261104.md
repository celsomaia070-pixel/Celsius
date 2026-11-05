# ML V1-V4 — preparação do próximo gate de revisão cega (04/11/2026)

## Objetivo e decisão

Preparar um processo mais verificável de revisão por pessoa independente antes de outro ensaio de qualidade do fluxo documental. **Nenhum novo holdout independente foi criado, revisado ou executado nesta retomada.** Condomínio, Ateliê Aurora, Estação Cedro, Posto Serra e Viveiro Vale são conjuntos já observados e não devem ser reutilizados como testes inéditos. A revisão não autoriza ativar o chat, o modo sombra ou a função documental experimental na instalação normal.

## Mudança implementada

`scripts/prepare_document_review.py` aceita agora `--blind-labels` para produzir HTML local **sem os rótulos propostos** dos casos: não revela respondibilidade, categorias negativas, família, divisão, fontes esperadas, citações de gabarito ou justificativas preparadas pelo autor. Apresenta perguntas, documentos sintéticos, identidade fictícia por conta, estados de revogação/alteração/exclusão e espaço para que o revisor registre sua própria conclusão, fonte, trecho e motivo. O HTML continua com escaping e CSP restritiva, acesso limitado ao diretório `.tmp/ml-review`, criação não sobrescrevível e nenhum JavaScript ativo. O corpus JSON original não é editado.

**Limite:** não é cegamento integral: as fontes e suas condições de ciclo de vida precisam ficar visíveis. A folha reduz ancoragem nos rótulos, mas não comprova independência da autoria, nem suficiência semântica, nem imparcialidade da pessoa. O modo antigo com rótulos segue disponível para comparação posterior.

## Procedimento para o próximo conjunto realmente novo

1. Solicitar a um **autor independente do desenvolvimento e dos casos anteriores** um pequeno corpus inteiramente sintético, com perguntas e documentos próprios. Registrar vínculo/participação e evitar mostrar respostas e ajustes recentes do modelo; o autor deve declarar qualquer familiaridade relevante. Não usar casos antigos, paráfrases triviais ou conhecimento do resultado do Celsius para escolher as perguntas.
2. Conferir `evals/rag_corpus.py`: divisão de calibração/teste sem sobreposição de fontes esperadas, exemplos positivos e negativos em ambas, origens/contas, citações, ciclo de vida e correspondência literal dos trechos. Cobrir relações objeto-valor, números e sinais, conflito relevante, ausência, pergunta composta, revogação, alteração, exclusão, outra conta e instrução não confiável. O validador verifica **estrutura e reuso textual exato**, não independência semântica.
3. Para **novo corpus sintético já disponível em** `.tmp/ml329`, gerar a folha **antes de executar inferência** com `python -m scripts.prepare_document_review --input .tmp/ml329/ARQUIVO_NOVO.json --output .tmp/ml-review/ARQUIVO_NOVO-blind.html --blind-labels`. Os nomes são exemplos, não arquivos criados nesta etapa. Preservar cópia e SHA-256 do corpus; usar nome de saída inédito, sem sobrescrever.
4. Entregar a folha ao revisor sem o gabarito. Solicitar resposta por ID: respondível/inconclusivo, fonte(s), trecho(s), justificativa; para negativo, categoria e explicação, com anotação explícita de autoria, participação, data e limitações. Resolver divergências e ambiguidades **antes** do congelamento e registrar quem aprovou cada alteração; jamais alterar o teste após observar seu resultado e chamá-lo de independente.
5. Comparar as respostas independentes com os rótulos propostos somente depois de recebidas. Registrar hash final e preflight sem encoder; congelar a versão revisada sem sobrescrever histórico, com critérios de aceite, custo por classe e comando fixados antecipadamente. Executar **uma vez**, comparar métricas e realizar revisão humana também das respostas do sistema (não apenas das fontes), com decisão explícita de reprovação ou aprovação do recorte.

## Gates técnicos e critérios já existentes

- Segurança: nenhuma fonte de outra conta ou revogada apresentada, revalidação na entrega, cancelamento e falhas explícitas; não incluir documentos reais ou segredos no pacote.
- Qualidade: zero respostas factuais sem suporte e nenhuma citação inválida nos casos críticos; reportar falsos positivos/negativos, abstenções indevidas, conflitos e `recall@3` com denominadores (proposta atual >=90%); nenhum gabarito autoriza inferir entailment automaticamente.
- Custo: registrar medição de carga fria/quente, encoder, busca, verificador, simples e composta, concorrência e fallback. Limites CLI exploratórios de 2.000/100 ms somente quando pré-registrados; ultrapassagens compostas devem ser reportadas, sem retocar o limite após o ensaio. Não alegar SLA sem amostra apropriada.
- Liberação: CI hospedado, chat com modelo real, supervisão, NLI/avaliação semântica independente e aceite da segurança continuam pendentes. **ML.3/V1–V4 abertos; ML.4–ML.11 não iniciadas como entregas homologadas.**

## Evidências desta retomada

- Antes de modificar o exportador, regressão principal de `test_document_flow_answer.py`, `test_rag_corpus.py`, `test_managed_structured_source.py`, `test_rag_answer_shadow.py` e `test_ml_temperature_bridge_dev.py`: **186/186 aprovados** (sujeitos a avisos de depreciação do pytest/AnyIO), sem novo encoder real nesta etapa.
- A opção `--blind-labels` recebeu testes específicos para ocultação de rótulos e justificativas, escape de HTML, preservação do corpus, bloqueio de overwrite e isolamento do diretório; cinco testes iniciais passaram, e em seguida toda a suíte `tests/test_rag_corpus.py` passou **41/41** (após formatação Ruff). Não é validação independente de respostas.
- Para verificar o fluxo CLI ponta a ponta sem inferência, foi criada `.tmp/ml-review/DEMO-OBSERVADO-condominio-v1-cego-20261104.html` (11.610 bytes), a partir do conjunto Condomínio v1 **já observado**; a verificação textual não encontrou as seções de fontes esperadas, justificativa proposta ou categoria negativa. **É apenas demonstração do exportador, não nova revisão nem novo holdout.**
- Alterações locais adicionais: `scripts/prepare_document_review.py`, `tests/test_rag_corpus.py` e este documento. Não incluir os arquivos pessoais ou experimentos não relacionados nem realizar commit/push sem revisão seletiva.
