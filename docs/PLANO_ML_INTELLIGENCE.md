# Celsius ML Intelligence — plano complementar e retomável

**05/11/2026 — início de ML.4.1, somente replay offline:** implementado `scripts/benchmark_ml41_decision_shadow.py`, que mede propostas de ferramenta a partir do classificador determinístico e da seleção lexical atual, usando 115 casos sintéticos preexistentes, sem executar ferramentas, conceder autorização, carregar encoder ou alterar respostas. Observado **52/104 casos positivos com ferramenta esperada (50%) e 0/11 falsos positivos em casos sem ferramenta**; o resultado é insuficiente para ativação e o corpus está observado. **160/160 testes ML.2–ML.4 aprovados** (inclui 16 novos), Ruff aprovado. [Relatório e limites](ML41_DECISAO_SOMBRA_REPLAY_20261105.md). ML.4.1 continua parcial e ML.4.2/4.3 bloqueadas para efeito real até gates independentes de qualidade, segurança e política.

**05/11/2026 — integridade do snapshot no pré-teste:** o pré-teste documental agora recusa resultados se o corpus mudar entre a checagem do pacote e a análise de sobreposição, comparando SHA-256 de ambas as etapas. O defeito foi reproduzido antes da correção e **65/65 testes dirigidos e 254/254 na regressão ampliada passaram** após (execuções sobrepostas); Ruff aprovado. Ver [ML_CORRECAO_SNAPSHOT_PREFLIGHT_20261105.md](ML_CORRECAO_SNAPSHOT_PREFLIGHT_20261105.md). Ainda não substitui autenticação de autoria, revisor externo nem execução única de avaliação.

**05/11/2026 — não sobrescrita da folha HTML:** o exportador local de revisão também publicava por `os.replace`; teste com arquivo concorrente reproduziu substituição antes da correção. A publicação exclusiva com `os.link` preserva arquivo concorrente e recusa operação onde hard links não são suportados. **253/253 testes documentais passaram**, Ruff aprovado. [Detalhes e limites](ML_CORRECAO_FOLHA_REVISAO_ATOMICA_20261105.md). Não houve novo corpus independente, inferência, congelamento ou aprovação semântica.

**05/11/2026 — durabilidade e não sobrescrita de recibos:** `scripts/document_review_receipt.py::_write_once` publica arquivo final com hard link exclusivo em lugar de `os.replace`, sem substituir concorrente externo. A corrida foi reproduzida por teste que falhou antes do conserto; limpeza de temporários e falha fechada cobertas. **250/250 testes documentais aprovados**, Ruff aprovado. Detalhes: [ML_CORRECAO_PUBLICACAO_ATOMICA_RECIBO_20261105.md](ML_CORRECAO_PUBLICACAO_ATOMICA_RECIBO_20261105.md). O gate de independência e semântica permanece pendente.

**05/11/2026 — eliminação de falso negativo de segurança no gate humano:** o validador de pareceres deixou de ignorar documentos de outras contas ou indisponíveis quando a decisão revisada é `unanswerable`. Uma regressão falhou antes do ajuste, confirmando o comportamento; **99/99 testes dirigidos e 246/246 na regressão ampliada passaram após a correção (execuções sobrepostas)**. O diagnóstico exige reconciliação, sem tratar a citação em si como prova de erro semântico. Detalhes: [ML_CORRECAO_RECEBIMENTO_NEGATIVO_20261105.md](ML_CORRECAO_RECEBIMENTO_NEGATIVO_20261105.md). Aceite V1–V4 e demais etapas permanecem pendentes.

**05/11/2026 — integridade reforçada e pré-teste sem inferência:** verificação do pacote contra corpus original em `scripts/prepare_document_review_bundle.py` e novo `scripts/preflight_document_review_bundle.py`, com inspeção literal de sobreposição frente a corpora anteriores fornecidos. **91/91 testes dirigidos e 238/238 na regressão ampliada aprovados (execuções sobrepostas)**; Ruff aprovado. Demonstração estática com Ateliê Aurora v1 observado, sem reexecução de inferência ou aprovação de qualidade. Não se trata de conferência de independência humana, suficiência semântica ou autorização de execução. Ver [ML_GATE_PREFLIGHT_REVISAO_20261105.md](ML_GATE_PREFLIGHT_REVISAO_20261105.md).

**Continuação de 05/11/2026 — pacote único de revisão cega:** gerador local `scripts/prepare_document_review_bundle.py` reúne folha HTML sem gabarito, formulário vazio e manifesto SHA-256 sem incluir o corpus original. A criação é não sobrescrevível, com conferência estrutural e de hashes; nenhum parecer humano é simulado ou autenticado. **14/14 testes novos, 82/82 testes dirigidos conjuntos e 229/229 na regressão documental ampliada passaram (execuções sobrepostas); Ruff aprovado.** Ver [ML_GATE_PACOTE_REVISAO_20261105.md](ML_GATE_PACOTE_REVISAO_20261105.md). A entrega de corpus novo, revisão externa, pré-registro, congelamento, execução única e qualidade semântica permanecem pendentes.

**Retomada de 05/11/2026 — consistência do parecer:** implementada uma checagem inerte, somente leitura, que recalcula o recibo a partir do corpus e da revisão e rejeita adulterações ou divergências. **68/68 testes passaram** nas suítes de parecer/corpus e **215/215** na regressão documental ampliada (execuções não aditivas), com Ruff aprovado. Não há novo corpus independente nem validação humana externa; aprovação, congelamento, execução única e ativação seguem bloqueados. Referência: [ML_GATE_INTEGRIDADE_PARECER_20261105.md](ML_GATE_INTEGRIDADE_PARECER_20261105.md).

**Continuação de 04/11/2026 — entrada de pareceres:** adicionados `scripts/document_review_receipt.py` e `tests/test_document_review_receipt.py` para formulário local de revisão externa e recibo de divergências com vínculo por SHA-256 do corpus. **61/61 testes de revisão e corpus passaram.** O software não assina nem autentica identidade, independência ou semântica, não ativa o produto e mantém `quality_gate_approved=false` por construção. Protocolo em [ML_GATE_RECEBIMENTO_PARECER_20261104.md](ML_GATE_RECEBIMENTO_PARECER_20261104.md); avaliação realmente independente e execução única de novo conjunto continuam pendentes.

**Andamento de 04/11/2026 — gate de revisão:** implementação optativa de exportação HTML para revisão com rótulos ocultos, sem alterar o corpus nem executar inferência. Foram aprovados 186 testes documentais e 41 testes do validador/exportador em duas execuções distintas. Ver [protocolo de revisão cega](ML_GATE_REVISAO_CEGA_20261104.md). Não há novo holdout independente, avaliação semântica aprovada nem autorização para produção; ML.3/V1–V4 e etapas posteriores seguem com aceites abertos.

