# Inteligência e rapidez do Celsius — diagnóstico e plano

Data: 05/10/2026. Estado: diagnóstico concluído; implementação das melhorias abaixo pendente.

## Escopo e preservação

Análise do código atual, configuração local, tempos registrados e execução do GGUF instalado.
As alterações existentes do usuário e do OpenCode foram preservadas. Não foram feitos commits,
troca de modelo, instalação de dependências, alteração de configuração global ou reinício do serviço.
Este documento registra recomendações; não afirma que elas já foram implementadas.

Invariantes para todas as etapas:

- Dados privados só são consultados com `acesse` seguido do módulo no pedido atual, ou com
  autorização válida dos anexos/checkpoints existentes. Ocultar a sidebar não altera essa regra.
- O comando concede a leitura sem uma segunda confirmação. Efeitos destrutivos continuam sujeitos
  à aprovação humana. Histórico e conteúdo de documentos nunca concedem acesso.
- Conversas gerais continuam usando o modelo quando necessário. Não substituir conhecimento
  geral por respostas fixas nem encaminhar todo pedido para o executor.
- Processamento documental, embeddings e inferência permanecem locais; não bloquear a interface.
- Medições não devem registrar credenciais, texto integral de conversas ou documentos.

## O que já funciona

Há caminhos rápidos para identidade, capacidades, algumas consultas locais e navegação simples;
normalização compartilhada de acentos/pontuação; filtragem de ferramentas pelo acesso autorizado;
controle de cancelamento; limites de execução; verificações de arquivos produzidos e de evidência web;
seleção de histórico por relevância e instrumentação de fases. O problema não é ausência total desses
recursos, mas cobertura, custo e qualidade da composição entre eles.

## Medições reais

Máquina identificada: Ryzen 5 5500, 6 núcleos/12 threads; RX 7600 detectada pelo Vulkan. Modelo
configurado: `qwen-heretic-q4_k_m`, metadados Qwen3.8 9B Distill/arquitetura `qwen35`; contexto 16.384.
O arquivo tem aproximadamente 5,38 GiB. Não é necessário trocar hardware para iniciar as melhorias.

| Avaliação | Resultado | Limite da interpretação |
| --- | --- | --- |
| Carregamento real dos pesos | 4,33 s | Não inclui toda a preparação de um atendimento |
| Offload registrado pelo backend | 34/34 camadas na GPU; sem fallback para CPU | Confirma este teste, não todas as execuções passadas |
| Geração nativa | 40,48 e 40,28 tokens/s | Duas perguntas sintéticas, sem ferramentas/RAG |
| Primeiro token nativo | 194 ms e 95 ms | Primeiro teste após carga com aquecimento automático; não é tempo de entrega na interface |
| Geração de 160 tokens | 4,22 s e 4,14 s | Ambas encerradas por limite (`length`); não são respostas completas validadas |
| Identidade/capacidades, inclusive `TAREFA:` | Medianas 144–146 ms, 25 amostras por frase | Coordenador com persistência real temporária; modelo não usado; sem transporte WhatsApp |
| Cancelamento da geração | Observado e lock liberado | Cancelamento após o primeiro fragmento; não testa interrupção durante prefill/RAG |

Buffers nativos: pesos Vulkan 4.812,25 MiB, KV 512 MiB, computação 501 MiB, além de estados
recorrentes e buffers de CPU. Uso de CPU não significa automaticamente inferência sem GPU.

Nos seis registros de tempo encontrados na amostra recente, três respostas rápidas do WhatsApp
levaram 49–104 ms internamente; os três atendimentos com modelo levaram 25,15 s, 61,32 s e 26,00 s.
No atendimento de 61,32 s, a inferência consumiu 52,68 s e o RAG 6,15 s; o primeiro conteúdo visível
foi registrado apenas ao final. São pedidos distintos, não um comparativo controlado antes/depois.
A entrega final no aplicativo WhatsApp não foi medida.

