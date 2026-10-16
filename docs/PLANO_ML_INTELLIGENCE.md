# Celsius ML Intelligence — plano complementar e retomável

Criado em 13/10/2026; retomada atualizada em 14/10/2026, revisão 2.
Incorporado ao [plano empresarial E0–E9](PLANO_EVOLUCAO_EMPRESARIAL.md).
**Estado: ML.3 em avaliação, com cache RAG experimental ML.3.19 e controles
de cancelamento/memória ML.3.20. CI e aceites ponta a ponta permanecem pendentes.**
Diagnóstico local e correções incrementais registrados em
[ML0_DIAGNOSTICO_DECISAO.md](ML0_DIAGNOSTICO_DECISAO.md). Ensaios posteriores de
ML.2 usaram treinamento sintético offline; classificação não foi ativada no chat.
Esta retomada não treina modelos nem altera configurações da instalação normal.
Controles atuais: [ML.3.19](ML319_ROLLOUT_PREFLIGHT_EXACT_CACHE.md) e
[ML.3.20](ML320_CANCELAMENTO_CACHE_RAG.md).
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
| ML.0 | Diagnóstico, baseline e plano de estabilização do CI | Estado atual E0–E9 | Em validação: baseline real e correções locais; medições completas/CI pendentes |
| ML.1 | Contratos de execução local e orçamento de recursos | ML.0 | **Parcial:** cache de catálogo ML.1.2 já validado e [inventário conservador ML.1.1](ML11_INVENTARIO_MODELOS.md) implementado; licenças, revisões, carga/fallback e orçamento completo ainda pendentes |
| ML.2 | Comparação de classificadores leves de intenção | ML.0/ML.1 | **ML.2.1–2.3 em avaliação offline:** [baseline de 100 frases](ML22_BENCHMARK_INTENCOES.md) e [60 casos adversariais + Qwen3-Embedding real](ML23_STRESS_ENCODER.md). Melhor stress 86,7%, porém 4 erros críticos; **classificador não ativado**, calibragem, corpus independente maior e autorização continuam como gates |
| ML.3 | Recuperação e seleção semântica avaliadas | ML.0/ML.1; resultados de ML.2 | **Em avaliação:** recortes ML.3.1–3.19, cache integrado opt-in e [cancelamento/orçamento ML.3.20](ML320_CANCELAMENTO_CACHE_RAG.md); carga integrada grande e homologação empresarial pendentes |
| ML.4 | Decisão híbrida e orquestração com confiança | ML.2/ML.3; controles E1/E2 | Pendente |
| ML.5 | Exemplos revisados e treinamento supervisionado | ML.0/ML.4; contrato de dados ML.9 | Pendente |
| ML.6 | Personalização e memória com escopo | ML.4/ML.5; E1/E5 | Pendente |
| ML.7 | Tarefas compostas e conclusão verificada | ML.4; validadores E4/E5/E6 | Pendente |
| ML.8 | Perfis econômico, balanceado e acelerado | Medições transversais desde ML.0 | Pendente |
| ML.9 | Auditoria e fechamento de governança | Controles começam em ML.0; evidências ML.5–ML.8 | Pendente |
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

**Próximo executável: carga comparada do cache integrado após ML.3.20.**
Recortes ML.2/ML.3 avançaram em outros commits; não repetir inventário/classificadores.
Continuar por corpus sintético maior, vários usuários, cancelamento, revogação,
orçamento e resultados idênticos à busca original. Cache permanece OFF na instalação
normal; gates administrativos de ML.3.19 e CI continuam pendentes.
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

> Continue o Celsius ML Intelligence a partir da primeira etapa pendente, preservando E0–E9
> e alterações não commitadas. Leia ML320_CANCELAMENTO_CACHE_RAG.md e continue
> a carga comparada do cache integrado, com dados sintéticos, sem ativação em produção.

A revisão inicial era documental. A execução de 13/10/2026 acrescentou baseline real,
contrato de medição, isolamento do Golden Set, correção CRLF, preparação do CI,
ensaio GGUF CPU/Vulkan e cache estático com reuso real entre processos.
Nenhum treino foi realizado e nenhuma meta global ou ativação foi declarada aprovada.