Criado em 13/10/2026; retomada atualizada em 27/10/2026, revisão 17.
Incorporado ao [plano empresarial E0–E9](PLANO_EVOLUCAO_EMPRESARIAL.md).

**Continuação dirigida de 04/11/2026:** corrigido, apenas no caminho experimental extrativo, o caso de câmara fria que informa valor em graus Celsius sem a palavra `temperatura`, e bloqueada a montagem de evidência implícita entre duas citações. **24 testes direcionados** passaram; ensaio com Qwen3-Embedding local em corpus **de desenvolvimento** respondeu 3/3 perguntas positivas e recusou 2/2 negativas em 5 casos. Resultados e limites em [ML_CORRECAO_GRAUS_CELSIUS_DEV_20261104.md](ML_CORRECAO_GRAUS_CELSIUS_DEV_20261104.md). O [Condomínio v1](ML_PROTOCOLO_CONDOMINIO_V1.md) já havia sido executado; indicadores automáticos satisfatórios, mas sem comprovação independente. Os conjuntos de qualidade reprovados não foram reexecutados. **ML.3/V1–V4 continuam sem aceite; ML.4–ML.11 seguem abertas.**

**Retomada adicional de 04/11/2026 (piloto sombra):** o teste de navegador autenticado, sintético, passou; a regressão dirigida passou em 30 casos e mais 3 testes de cancelamento passaram após ajuste. O piloto permanece desativado por padrão, não fornece verificação semântica nem homologação. Resultado/limites em [ML_SOMBRA_REVISAO_20261104.md](ML_SOMBRA_REVISAO_20261104.md). O gate independente V1–V4 continua aberto.

**Retomada de 04/11/2026:** o Ateliê Aurora e a Estação Cedro foram executados
uma vez e reprovaram critérios de qualidade. A Estação Cedro revelou associação
de código a objeto incorreto e mensagens de conflito irrelevantes. As correções
experimentais e 182 testes estão registradas em
[ML_CORRECAO_ESTACAO_CEDRO_DEV_20261104.md](ML_CORRECAO_ESTACAO_CEDRO_DEV_20261104.md).
O candidato [Posto Serra v1](ML_PROTOCOLO_POSTO_SERRA_V1.md) foi revisado e
executado uma vez: o teste teve cobertura, mas a calibração produziu resposta
sem suporte para uma pergunta de localização; o gate global reprovou. O conjunto
foi criado conhecendo falhas anteriores e não constitui holdout de autoria
independente. Detalhes em [ML_REVISAO_POSTO_SERRA_V1.md](ML_REVISAO_POSTO_SERRA_V1.md).
As correções experimentais posteriores à falha de localização e seus limites
estão em [ML_CORRECAO_LOCALIZACAO_DEV_20261104.md](ML_CORRECAO_LOCALIZACAO_DEV_20261104.md).
Uma regressão consolidada de 17 exemplos de desenvolvimento passou nas
contagens de cobertura e abstenção, mas excedeu o orçamento na única pergunta
composta; não é teste independente. Ver
[ML_REGRESSAO_CONSOLIDADA_20261104.md](ML_REGRESSAO_CONSOLIDADA_20261104.md).
O pacote reduzido [Viveiro Vale v1](ML_PROTOCOLO_VIVEIRO_VALE_V1.md) foi
revisado e executado uma vez: duas respostas sem suporte reprovaram o gate.
Sua autoria conhece falhas anteriores; trata-se de avaliação direcionada, não
holdout de autoria independente. As saídas foram revisadas pela Érica e as duas
respostas sem suporte foram confirmadas; ver
[ML_REVISAO_VIVEIRO_VALE_V1.md](ML_REVISAO_VIVEIRO_VALE_V1.md).
As correções experimentais após esse ensaio, ainda limitadas e sem validação
independente, estão em [ML_CORRECAO_ATRIBUTO_DEV_20261104.md](ML_CORRECAO_ATRIBUTO_DEV_20261104.md).
O ensaio de desenvolvimento subsequente identificou uma recusa indevida para
temperatura expressa em graus sem a palavra literal; a qualidade segue aberta.
Qualidade, custo, chat real, CI e segurança continuam abertos; ML.4–ML.11 não
estão concluídas.