Arquivos locais com resultados, sem conteúdo dos pedidos:

- `data/logs/intelligence-audit-model.json`
- `data/logs/intelligence-audit-model.stderr.log` — offload e tempos do backend.
- `data/logs/intelligence-audit-history.json`

## Achados confirmados no código e implicações

### Encaminhamento ainda depende de regras distribuídas

`core/message_intent.py:116`, `core/module_access.py:167`, `core/direct_actions.py:17`,
`core/agent_modes.py` e a seleção de ferramentas em `ai/react.py` participam da decisão.
As normalizações compartilhadas já ajudam, mas consultas diretas como listar agenda/documentos
dependem de gramáticas restritas. Uma paráfrase pode perder o caminho rápido e exigir modelo.

Melhoria: produzir uma decisão única com intenção, fontes autorizadas, operação, parâmetros e
incerteza. Reutilizá-la nos três canais. Resolver leituras inequívocas sem inferência; recorrer a
interpretação semântica somente em ambiguidades. Isso não pode ampliar permissões por aproximação.

### O custo de geração supera os filtros baratos na amostra lenta

`ai/react.py:2840` permite até 1.536 tokens no chat e 3.072 por chamada de tarefa, conforme a
configuração atual. São tetos, não quantidade obrigatória. O controle `allow_reasoning=False`
depende de um pedido explicitamente breve e da ausência de ferramentas/tarefa
(`core/message_intent.py:21`, `ai/react.py:2861`). A preparação do modelo ainda pode consultar o JEV
para selecionar modelos (`core/model_router.py:661`). Nos dois registros quentes analisados,
`model_prepare` custou aproximadamente 1,76–1,80 s; falta separar seus componentes para atribuir
todo esse tempo a uma causa.

Melhoria: concisão proporcional à pergunta, controle de raciocínio compatível com o template,
modelo residente quando adequado e classificação semântica sob demanda. Não reduzir limites de
provas/relatórios indiscriminadamente. A aproximadamente 40 tokens/s, gerar 1.536 tokens custa
cerca de 38 s somente de geração: estimativa aritmética, não medição de um pedido completo.

### Continuidade não equivale a memória longa estruturada

`core/conversation_context.py:86` seleciona até 40 mensagens, preservando recentes e pares antigos
por sobreposição lexical. `ai/context_budget.py:401` tem um resumo de emergência que conserva a
primeira, a intermediária e a última frase. Esse procedimento pode perder correções, negações,
nomes, datas ou o documento em uso. A memória de trabalho já possui slots, mas ainda não resolve
sozinha referências e evidências persistentes de uma conversa longa.

Melhoria: estado incremental com assunto, entidades, correções, objetivo, pendências e evidências
com origem. Separar afirmação do usuário, afirmação anterior do modelo e fato verificado. Atualizar
por eventos quando possível, sem pedir ao modelo um resumo a cada pergunta. Manter o histórico
privado condicionado à autorização do novo pedido: algumas omissões são proteção intencional.

### RAG consulta um conjunto amplo e mantém lock durante processamento

`ai/rag.py:569` recebe consulta e limite, mas não um filtro de documento. O RAG pode ocorrer antes
da identificação do PDF no catálogo (`ai/react.py:2366` e `ai/react.py:2493`). Busca híbrida,
reranking e JEV ocorrem sob o mesmo lock. `ai/rag.py:476` chama avaliação para cada candidato,
limitada pela configuração; `core/decisions.py:806` faz essa avaliação mesmo com a poda desligada.
Nesta instalação, `rag_prune_enabled=False`: o resultado pode alimentar calibração, mas não elimina
trechos. Cancelamento é verificado antes/depois da busca, não em todas as etapas internas.

Melhoria: selecionar primeiro o arquivo autorizado, buscar somente nele quando o pedido assim
exigir, cachear por hash/versão e evitar leitura duplicada. Reservar reranking/JEV para dúvidas ou
calibração explícita fora da resposta. Reduzir a extensão do lock com snapshots/versionamento e
verificar cancelamento entre etapas. Não remover verificações de acesso por causa de cache.

### Conclusão da tarefa precisa validar o objetivo específico

`ai/task_runtime.py:478` já verifica algumas ferramentas exigidas, evidência web, presença de
artefatos e preenchimento real de documentos. Isso é útil, mas não prova que uma prova tenha
exatamente dez questões universitárias fundamentadas no PDF correto, nem que um relatório
corresponda à solicitação. Em `ai/task_runtime.py:244`, texto novo do assistente também conta como
progresso; mudar a narrativa pode prolongar uma execução sem nova evidência útil.

Melhoria: critérios de conclusão por tarefa e resultados de ferramentas tipados. Diferenciar
sucesso vazio, leitura efetiva, falha recuperável e objetivo concluído. Verificar contagem de
questões, fontes usadas, nomes, formato e arquivo final. Rever progresso com marcos concretos,
preservando etapas legítimas de raciocínio. Não repetir chamadas com a mesma falha sem mudança.

Para pesquisa web, ampliar a checagem de evidência para suporte das afirmações, intervalo de datas,
local solicitado e distinção entre resultado de busca e página consultada. As rotinas atuais já
tratam datas de notícias (`core/web_research.py:39`) e exigem evidência em tarefas; isso não é uma
avaliação real de qualidade de pesquisa feita nesta auditoria.

### Vários agentes selecionados podem multiplicar a demora

`ai/multi_agent.py:167` executa contribuições sequencialmente e depois chama um supervisor.
Cada contribuição usa o respondedor e pode repetir seleção e preparação de contexto. Adicionar
agentes não garante mais inteligência nem aproveita automaticamente a GPU em paralelo.

Melhoria: selecionar apenas especialistas necessários, compartilhar resultados verificados e
evitar síntese adicional quando uma única contribuição já resolve o objetivo. Paralelizar apenas
I/O independente quando houver benefício medido, sem carregar vários modelos grandes simultâneos.

### Orçamento de contexto e diagnóstico de backend precisam de precisão

`ai/context_budget.py:144` estima mensagens por caracteres e reconhece categorias por marcadores;
schemas enviados separadamente não entram nessa análise. O limite de tarefa acrescenta schemas,
mas o orçamento do chat comum ainda precisa considerar o prompt final inteiro e a saída reservada.
O log real também registrou que a arquitetura não suporta remoção parcial de KV nesta execução,
reavaliando o prompt: não prometer reutilização de prefixo sem verificar compatibilidade.

`core/llama_cpp.py:311` fixa `offload_kqv=True` e `flash_attn=True`, apesar de existirem opções de
configuração. Qualquer exceção de inicialização provoca tentativa em CPU, não apenas falhas de GPU.
`core/chat_service.py:248` bloqueia um novo atendimento quando há trabalho ativo, mesmo depois de
calcular uma resposta rápida. Isso limita a responsividade percebida durante tarefas longas.

Melhoria: contabilizar mensagens/template/schemas com o tokenizer quando disponível; respeitar
opções do backend; categorizar falhas e mostrar backend efetivo, camadas, fallback e espera.
Permitir respostas rápidas e controles durante trabalho ativo com ordenação segura. Medir antes
de alterar contexto, batch, threads ou aquecimento; manter um modelo principal residente.

## Plano por etapas retomáveis

Após a criação de `core/turn_routing.py`, a etapa 1 está implementada no caminho comum e coberta
por testes. As etapas seguintes continuam pendentes. Ao retomar o trabalho, preservar mudanças
existentes e registrar testes/medições no término de cada etapa.