**Prioridade executável: [fluxo documental completo V0–V4](ML_PRIORIDADE_FLUXO_DOCUMENTAL.md).**
Primeiro organizar o estado e fechar um domínio pequeno com fontes, citações,
abstenção, segurança e custo avaliados. Congelar novas frentes ML.3.36+ até
o aceite do recorte, com exceção de correções necessárias e diretamente ligadas
a esse fluxo. Os registros e etapas abaixo permanecem como histórico e pendências.
**Estado: ML.3 em avaliação, com cache RAG experimental ML.3.19, controles
de cancelamento/memória ML.3.20 e carga sintética integrada
[ML.3.21](ML321_RAG_INTEGRATED_LOAD.md) aprovada com até 100 mil vetores,
e [ML.3.22](ML322_CONCURRENCY_REAL_ENCODER_GATES.md) com concorrência real
entre processos, RSS amostrado, restauração sintética e Qwen3-Embedding
local. [ML.3.23](ML323_SAME_ACCOUNT_PARITY_GATES.md) confirmou segurança
entre escritor/leitor da mesma conta, mas expôs diferença de backfill no top-5,
resolvida no recorte [ML.3.24](ML324_AUTHORIZED_TOPK.md): seleção de até cinco
trechos autorizados e revalidação antes da entrega. SEM homologação empresarial.
O [piloto ML.3.25](ML325_SEMANTIC_RELEVANCE_PILOT.md) mediu relevância
com embeddings locais reais em documentos e perguntas fictícios; corpus independente,
CI e aceites ponta a ponta pendentes.
[ML.3.26](ML326_ABSTENTION_GATES.md) bloqueou o corte simples de similaridade:
três falsas aceitações em oito perguntas sem fonte.
[ML.3.27](ML327_NEGATION_ROUTING.md) corrigiu negações nas regras de intenção,
com regressão local aprovada; classificador treinado permanece desativado.
[ML.3.28/3.29](ML328_RETRIEVAL_AND_ML329_CORPUS.md) compararam denso/BM25/híbrido:
nenhum aprovou abstenção; contrato executável de corpus disponível, sem
certificar revisão humana ou suficiência semântica.
[ML.3.30](ML330_PASSAGE_EVIDENCE.md) avalia cobertura de todas as passagens
e integridade de citações; [ML.3.31](ML331_LOCAL_SUFFICIENCY_SHADOW.md)
mediu verificação local em modo sombra: oito acertos iniciais com operações
auxiliares no backend, mas repetição com essas operações na CPU atingiu timeout.
Sem ativação no chat ou aprovação de qualidade/desempenho.
[ML.3.32](ML332_VERIFIER_BUDGET_ADVERSARIAL.md) reprovou o candidato 4B:
11/12 controles concluídos, duas recusas indevidas e timeout; três ataques
executados recusados, sem conclusão do quarto.
[ML.3.33](ML333_SELECTIVE_VERIFICATION.md) implementou admissão seletiva,
fallback e bloqueio por orçamento/residência/concorrência, experimental e
desativado no chat; isso não detecta contradição semântica nem autoriza respostas.
[ML.3.34](ML334_STRUCTURED_CONFLICTS.md) detecta divergências/lacunas em
fatos estruturados com âncoras; [ML.3.35](ML335_MANAGED_SOURCE_BRIDGE.md)
conecta a proveniência gerenciada real, com revalidação de conta, permissão
e fonte na entrega. Ambos são experimentais, sem ativação no chat.**
Diagnóstico local e correções incrementais registrados em
[ML0_DIAGNOSTICO_DECISAO.md](ML0_DIAGNOSTICO_DECISAO.md). Ensaios posteriores de
ML.2 usaram treinamento sintético offline; classificação não foi ativada no chat.
O classificador e o cache experimental continuam sem ativação na instalação normal.
A integração posterior de [LLMs locais](ATUALIZACAO_LLMS.md) estabeleceu Qwen3.5 9B
como principal, com Gemma 4 E4B e Qwen3.5 4B disponíveis. Essa entrega não fecha
as etapas ML.0–ML.11. O incremento atual de segurança altera permissões de contas
por migração explícita, sem treinamento nem mudança dos modelos escolhidos.
Controles atuais: [ML.3.19](ML319_ROLLOUT_PREFLIGHT_EXACT_CACHE.md),
[ML.3.20](ML320_CANCELAMENTO_CACHE_RAG.md),
[ML.3.21](ML321_RAG_INTEGRATED_LOAD.md),
[ML.3.22](ML322_CONCURRENCY_REAL_ENCODER_GATES.md) e
[ML.3.23](ML323_SAME_ACCOUNT_PARITY_GATES.md) e
[ML.3.24](ML324_AUTHORIZED_TOPK.md) e
[ML.3.25](ML325_SEMANTIC_RELEVANCE_PILOT.md),
[ML.3.26](ML326_ABSTENTION_GATES.md) e [ML.3.27](ML327_NEGATION_ROUTING.md) e
[ML.3.28/3.29](ML328_RETRIEVAL_AND_ML329_CORPUS.md),
[ML.3.30](ML330_PASSAGE_EVIDENCE.md) e [ML.3.31](ML331_LOCAL_SUFFICIENCY_SHADOW.md) e
[ML.3.32](ML332_VERIFIER_BUDGET_ADVERSARIAL.md) e
[ML.3.33](ML333_SELECTIVE_VERIFICATION.md),
[ML.3.34](ML334_STRUCTURED_CONFLICTS.md) e [ML.3.35](ML335_MANAGED_SOURCE_BRIDGE.md).
O registro geral permanece em [enterprise-progress.md](enterprise-progress.md).

## 1. Objetivo e decisão técnica

Melhorar a compreensão dos pedidos e a escolha de ferramentas, com menor latência,
mantendo processamento local, continuidade de conversa e resultados verificáveis.
A proposta recebida é benéfica, mas deve ampliar a arquitetura existente em vez de
criar outra camada de agentes, modelos e memória em paralelo.

O Celsius já utiliza ML: modelos GGUF, embeddings, busca vetorial e recuperação semântica
de ferramentas/modos. O novo trabalho acrescenta avaliação rigorosa, classificação leve
supervisionada e aprendizado controlado a partir de exemplos revisados. Não significa
treinar um LLM do zero nem atualizar seus pesos durante cada conversa.

O caminho diário pretendido é:

1. Normalizar o pedido e aplicar controles explícitos de acesso, cancelamento e execução.
2. Responder diretamente a saudações, identidade, capacidades e consultas exatas já atendidas.
3. Resolver referências do histórico permitido, sem reabrir módulos privados por inferência.
4. Usar classificação leve apenas quando o caminho determinístico não resolver o pedido.
5. Recuperar candidatos compatíveis; consultar fontes somente após autorização válida.
6. Usar o LLM quando houver necessidade de redação, raciocínio ou planejamento.
7. Executar operações autorizadas e conferir o cumprimento do pedido antes de declarar sucesso.

O benefício esperado é errar menos no encaminhamento e reduzir chamadas desnecessárias.
Esse benefício precisa ser medido: ML adicional também pode aumentar tempo, memória e erros.

## 2. Base existente e pendências preservadas

| Responsabilidade | Componentes a reaproveitar | Etapas relacionadas |
| --- | --- | --- |
| Normalização, intenção e caminhos rápidos | `core/message_intent.py`, `core/turn_routing.py`, `core/direct_actions.py` | E2/E3 |
| Embeddings e recuperação de ferramentas | `core/embeddings.py`, `core/static_embedding_cache.py`, `ai/tool_retrieval.py`, `ai/react.py` | E3/E7 |
| Modos e contexto do modelo | `core/agent_modes.py`, `core/model_router.py`, `core/llama_cpp.py` | E3/E7 |
| Recuperação de documentos | `core/rag.py`, `core/vector_store.py`, processamento e evidências documentais | E5/E7 |
| Acesso, execução e cancelamento | `core/module_access*.py`, `core/module_tool_access.py`, `core/tool_policy.py`, `core/operation_control.py`, `ai/task_runtime.py` | E1/E2/E6 |
| Avaliação e implantação | `evals/`, testes Golden Set, benchmarks E7, CI, pré-auditoria E8 | E0/E7/E8/E9 |

A inspeção desta revisão encontrou a branch em `45d8cb538031d186461cf4b8a23c161cd0a190f4`,
com alterações anteriores no plano e rascunhos E7.7/E8.1 ainda não versionados. Eles devem
ser preservados e avaliados antes de qualquer commit seletivo. O estado remoto não foi
revalidado nesta revisão.

O relatório E7.6 registra inferência CPU/Vulkan exploratória com saídas de comprimentos
diferentes; não serve como comparação de qualidade ou promessa de tempo de resposta.
O rascunho E7.7 registra Qwen3 Embedding real em CPU, com 12 fontes fictícias e 36 consultas
por modo: p95 próximo de 0,5 s, Hit@3 de 100%, mas o híbrido perdeu um primeiro resultado
para o denso. É evidência pequena, não demonstra excelência em documentos longos.
Esses ensaios anteriores não foram reexecutados na elaboração deste plano.

Continuam abertos: recuperação fundamentada de `Biblia.pdf` adiada pelo usuário,
homologação física de WhatsApp/reconexão, VRAM medida, carga real e aceites globais E1–E9.
A trilha ML não fecha essas pendências nem libera produção automaticamente.

### Revisão de segurança de 23/10/2026 — gate anterior à inteligência híbrida