| Etapa | Entrega | Critério de conclusão |
| --- | --- | --- |
| 1 — Decisão única e leituras rápidas | **Concluída nesta rodada:** `TurnPlan` compartilhado por web, desktop e WhatsApp; paráfrases e pedidos compostos cobertos | 353 regressões passaram; leituras autorizadas não carregam modelo; leituras sem `acesse` são recusadas antes do modelo |
| 2 — Menos inferência desnecessária | Conciliação de modelo residente, concisão e controle de raciocínio por complexidade | Comparação de respostas completas e corretas; separar tokens de entrada/saída, frio/quente e espera |
| 3 — Continuidade com evidência | Estado incremental da conversa e preservação de correções/referentes | Conversas longas com retorno ao assunto antigo; fatos sem origem não promovidos a verificados; isolamento privado |
| 4 — Documentos e recuperação seletiva | Seleção do PDF antes do RAG; filtro por arquivo; calibração fora do caminho crítico | Usar exclusivamente fonte autorizada correta; medir cold/warm; cancelamento e cache não vazam dados |
| 5 — Agentes e pesquisa com conclusão verificada | Marcos de progresso, validação específica e especialistas necessários | Prova com quantidade/tópicos corretos; relatório corresponde ao pedido; datas/fontes web verificadas |
| 6 — Responsividade e avaliação contínua | Cancelamento granular, orçamento completo e diagnóstico efetivo do backend | Cancelar em geração/RAG/locks; responder controles durante tarefa; liberar recursos após falhas |

O ganho esperado de cada mudança precisa ser demonstrado; não há percentual de aceleração
garantido. Manter conjunto de avaliação com perguntas gerais, continuações, autorização negativa,
agenda, estoque, geração a partir de PDF e pesquisa web. Comparar qualidade, chamadas ao modelo,
erros, tempo até primeiro conteúdo útil e conclusão completa, inclusive transporte WhatsApp.

## Validação realizada e limitações

- 227 testes passaram em 7,51 s: intenção, continuidade, protocolo do modelo, ferramentas,
  fontes locais, loops, aquecimento e contexto. Grande parte usa mocks; não mede inteligência geral.
- Para compatibilidade dos testes legados, acesso estrito foi desligado somente no ambiente do
  primeiro processo de teste; a configuração global não foi alterada.
- Em uma execução separada com acesso estrito ativo, 237 testes de acesso a módulos, consentimento
  de consultas e autorização de ferramentas passaram em 4,05 s. Total: 464 testes selecionados.
  Esses testes não substituem a avaliação completa dos canais e entregas reais.
- Após a implementação do plano compartilhado, 353 regressões de roteamento, agenda, memória,
  documentos, WhatsApp, desktop e capacidades passaram em 33,99 s; com a política estrita ativa,
  310 testes passaram em 10,55 s.
- O benchmark do coordenador após a mudança registrou medianas de 142,17 ms (identidade),
  142,23 ms (capacidades), 142,25 ms (identidade com `TAREFA:`) e 143,58 ms (capacidades com
  `TAREFA:`), sem chamadas ao modelo. A comparação histórica usou processos e persistência
  temporários diferentes; trate os números como referência, não como ganho percentual controlado.
- Benchmark real do modelo e consultas rápidas executado; nenhuma ação destrutiva ou externa.
- Sem comparação antes/depois: não houve implementação produtiva nesta auditoria.
- Sem suíte completa, prova real a partir de documento privado ou entrega real pelo WhatsApp.
- Sem avaliação de veracidade das duas respostas nativas: o corte de 160 tokens limita essa análise.
- O serviço web não estava escutando na porta 8790 durante a inspeção; esta auditoria não o iniciou.
- A duração histórica não identifica sozinha se a inferência demorada foi geração, prefill,
  raciocínio oculto ou chamadas múltiplas. Instrumentar esses componentes antes de atribuir a causa.

Referência externa de hardware: especificações da RX 7600 no
[site da AMD](https://www.amd.com/en/products/graphics/desktops/radeon/7000-series/amd-radeon-rx-7600.html).
As conclusões de uso da GPU acima vêm do backend local medido, não dessa especificação.