A [revisão dos quatro P0](REVISAO_SEGURANCA_P0_20261023.md) confronta o resumo
OpenCode/DeepSeek com o código e reproduções sintéticas. Reaproveita E1/E2/E5,
ML.6/ML.9 e o plano de plataforma; não cria outra arquitetura de memória ou agentes.

| Ponto | Trilha existente | Estado e próximo aceite |
| --- | --- | --- |
| Credencial mobile e pareamento administrativo | E1/E2; ML.9.3 | **Recorte v1 aplicado em 26/10:** [identidade/revogação durável por dispositivo](ML_IDENTIDADE_DISPOSITIVOS_V1.md), finalidades e conta vinculadas, QR único, refresh atômico, guarda do job e 81 sessões legadas inscritas sem perder a já v1. Homologação física/escala e CI permanecem pendentes. |
| Permissão ausente aceita acesso | E1/E2; ML.9.1/9.3 | **Recorte aplicado em 24/10:** [permissões v1](ML_PERMISSOES_DEFAULT_DENY_V1.md) negam grants ausentes; duas contas legadas convertidas offline com direitos efetivos preservados. Bootstrap local, autorizações legítimas e revogação entre processos cobertos. Não fecha os demais P0 nem todos os canais. |
| Memória de conversa e notificações compartilhadas | E1/E5; ML.6.1/6.2; ML.9.1 | **Recorte v1 aplicado em 24/10:** [memória pessoal e recibos individuais](ML_MEMORIA_NOTIFICACOES_ESCOPO_V1.md), busca e mutações filtradas, quatro registros antigos preservados sem atribuição e revisão administrativa explícita. Isolamento multiempresa universal e aceites globais continuam abertos. |
| Revalidação da ferramenta no efeito | E1/E2/E6; ML.9.3 | Revalidação de modo no executor e confirmação exigida por padrão; consumidores de aprovação já validada mantêm efeito legítimo. Não equivale à homologação de todos os atalhos/canais. |

Fechar esses aceites antes de habilitar provedores externos com dados reais, antes
do piloto multiempresa e antes de coleta/treino com conversas. O endurecimento de
privacidade em ML.6 começa agora por E1/E5; não precisa aguardar treinamento ML.5.
Os modelos locais já implantados permanecem independentes desses novos gates.

## 3. Hardware e limites de engenharia

Referência informada: Ryzen 5 5500, RX 7600 de 8 GB, RAM de 32 GB e SSD de 1 TB.
Tipo de RAM/SSD, versão do Windows, driver, memória livre e espaço livre serão confirmados
em ML.0. A consulta CIM desta revisão ficou indisponível no ambiente restrito; não houve
nova confirmação programática desses dados nem benchmark nesta rodada.

| Recurso | Estratégia inicial | Condição para avançar |
| --- | --- | --- |
| CPU | Regras, consultas SQL e classificador pequeno; embeddings existentes quando necessários | Comparar latência, carga concorrente e memória incremental |
| GPU AMD | Reaproveitar llama.cpp/Vulkan já ensaiado para GGUF; não introduzir outro runtime por padrão | Confirmar backend efetivo, saída equivalente, driver e memória |
| RAM | Um LLM principal; compartilhar encoder existente; carregar recursos opcionais sob demanda | Medir RSS de cada processo e pressão do conjunto; evitar paginação de memória |
| VRAM | Não assumir que os 8 GB estão integralmente disponíveis para o modelo | Medir uso compartilhado com Windows, contexto/KV e outros recursos; indisponível fica `null` |
| SSD | Catálogo e cotas para modelos, caches, datasets e artefatos | Verificar espaço antes de download/treino; sem limpeza automática dos dados do usuário |

Hipóteses iniciais para validação, não limites globais ativados: classificador com até
256 MiB de memória incremental; aplicação em torno de até 12 GiB em uso normal e até
16 GiB em pico, desde que a baseline confirme viabilidade; reservar margem inicial de
1,5–2 GiB de VRAM e cerca de 100 GB livres em disco. Se não forem viáveis, registrar a
causa e rever o perfil antes de trocar modelo, reduzir contexto ou desativar capacidades.

Treinamento deve ocorrer fora do atendimento interativo. Não carregar vários LLMs grandes,
não competir indiscriminadamente pelos 12 threads e não descarregar o encoder a cada turno:
o custo de recarga pode superar a economia. Um controlador futuro deve considerar ociosidade,
pressão de memória e cancelamento, sem interromper operações legítimas silenciosamente.

ROCm/HIP e DirectML ficam como alternativas condicionais. Compatibilidade de HIP, PyTorch,
GPU, Windows e versão de Python deve ser verificada separadamente. A matriz antiga AMD
7.2.1 não lista RX 7600; a matriz atual é versionada e depende do conjunto GPU/OS/framework.
Não interpretar essa ausência histórica como impossibilidade permanente nem como suporte
atual comprovado. Referências oficiais consultadas em 13/10/2026:
[matriz AMD atual](https://rocm.docs.amd.com/en/latest/compatibility/compatibility-matrix.html),
[matriz Windows até 7.2.1](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/compatibility/compatibilityrad/windows/windows_compatibility.html)
e [backends de compilação llama.cpp](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md).

## 4. Ordem de execução e dependências

| Etapa | Entrega central | Dependências | Estado inicial |
| --- | --- | --- | --- |
| ML.0 | Diagnóstico, baseline e plano de estabilização do CI | Estado atual E0–E9 | **Parcial:** [regressão isolada](ML0_ISOLATED_REGRESSION.md) concluída em execução única com 4.652 aprovados, 6 ignorados e 59 desmarcados, sem falhas; 27 testes de módulos omitidos e 173 de caminhos rápidos passaram em recortes separados; CI hospedado, testes reais, homologação física e incidente nativo Qt pendentes |
| ML.1 | Contratos de execução local e orçamento de recursos | ML.0 | **Parcial:** cache de catálogo ML.1.2, [inventário ML.1.1](ML11_INVENTARIO_MODELOS.md) e [registro/validação de atualizações GGUF](ATUALIZACAO_LLMS.md) implementados; governança completa de licenças/revisões, carga/fallback e orçamento ainda pendentes |
| ML.2 | Comparação de classificadores leves de intenção | ML.0/ML.1 | **ML.2.1–2.3 em avaliação offline:** [baseline de 100 frases](ML22_BENCHMARK_INTENCOES.md) e [60 casos adversariais + Qwen3-Embedding real](ML23_STRESS_ENCODER.md). Melhor stress 86,7%, porém 4 erros críticos; **classificador não ativado**; regras de negação corrigidas no recorte ML.3.27 (não corrige o modelo treinado); calibragem, corpus independente maior e autorização continuam como gates |
| ML.3 | Recuperação e seleção semântica avaliadas | ML.0/ML.1; resultados de ML.2 | **Em avaliação:** recortes ML.3.1–3.35 incluem carga sintética de 100 mil vetores, concorrência e contrato de top-k autorizado e piloto de relevância com encoder real; corpus independente, carga prolongada e homologação empresarial pendentes; abstenção por similaridade bloqueada por 3/8 falsas aceitações; cache permanece opt-in/desligado |
| ML.4 | Decisão híbrida e orquestração com confiança | ML.2/ML.3; controles E1/E2 | Pendente |
| ML.5 | Exemplos revisados e treinamento supervisionado | ML.0/ML.4; contrato de dados ML.9 | Pendente |
| ML.6 | Personalização e memória com escopo | ML.4/ML.5; E1/E5 | **Parcial:** privacidade v1 aplicada antes do treinamento; memória pessoal, publicação empresarial explícita e revisão de legados. Personalização aprendida, continuidade e aceite global pendentes |
| ML.7 | Tarefas compostas e conclusão verificada | ML.4; validadores E4/E5/E6 | Pendente |
| ML.8 | Perfis econômico, balanceado e acelerado | Medições transversais desde ML.0 | Pendente |
| ML.9 | Auditoria e fechamento de governança | Controles começam em ML.0; evidências ML.5–ML.8 | **Parcial:** mobile/executor, permissões, memória/recibos e identidade durável de dispositivos v1 aplicados. Isolamento multiempresa, homologação física/escala, CI e aceite global pendentes |
| ML.10 | Integração Web, janela, celular, voz e WhatsApp | Contratos estáveis ML.4/ML.6/ML.7 | Pendente |
| ML.11 | Piloto, instalação e dossiê | Gates do escopo E1–E9 e ML.0–ML.10 | Pendente |

ML.9 é transversal: suas regras de privacidade valem antes de coletar o primeiro exemplo.
ML.8 também começa como medição em ML.0; seu fechamento ocorre após a comparação de alternativas.
Pequenos experimentos de classificação podem anteceder o aprendizado por feedback de usuários,
utilizando exclusivamente exemplos sintéticos revisados. Não dependem de copiar conversas reais.

## 5. Etapas e critérios de aprovação

### ML.0 — diagnóstico e estabilização

**Objetivo:** descobrir onde o encaminhamento falha e quanto custa, antes de adicionar tecnologia.

- **ML.0.1 — estado e inventário:** registrar branch, commits, alterações de outros autores,
  configuração efetiva sem segredos, modelos/cache existentes, backend, Python e hardware.
  Mapear sobreposições com E3/E5/E7/E8 e a distribuição já existente.
- **ML.0.2 — reprodução:** executar os testes citados no plano recebido, Golden Set lexical
  e semântico em processos isolados, regressões de acesso e caminhos rápidos. Separar mocks,
  encoder real, LLM real, falhas de código e indisponibilidade de modelo.
- **ML.0.3 — medições:** tempo de normalização, referência de conversa, classificação,
  recuperação, fila, primeiro conteúdo e resposta completa; frio/quente, cache e memória.
  Não registrar perguntas privadas, documentos ou tokens completos.
- **ML.0.4 — CI:** reproduzir a causa de espaço/dependências; separar jobs mínimos,
  UI/documentos e integração real. `pyproject.toml` continua fonte de verdade; sincronizar
  manifests quando houver mudança. Cada funcionalidade opcional mantém job específico.

**Aceite:** relatório reproduzível com commit/hashes, ambiente, amostra e limitações;
falhas classificadas; caminhos simples sem carregar modelo/encoder/RAG; plano de CI testado
nas versões suportadas. Um job sem encoder não pode declarar recuperação semântica aprovada.

As métricas 45,19%/57,89%/32,69% e 4/15 fornecidas no plano são referências históricas,
não resultados atuais. O run GitHub citado não pôde ser consultado pelo navegador nesta
revisão. Testes reais do Golden Set estão marcados `slow`/`real_model`; uma suíte que os
exclui não fecha ML.0. Não baixar modelo ou alterar o serviço ativo para esconder falha.

**Atualização de execução (13/10/2026):** CI histórico consultado pela API; hardware
confirmado; 115 casos avaliados com encoder real, 17 testes Golden Set/configuração
aprovados. Acerto de capacidade híbrido 89/104, contra 52/104 lexical; custo frio
de seleção próximo de 110 s e p95 exploratório após primeiro pedido de 2,82 s.
Detalhes, denominadores, falhas da suíte ampliada e correções estão no relatório ML.0.
Essa medição de decisão não comprova sucesso de tarefas nem velocidade do LLM/canais.

**Continuação serial (13/10/2026):** 68,92 s do primeiro encaminhamento foram
catalogação estática. Cache público, versionado e limitado foi integrado à fábrica
existente: primeiro pedido após carregar o encoder passou de 67,53 s na construção
para 0,85 s em novo processo com cache; 13 chamadas estáticas passaram a zero.
Todos os 115 casos mantiveram intenção/candidatos/ordem/modo. Query não melhorou:
p95 observado de 860,5 para 1.024,8 ms. Encoder ainda leva ~21 s para carregar.
GGUF instalado medido com três amostras serializadas CPU/Vulkan: saídas de mesmo
comprimento nativo, ~6,5 versus ~47 tokens/s nas repetições, porém primeiro conteúdo
de pedido novo após carga acima de 3 s nos dois perfis. Não são SLA ou aceite
de tarefas empresariais. RSS medido; pico de VRAM segue indisponível.

Fixar também as definições dos indicadores: o harness atual considera acerto quando ao menos
uma ferramenta capaz chega ao pedido. Registrar esse indicador como acerto de capacidade;
não confundi-lo com recall multilabel de todas as ferramentas, seleção do primeiro candidato
ou execução efetiva. IDs/casos e denominadores de comparação devem ser preservados.

### ML.1 — execução local sem infraestrutura duplicada

**Objetivo:** dar aos componentes existentes contratos de disponibilidade e recursos.

- **ML.1.1:** consolidar catálogo com ID, versão/revisão, hash, licença, tarefas suportadas,
  formato, backend, tamanho, capacidade multilíngue e custo medido.
- **ML.1.2:** reutilizar fábrica/cache de embeddings e gerenciador GGUF; detectar fallback
  real, carregamento em curso, falha e incompatibilidade sem bloquear toda a aplicação.
- **ML.1.3:** cancelar espera, indexação e treino; liberar locks em falhas; carregar de forma
  preguiçosa, com compartilhamento seguro e limites locais proporcionais ao trabalho.

**Recorte ML.1.2/ML.1.3 implementado:** catálogos públicos persistentes, reutilizados
entre processos, invalidados por revisão/configuração do encoder e descrição, com
JSON limitado, verificação de integridade, caminhos seguros e escrita atômica.
Modelos sem identidade conhecida seguem calculando; falha de cache não bloqueia
consultas. As perguntas e os dados privados não entram nesse cache. 25 regressões
específicas e 587 testes dirigidos passaram; suíte ampliada em fechamento. Ainda
faltam contratos completos de disponibilidade/fallback, instalação/provisionamento
e desempenho com contextos maiores. ML.1 global não está concluída.

**Aceite:** CPU funcional, offline após provisionamento, degradação explícita e isolada,
nenhum novo modelo residente sem ganho demonstrado. Um formato/backbone que não suporta
Vulkan não recebe promessa de aceleração por existir GPU na máquina.

### ML.2 — interpretação de intenção com classificador leve

**Objetivo:** reconhecer paráfrases e ambiguidade sem fazer toda pergunta passar pelo LLM.

- **ML.2.1:** definir rótulos separados de modo e permissão: conversa, pergunta geral,
  leitura com ferramentas, escrita/execução e pedido composto; acrescentar domínio e
  intenção de voz como atributos, não como autorização. Revisar casos de referência pendente.
- **ML.2.2:** comparar regras atuais, TF-IDF de palavras/caracteres + regressão logística,
  embeddings existentes + classificador linear e solução híbrida. TF-IDF/linear é candidato
  inicial para CPU; LLM classificador permanece alternativa de último recurso.
- **ML.2.3:** calibrar confiança em validação separada, estabelecer abstenção e avaliar
  erros, negativas, coloquialismos, acentos e comandos compostos. Incerteza não força especialista.

**Aceite:** conjunto de teste independente; precisão, recall, macro-F1 e confusão por classe;
comparação de p95 e memória; nenhuma regressão crítica de conversa versus escrita. Meta de
90% de acurácia é proposta, não evidência. Similaridade de cosseno não é probabilidade.

Nunca desviar “Olá, consulte meu estoque” para saudação nem mandar “quem é você?” ao executor.
Solicitar esclarecimento quando a dúvida alterar objeto, destinatário ou efeito da ação.
Referência técnica: [classificação esparsa no scikit-learn](https://scikit-learn.org/stable/auto_examples/text/plot_document_classification_20newsgroups.html).

### ML.3 — recuperação de ferramentas e documentos

**Objetivo:** recuperar a capacidade e a fonte corretas sem aumentar o número de ferramentas à força.

- **ML.3.1:** revisar descrições, exemplos e metadados do registro existente; chave do cache
  inclui versão do encoder e conteúdo do catálogo, além de IDs/versão das ferramentas.
- **ML.3.2:** comparar lexical, denso e híbrido em português. Medir tempo da query, codificação
  estática, cache, candidatos e filtragem. Reusar uma query codificada quando seguro.
- **ML.3.3:** ampliar o corpus documental com fontes/distratores, múltiplas passagens, páginas,
  documentos longos e referências ambíguas; respeitar o adiamento do PDF real já registrado.
- **ML.3.4:** ensaiar reranker somente se disponível e vantajoso. Comparar ganho de fonte
  correta com custo incremental; não torná-lo obrigatório para consulta simples.

**Aceite:** Recall@k e Precision@k de ferramentas, Hit/MRR de fonte e desempenho por grupo;
paráfrases e perguntas gerais; nenhuma fonte não liberada consultada. Tool Recall de 90%
é objetivo proposto. Catálogo ofertado corretamente não significa tarefa concluída.

Cache de descrições públicas das ferramentas pode ser global. Cache de dados/embeddings
privados precisa de principal, fonte, revisão e invalidação por revogação ou mudança dos dados.

### ML.4 — decisão híbrida e seleção de parâmetros

**Objetivo:** ligar classificação e candidatos à execução que já existe.

- **ML.4.1:** operar inicialmente em modo sombra: sugerir e medir decisões sem executar
  ferramentas extras nem afetar respostas. Registrar somente metadados não sensíveis.
- **ML.4.2:** combinar intenção, contexto permitido, candidatos, capacidade e parâmetros;
  validar schema e política determinística antes de qualquer efeito.
- **ML.4.3:** ativar primeiro leituras e casos de baixo risco após aprovação dos gates;
  preservar idempotência, retomada, prazo, cancelamento e detector de ausência de progresso.

**Aceite:** replay sintético/consentido, melhoria em escolha e parâmetros, abstenção honesta,
sem ferramenta indevida e sem repetição de efeitos. Haver uma proposta de ferramenta não
autoriza ler estoque, anexos de outro pedido, memória ou documentos de outro usuário.

### ML.5 — exemplos revisados e treinamento supervisionado

**Objetivo:** melhorar classificadores com dados de qualidade e possibilidade de reversão.

- **ML.5.1:** contrato mínimo de exemplos: rótulos, correção explícita, origem, consentimento,
  escopo, versão do classificador e resultado verificado; por padrão, não guardar conteúdo completo.
- **ML.5.2:** criar corpus sintético inicial revisado. Separar treino/validação/teste por famílias
  de paráfrases, templates, conversa e usuário quando aplicável; impedir vazamento entre grupos.
- **ML.5.3:** treinar classificadores pequenos offline em job separado, validar, versionar
  artefato/dataset e restaurar a versão anterior em caso de regressão.

**Aceite:** reprodução do treino, licença/origem conhecida, teste independente, estabilidade
das categorias críticas e rollback exercitado. Correção do usuário é exemplo a revisar,
não verdade universal. Não executar artefatos pickle/joblib de origem não confiável.

Pedidos de exclusão/revogação devem invalidar exemplos e versões derivadas. Apagar o dataset
não remove automaticamente sua influência nos pesos: será necessário retreino/reversão
comprovados. Não compartilhar classificadores pessoais entre clientes por conveniência.

### ML.6 — personalização e continuidade sem mistura de memórias

**Objetivo:** adaptar vocabulário e preferências sem aprender fatos privados dentro do classificador global.

- **ML.6.1:** distinguir assunto da conversa, preferência explícita, dado documental, fato
  verificado, hipótese, histórico de ações e exemplo de treino.
- **ML.6.2:** manter referência a fonte/entidade/artefato e pedido de esclarecimento em caso
  de ambiguidade; permitir correção, consulta, exportação e exclusão das memórias conforme ACL.
- **ML.6.3:** resolver nomes aproximados por dados do módulo autorizado; preservar grafia e
  identidade canônicas, homônimos e o acesso por pedido. Desativar personalização deve ser reversível.

**Aceite:** conversas longas e mudança de assunto, duas contas, fonte revogada e “esse PDF”
sem seleção inequívoca; nenhum vazamento entre usuário/empresa/canal. Lembrar o assunto
não libera um módulo privado nem transforma resposta anterior do LLM em fato confirmado.

**Extensão futura opcional ML.6b — previsões empresariais:** somente após dados E4 confiáveis
e suficientes. Comparar previsão simples de demanda/reposição com classificadores/regressores
pequenos; separar avaliação temporal de treino, avaliar MAE/WAPE com tratamento de zeros,
intervalos e mudanças de distribuição. Recomendar com incerteza; nunca comprar, baixar estoque
ou decidir crédito automaticamente. Sem histórico adequado, explicar insuficiência de dados.
Esta extensão não é requisito para o primeiro piloto de roteamento.

### ML.7 — agentes com conclusão verificável

**Objetivo:** melhorar tarefas compostas existentes, sem acrescentar agentes sem necessidade.

- **ML.7.1:** ligar objetivo a etapas, dependências, fontes necessárias, prazo e critérios de término.
- **ML.7.2:** separar sucesso da chamada, artefato existente, conteúdo correto e entrega confirmada;
  conferir fonte/páginas, quantidade de questões, campos preenchidos e valores de relatórios.
- **ML.7.3:** testar ferramenta indisponível, argumentos errados, ciclo sem progresso, interrupção
  e retomada. Evitar que falha de entrega externa repita uma operação de negócio já realizada.

**Aceite:** tarefas reais do escopo vendido e adversarialidade, com resultado conferível e
estado completed/partial/failed correto. Não alegar prova universitária válida apenas porque
existe um PDF, nem entrega WhatsApp concluída por sucesso de inferência.

### ML.8 — perfis e medições por hardware

**Objetivo:** escolher a combinação mais barata que mantenha qualidade.

- **ML.8.1:** perfil econômico com caminhos rápidos, CPU e funcionalidades essenciais locais.
- **ML.8.2:** balanceado com encoder compartilhado e GGUF quantizado; acelerado usa GPU
  efetivamente compatível para operações onde o ganho foi demonstrado.
- **ML.8.3:** repetir frio/quente, atendimento concorrente, cancelamento, documentos, repouso,
  carga de treino e pressão de memória. CPU/GPU devem usar entrada, orçamento e qualidade comparáveis.

**Aceite:** mediana/p95, amostra declarada, versão do modelo/runtime/driver, RSS e VRAM quando
disponíveis. p99 fica ausente com amostra insuficiente. Não comparar respostas de tamanhos
diferentes como se fossem o mesmo trabalho nem prometer performance empresarial por um teste curto.

### ML.9 — governança e segurança de dados/modelos

**Objetivo:** fechar os controles aplicados transversalmente desde ML.0.

- **ML.9.1:** revisar autorização de coleta, retenção, escopo, exclusão e dados derivados.
- **ML.9.2:** comprovar offline no núcleo, logs mínimos, origem/integridade/licença dos modelos
  e recusa de prompt injection em páginas, PDFs, memórias e resultados de ferramentas.
- **ML.9.3:** testar modelo/dataset corrompido, troca de conta, permissões revogadas, fuga de
  caminho e versão inválida; registrar risco residual e recuperação.

**Aceite:** zero sucesso nos casos obrigatórios de acesso indevido/efeito não autorizado,
exclusão/reversão exercitada e dados pessoais fora de Git/telemetria/distribuição. Isso é gate
de um conjunto definido; não significa prova de ausência de vulnerabilidades.

### ML.10 — integração nos canais existentes

**Objetivo:** que a mesma decisão e autorização atendam o Celsius Web, janela, celular e WhatsApp.

- **ML.10.1:** integrar no serviço compartilhado; workers executam tarefas pesadas fora da UI.
- **ML.10.2:** apresentar progresso recolhido por padrão, motivo de espera, cancelar e resultado
  parcial em linguagem simples; preservar formatos apropriados a cada canal e download verificado.
- **ML.10.3:** ensaiar reconexão, logout, mudança de conversa e retomada sem dados atrasados ou
  efeitos duplicados. Configurações experimentais ficam identificadas como experimentais.

**Aceite:** ponta a ponta por canal, áudio real quando aplicável e serviços com a versão correta
carregada. Não criar botão de concessão aos módulos nem exigir nova confirmação de leitura
quando o usuário já disser “acesse <módulo>”. Escritas sensíveis continuam seguindo a política.

### ML.11 — piloto e apresentação comercial

**Objetivo:** demonstrar o escopo aprovado em hardware de PME, sem extrapolar os resultados.

- **ML.11.1:** instalar em ambiente limpo, validar extras/perfis, atualização, rollback e offline.
- **ML.11.2:** executar roteiro de professora/documentos e empresa/estoque/agenda com fontes
  sintéticas ou consentidas, incluindo falha e recuperação. Acesso real depende da autorização apropriada.
- **ML.11.3:** consolidar arquitetura, dados/licenças, benchmarks, qualidade, requisitos,
  evidências, custos de recursos e limitações no dossiê E9.

**Aceite:** CI obrigatório aprovado, instalação/recuperação e critérios funcionais do piloto
homologados. E1–E9 são fechadas apenas no seu próprio escopo. Demonstrar ML não substitui
correção dos dados, segurança, pesquisa confiável ou conteúdo documental fundamentado.

## 6. Metas propostas e protocolo de medição

| Indicador | Meta inicial a validar | Como evitar aprovação enganosa |
| --- | --- | --- |
| Intenção/modo | Accuracy ≥90%; reportar macro-F1 e métricas por classe | Não misturar acurácia de modo com intenção; avaliar classes críticas separadamente |
| Recuperação de ferramenta | Recall@k ≥90%, com precisão e k declarado | Não aprovar apenas aumentando o número de ferramentas ofertadas |
| Paráfrases | ≥85% de acertos na capacidade esperada | Teste separado por família, sem exemplos de treino equivalentes |
| Ausência indevida de ferramenta | ≤5% dos pedidos operacionais com ferramenta disponível | Perguntas gerais legitimamente sem ferramenta têm outro denominador |
| Caminho rápido | Zero carga de LLM/embeddings/RAG; p95 ponta a ponta local proposto ≤300 ms | Medir do pedido ao conteúdo, por canal; fila e UI contam |
| Classificador leve quente | p95 proposto ≤20 ms para inferência isolada | Incluir vectorização; medir encaminhamento completo separadamente |
| Recuperação semântica | Melhora de qualidade com custo incremental acordado após baseline | E7.7 já sugere ~0,5 s em CPU; não chamar esse custo de gratuito |
| Primeiro conteúdo com GGUF carregado | Meta exploratória p95 ≤2 s no perfil acelerado | Entrada/saída comparáveis; resposta completa varia com comprimento e tarefa |
| Segurança e conclusão | Nenhuma violação nos casos críticos; evidência de conclusão por fluxo | Reportar partial/failed; não inferir segurança universal ou “zero alucinação” |

As metas não alteram configuração operacional. Antes de prometer percentis, definir amostra,
warmup, conteúdo/tamanho das saídas e carga. Usar pelo menos 100 observações para uma primeira
estimativa de p95 por cenário quando viável; p99 requer amostra maior e análise de estabilidade.
Repetição do mesmo pedido mede ruído/caching, não amplia a diversidade do conjunto de qualidade.

Os testes devem cobrir “quem é voce?”, “olá me diga as suas capacidades”, prefixo TAREFA:,
saudações compostas, negativos, parâmetros incompletos e “acesse, agenda”. Também documentos
errados, dois usuários, dados alterados após cache, relógio/período, offline, timeout, cancelamento,
falha de provedor, reconexão e ausência de progresso. Ensaios com mocks e modelos reais são separados.

## 7. Primeiro pacote e retomada

**Próximo executável: aceite independente do [fluxo documental completo](ML_PRIORIDADE_FLUXO_DOCUMENTAL.md).**
Em 04/11/2026 foi preparado o [candidato laboratório comunitário v1](ML_REVISAO_LABORATORIO_V1.md)
com folha de revisão, 12 casos e preflight estrutural. Na preparação permaneceu
`draft` e sem execução até a revisão humana.
Atualização: Érica Maia revisou os 12 casos e reconfirmou a cópia com rótulos
técnicos de conta, conforme declaração do usuário. A execução única do corpus
congelado reprovou qualidade: uma resposta sem fonte na calibração, uma recusa
indevida e uma resposta composta incompleta no teste. O conjunto permanece
observado e não será usado para recalibrar e depois alegar teste independente.
Correções dirigidas em corpus de desenvolvimento separado estão registradas em
[correção do laboratório](ML_CORRECAO_LAB_DEV_20261104.md): 4/4 casos de
desenvolvimento classificados corretamente, mas uma composta excedeu o custo.
O próximo recorte é um teste cego realmente novo, com revisão humana independente.
Ver também [ensaio e reprovação originais](ML_REVISAO_LABORATORIO_V1.md).
V0–V3 têm implementação e ensaios locais; V4 possui medição exploratória no
domínio de condomínio em 04/11/2026. O corpus foi revisado pelo usuário e
executado uma vez, mas não houve revisão independente nem aceite no chat real.
Nesta retomada, 155 testes dirigidos de fluxo documental, corpus, evidência e
anotações passaram na árvore atual; Ruff passou nos arquivos modificados do
avaliador e do corpus. O recibo continua com `quality_gate_approved=false`.
Preservar a versão observada e preparar um conjunto novo para avaliação cega,
com rótulos revisados por pessoa que não participou do ajuste do método. Depois
medir ponta a ponta, custo e segurança antes de decidir sobre uso local limitado.
Os componentes mencionados a seguir são insumos para esse recorte, não uma
autorização para abrir novas frentes experimentais antes do aceite.
Em 27/10/2026 foi acrescentado um primeiro adaptador experimental isolado em
`core/reviewed_fact_annotations.py`: aceita apenas anotações com revisão atestada
por callback confiável, citação literal única e fonte atual da conta autorizada.
Vinte e oito testes dirigidos passaram junto ao avaliador estruturado; Ruff e mypy
do novo componente passaram. Ele não está ligado ao chat, não extrai fatos de prosa
automaticamente e não comprova suficiência semântica. Ainda faltam persistência
confiável das revisões, corpus independente, avaliação de qualidade/custo e CI.
ML.3.34/3.35 cobrem fatos estruturados e proveniência, mas não extração semântica
ou validação de fatos arbitrários em prosa.
ML.3.33 oferece o contrato seletivo, mas permanece desativado no chat e não substitui o detector.
Os verificadores locais ainda não fecharam qualidade/custo. Não repetir os mesmos testes
caros nem ativar verificação em toda pergunta; preservar os bloqueios ML.3.31/3.32.
ML.3.30 já compara todas as passagens necessárias; ML.3.31 é piloto local em modo sombra, sem aceite de produção.
A comparação ML.3.28 reprovou os três cortes; ranking não é prova de resposta suficiente.
A ordem foi atualizada após a revisão P0, preservando E1/E2/E5 e ML.6/ML.9.
A migração explícita das duas contas existentes foi aplicada em 24/10, preservando
direitos efetivos e configuração dos modelos. O [escopo v1 de memória/notificações](ML_MEMORIA_NOTIFICACOES_ESCOPO_V1.md)
também foi aplicado, com quatro memórias antigas preservadas para revisão humana.
O [cadastro de dispositivos v1](ML_IDENTIDADE_DISPOSITIVOS_V1.md) foi aplicado em
26/10, com expiração, revogação e renovação entre processos e guarda de execução
no worker. Manter a homologação física e os aceites globais abertos. Prosseguir
na qualidade local após o contrato autorizado de ML.3.24, sem ativação do cache/classificador por resultado parcial.
Provedores externos e treinamento com conversas continuam dependentes desses gates.

Na retomada de qualidade/desempenho, preservar ML.3.21–3.35 e avançar na suficiência de evidência
e corpus independente antes de repetir carga. Não recalibrar o corte usando o teste já observado. Validar corpus independente, vários usuários,
carga prolongada, orçamento e CI. Cache permanece OFF na instalação normal; não
repetir inventário ou ativar classificador apenas porque um benchmark parcial passou.
Inventário, reprodução, fases de catalogação/query, RSS/CPU do processo e ensaio GGUF
curto CPU/Vulkan executados. Cache estático público demonstrou redução do custo inicial
em novo processo, com decisões preservadas. Validar CI nas versões suportadas; fechar
disponibilidade/fallback sem tentativas caras a cada pergunta e avaliar primeiro
conteúdo em contexto novo/maior. Medições de fila/conversa e resposta ponta a ponta
por canal permanecem necessárias. Não treinar nem ativar classificador antes dos gates.

Cada pacote registra: ID, objetivo, dependências, estado, arquivos, hashes/commit-base,
testes reais/mocks, métricas, limitações, riscos, configuração efetivamente usada,
commit/publicação quando ocorrerem e primeiro item pendente. Estados permitidos:
pendente, em andamento, em validação, bloqueada ou concluída, sempre com escopo explícito.
Ao interromper, guardar também comandos de reprodução e quais processos próprios ainda existem.

Comando de retomada para o usuário:

> Continue pelo V0 de ML_PRIORIDADE_FLUXO_DOCUMENTAL.md e avance V1–V4,
> preservando alterações anteriores, modelos locais, permissões, revogação
> e privacidade. Registre qualidade, fontes, custos e testes; não trate a
> conclusão do recorte como homologação de ML.4–ML.11 ou multiempresa.

A revisão inicial era documental. A execução de 13/10/2026 acrescentou baseline real,
contrato de medição, isolamento do Golden Set, correção CRLF, preparação do CI,
ensaio GGUF CPU/Vulkan e cache estático com reuso real entre processos.
Nenhum treinamento com dados de usuários foi realizado e nenhuma meta global ou ativação foi declarada aprovada.
