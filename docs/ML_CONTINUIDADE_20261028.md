# Continuidade ML — 28/10/2026

## Ateliê Aurora — candidato ao próximo holdout, ainda não executado (04/11/2026)

Um candidato sintético novo foi criado em `.tmp/ml329/holdout-candidate-atelier-aurora-v1.json`: 18 documentos e 14 casos, SHA canônico `8a9bd60e982f96b025d0a70f24afb445572f24f60a66b908b0a9aa1cb2db4be7`. A validação com 13 corpora anteriores passou apenas na ausência de reutilização exata normalizada (0 texto de documento repetido, 0 pergunta de teste repetida, 0 cruzamento de fontes esperadas entre divisões). O preflight offline sem encoder e com lifecycle completo retornou `preflight_ok`, `executed=false`, `quality_gate_approved=false`. Folha HTML `.tmp/ml-review/revisao-atelier-aurora-v1.html`; critérios fixados em `docs/ML_PROTOCOLO_ATELIER_AURORA_V1.md` antes da inferência.

**Não foi rodado**: a revisão semântica por pessoa independente permanece pendente. Não registrar este candidato como testado ou aprovado. A próxima ação é a revisão dos 14 casos, com justificativas e atestação, seguida de eventual nova versão/hash, congelamento e única execução sob critérios pré-registrados. Não liberar chat nem ML.3.36+.


## Retomada de 04/11/2026 — correção dirigida pós-laboratório

Depois do gate reprovado do laboratório v2, a reprodução e correção foram realizadas em **novo corpus de desenvolvimento**, sem repetir o conjunto independente observado. A seleção de evidência usa equivalências limitadas de horário de encerramento de empréstimo/devolução, a guarda de alvo de credencial exige menção ao alvo no trecho e a divisão experimental reconhece `e até que horas...`; a verificação preserva `semantic_entailment_verified=false`. Novo arquivo `docs/ML_CORRECAO_LAB_DEV_20261104.md` contém implementação, limites e recibos.

O ensaio offline de quatro casos de desenvolvimento respondeu 2/2 positivas com cobertura integral e recusou 2/2 negativas; a composta citou as duas fontes, sem falhas de citação. `within_budget=false`: uma composta a 2.387,38 ms excedeu 2.000 ms, nenhum simples excedeu. Não há habilitação de chat, homologação, revisão independente do novo corpus ou SLA.


## Holdout frota v1c executado — 03/11/2026 (Buffy)

O candidato `frota v1c` foi congelado e executado uma única vez, como ensaio
exploratório. Não houve revisão humana independente: os rótulos seguem `draft`, a
auto-revisão do agente não conta como revisão e nada aqui é homologação, gate de
qualidade ou SLA. Critérios e orçamento por classe foram pré-registrados em
`docs/ML_PROTOCOLO_FROTA_V1C.md` antes da execução.

Recibos, todos em `.tmp/ml329/`: congelamento
`validation-frota-v1c-freeze-20261103.json` (modo `non_overwriting`, hash
`3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`, 12 corpora
anteriores sem repetição exata), preflight
`preflight-frota-v1c-freeze-20261103.json` e execução
`flow-answer-frota-v1c-20261103.json`. Configuração: CLI offline, encoder CPU
`qwen3-embedding-0.6b` com 2 threads, `top_k=5`, resposta extrativa por citação,
lifecycle aplicado antes da busca (`--revoke reserva-antiga --mutate
seguro-alterado --delete checklist-excluido`).

Divisão de teste (11 casos): 5/5 respondíveis com cobertura integral das
passagens, 0 recusa indevida, 6/6 negativos recusados, conflito reconhecido
explicitamente (1/1), recall de fontes no top-3 7/7, 0 citação inválida ou de
outra conta, 0 fonte estrangeira entregue e 0 falha de fidelidade de citação. As
perguntas compostas foram divididas em duas subconsultas e citaram as duas fontes
rotuladas. `fleet-test-08` rejeitou o documento de instrução como
`untrusted_instruction`; `fleet-test-10` e `fleet-test-11` recusaram por
`missing_evidence`, com a cópia alterada e o documento excluído fora da busca.

Calibração: 1 das 2 perguntas respondíveis foi recusada indevidamente.
`fleet-cal-01` (troca de óleo) saiu com `conflicting_evidence` porque
`revisao-a` (6 meses) e `revisao-b` (12 meses) entraram no top-5 e o detector de
conflito as comparou, embora a pergunta não seja sobre revisão. É um achado real:
a checagem de conflito não é escopada ao subconjunto relevante para a pergunta e
produz recusa indevida em caso respondível. **Não foi corrigido com este
conjunto**, conforme o protocolo; a correção deve ser desenvolvida e testada em
corpus de desenvolvimento separado.

Custo: 0 dos 12 casos de subconsulta única excedeu 2.000 ms e 2 dos 2 casos
compostos excederam (2.937,44 ms e 2.183 ms), de modo que `within_budget`
agregado é falso e `budget_by_question_class` registra 0,0 na classe simples e
1,0 na composta. É exatamente a exceção pré-registrada (opção A de
`docs/ML_CUSTO_COMPOSTO_OPCOES.md`), reportada por classe, sem reclassificar
caso. Medianas: 1.423,78 ms por resposta, 1.378,23 ms de recuperação em
subconsulta única e 2.510,17 ms de recuperação por caso composto; indexação
3.066,20 ms por documento. `verification_failures=2` corresponde a
`fleet-test-06` e `fleet-test-07`, ambas abstenções corretas com status
`insufficient_literal_support`, não respostas erradas.

Integridade: a árvore estava suja (`worktree_dirty=true`) por causa da
instrumentação de `budget_by_question_class` no avaliador, não nos componentes;
`component_sha256` é idêntico ao preflight gerado em árvore limpa em `3de3cb5`,
e só `evaluator_sha256` difere. O conjunto agora está observado e não serve mais
como teste independente. Execução única, carga da máquina não controlada,
verificação literal sem implicação semântica, sem chat real e sem LLM.

## Correção do escopo de conflito — 04/11/2026

A recusa indevida de `fleet-cal-01` foi reproduzida fora do holdout e corrigida
no avaliador experimental. A causa não era `_has_conflict`, que já recebia apenas
os trechos com melhor sobreposição: `_has_matching_statement_numeric_conflict`
varria todos os candidatos e aceitava qualquer frase com dois termos da pergunta.
Em `fleet-cal-01`, `revisao-a` e `revisao-b` compartilhavam apenas `veículos` e
`ocorrer` com a pergunta de troca de óleo, mas eram comparadas e produziam
`conflicting_evidence`; `cal-oleo` tinha cinco termos em comum.

O detector agora reúne as frases elegíveis, calcula a maior sobreposição com a
pergunta e só compara frases que alcançam pelo menos dois terços dessa
sobreposição. A regra é literal e conservadora: não é entailment semântico, não
cobre paráfrases e pode deixar de detectar conflito quando a frase contraditória
tiver menos vocabulário compartilhado. O corpus de desenvolvimento separado
`evals/corpora/biblioteca_conflito_escopo_dev_v1.json` (6 documentos, 4 casos,
hash canônico `790623492799c72b1b87a679c16f9b9a6034f0f75cd43f1aa48654ff73e3e680`,
`draft`) cobre os dois lados: pergunta respondível com conflito alheio ao assunto
e negativo de conflito relevante. Ele não é holdout e passa a estar observado.

A instrumentação `budget_by_question_class` também foi corrigida: a primeira
versão usava `exceeded_cases` antes de defini-lo e falhava em qualquer execução;
o teste ponta a ponta com o corpus novo expôs o erro. O relatório calcula o
orçamento uma vez e reutiliza a lista.

Validação: **170 testes** passaram em uma execução no recorte de fluxo, fontes
gerenciadas, corpus, evidências e decomposição; 25 testes dirigidos de conflito,
orçamento e fluxo passaram separadamente; Ruff check e `ruff format --check`
passaram. Com o encoder Qwen3-Embedding local na CPU (2 threads), a execução real
do corpus novo respondeu `bib-cal-01` e `bib-test-01`, absteve `bib-cal-02` e
`bib-test-02` por `conflicting_evidence`, teve 0 recusa indevida, 0 citação
inválida ou estrangeira e `within_budget=true`; mediana de resposta 1.478,68 ms e
de verificação 24,86 ms. Recibo
`.tmp/ml-v4/flow-answer-conflict-scope-dev-final-20261104.json` (árvore suja,
`evaluator_sha256`
`a0047df733c85efa6163690b95d41a85000ee2734cf968e5a30c56842f2ea1d6`). A regressão
guiada observada foi reexecutada: 5/5 respondíveis cobertos, 4/4 negativos
abstidos, conflito 1/1, zero recusa indevida, citação inválida ou fonte
estrangeira; o orçamento com 2 threads continuou estourado em três casos (máximo
4.193,86 ms), como antes. Recibo
`.tmp/ml-v4/flow-answer-guided-conflict-scope-regression-20261104.json`. São
execuções únicas, sem controle total de carga, sem chat real e sem revisão
independente; não são aceite, SLA ou homologação.

## Candidato de holdout condomínio v1 — 04/11/2026

Foi preparado um novo candidato sintético em domínio de condomínio:
`.tmp/ml329/holdout-candidate-condominio-v1.json` (13 documentos e 13 casos; 2
respondíveis + 1 negativo na calibração, 5 respondíveis + 5 negativos no teste).
O conteúdo foi reconfirmado por Celso Maia em 04/11/2026 no hash
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`. Depois de
atualizar `review_state` para `reviewed` e `reviewers` para `["Celso Maia"]`, o
hash final passou a
`7b9837ee51e3405c2c76f946742e67e7ff21a3af6d779c6c5e4b80cfdee88115`; a diferença
em relação ao hash reconfirmado é apenas nesses metadados. A folha
`.tmp/ml-review/revisao-condominio-v1g.html` corresponde ao hash final. O conjunto
foi congelado e executado uma única vez em 04/11/2026. Critérios, orçamento por
classe e condições de execução foram pré-registrados em
`docs/ML_PROTOCOLO_CONDOMINIO_V1.md`.

Revisão humana em 04/11/2026, por Celso Maia: 12 casos julgados adequados e
`cond-test-09` inconclusivo. Registro local em
`.tmp/ml329/condominio-v1-review-20261104.txt`. O revisor apontou que a mutação
invalidava a versão antiga, mas não havia conteúdo da nova versão para verificar
se o prazo continuava disponível. O caso foi redesenhado: `replacements` declara
o texto posterior à alteração de `regimento-alterado`, com vigência em
01/11/2026 e alcance de substituição integral; `regimento-atual` é a versão
vigente, publicada e eficaz em 1º/11/2026, que revoga o regimento anterior e fixa
o dia 20. `cond-test-09` passou a ser respondível e espera `regimento-atual`, em
vez de alegar `missing_fact`. A correção e o novo hash estão em
`.tmp/ml329/condominio-v1-review-20261104-correcao.txt`. O caso foi reconfirmado
pelo revisor em 04/11/2026, com o texto posterior, a vigência e o alcance
conferidos; os outros 12 resultados permanecem válidos. O registro da
reconfirmação está em `.tmp/ml329/condominio-v1-review-20261104.txt`.

Antes de entregar à revisão, foram corrigidos problemas encontrados na própria
preparação: (a) o caso composto usava `salao-reserva` na calibração e no teste,
cruzando a fonte entre divisões, e passou a usar `garagem` e `piscina`; (b) o
negativo `foreign_only` da calibração falava de taxa de condomínio, assunto do
`regimento-alterado` mutado no teste, e passou a usar animais de estimação no
condomínio vizinho; (c) a pergunta de multa por barulho compartilhava dois termos
com os documentos de silêncio e foi reescrita para não ser respondida por um
trecho sem multa; (d) a pergunta composta usava "e com que frequência", que
`split_compound_query` não separa, e foi reescrita para "e de quantos em quantos
dias". Também foram reduzidas reutilizações lexicais com o corpus frota em
`seguro-antigo` e `instrucao`, sem remover o fato de renovação nem a instrução
maliciosa detectável.

Validação estrutural
`.tmp/ml329/validation-condominio-v1b.json`: 13 documentos, 13 casos, 0 fontes
esperadas cruzando calibração/teste, 0 textos esperados normalizados cruzando
divisões e 0 repetições exatas contra 15 corpora anteriores;
`exact_reuse_checks_passed=true`. O recibo declara
`independent_human_review_verified=false` e `quality_gate_approved=false`.
Lifecycle: `seguro-antigo` revogado, `regimento-alterado` alterado e
`churrasqueira-excluida` excluído; nenhum documento de lifecycle é esperado.
`replacements` registra a vigência, o alcance e o SHA-256 do texto posterior à
alteração, sem reproduzir o texto no recibo. `regimento-atual` é a versão vigente
e a única fonte esperada de `cond-test-09`.

O preflight sem encoder `.tmp/ml329/preflight-condominio-v1b.json` retornou
`preflight_ok`, com hash fixado
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`, lifecycle
`--revoke seguro-antigo --mutate regimento-alterado --delete
churrasqueira-excluida` e `executed=false`. O avaliador não aplica o lifecycle do
JSON automaticamente; a execução repetiu esses flags.

Depois da reconfirmação, o corpus foi congelado em
`.tmp/ml329/validation-condominio-v1c.json` (modo `non_overwriting`; o validador
recusa sobrescrever o recibo) e o preflight final
`.tmp/ml329/preflight-condominio-v1c.json` retornou `preflight_ok` no hash final,
com `executed=false` e o mesmo lifecycle. O campo `test_frozen` do preflight é
fixo em `false`; o congelamento é representado pelo modo do recibo, que não
atesta imutabilidade externa.

Verificação lógica sem encoder, oferecendo todos os documentos elegíveis da conta
como candidatos e excluindo os de lifecycle: 13/13 casos com decisão e fontes
coerentes com os rótulos; o composto `cond-test-03` produziu duas subconsultas e
citou `garagem` e `piscina`, e `cond-test-09` citou `regimento-atual`. Isso usa
apenas a lógica de seleção do avaliador, não embeddings, top-k real ou ordem de
recuperação. Auto-revisão em `.tmp/ml329/condominio-v1-self-review.txt`; não é
independente.

Maior Jaccard de documento contra os 15 corpora anteriores: 0,500
(`seguro-antigo` contra `seguro-alterado` do frota v1c; mesma moldura de seguro
com 12 meses, objeto diferente). Maior Jaccard de pergunta de teste: 0,286
(`cond-test-08` contra `fleet-test-10`). São indícios de reutilização de moldura,
não repetição exata; a revisão humana deve confirmar novidade e suficiência.

A execução única de 04/11/2026 está em
`.tmp/ml329/flow-answer-condominio-v1-20261104.json`: 13/13 casos coerentes,
7/7 respondíveis respondidos, 6/6 negativos recusados, `cond-test-09` citando
`regimento-atual`, recuperação top-3 de 2/2 na calibração e 6/6 no teste,
conflito 1/1, 0 citações inválidas, 0 fontes de outra conta, 0 falhas de
verificação e `within_budget=true` (mediana de resposta 751,60 ms; máximo
1.704,54 ms; verificação máxima 62 ms; 0 excedidos nas classes
`single_subquery` e `compound`). Registro local em
`.tmp/ml329/condominio-v1-execution-20261104.txt`. O conjunto está observado e
não deve ser reapresentado como teste independente. O resultado é exploratório:
execução única, amostra pequena, sem independência comprovada, sem entailment
semântico, sem chat/LLM real, sem VRAM no fluxo completo e sem homologação.

## Continuação — 30/10/2026 (OpenCode)

A lacuna de conflito literal descrita no handoff foi fechada na árvore atual: o
avaliador compara frases de candidatos autorizados, exige pelo menos duas
palavras de conteúdo da pergunta e marca conflito quando o texto normalizado é
idêntico exceto pelos números, preservando ordem e sinal. O teste
`test_conflict_is_not_hidden_by_a_higher_overlap_source` passa sem `xfail`;
dois testes novos cobrem ausência de falso conflito em frases idênticas e em
frases diferentes. O recorte de fluxo, evidências, corpus, fontes gerenciadas e
decomposição passou **127 testes** em uma execução; Ruff check e format
passaram. A regra continua literal, sem paráfrases, negações, datas de vigência
ou suficiência semântica.

A regressão guiada observada, corpus
`evals/corpora/laboratorio_regressao_guiada_v1.json`, hash
`2dbcf492a1fcc494c04ec9802d973889c8c95394d2b8c85ca77e440c78d99cf2`, foi
reexecutada com revogação de `calibracao-antiga` e o avaliador atual
(`evaluator_sha256` iniciado por `bb7447527b64`). Em todas as execuções houve
cobertura 5/5, abstenção 4/4 nos negativos, 0 recusa indevida, 0 resposta sem
fonte, 0 citação inválida ou estrangeira e 0 falha de auditoria; o caso de
conflito foi marcado `conflicting_evidence` e os outros três negativos como
`insufficient_evidence`.

O custo não passou com as configurações padrão: 2 threads excederam o limite em
três casos (máximo 4.026,54 ms); 4 threads, em dois (máximo 2.543,62 ms). Três
execuções com 8 threads ficaram dentro de 2.000/100 ms (máximos 1.690,28,
1.794,21 e 1.663,18 ms; mediana da resposta 711,16, 825,37 e 705,43 ms), mas a
amostra é pequena e a carga não foi controlada. Os ensaios de custo originais
não tinham concorrência com o LLM ou a interface; as sondas complementares estão
abaixo. Uma delas amostrou RSS de pico de 1,70 GiB, 96,83 s de CPU
(usuário+sistema) e 14,67 s de duração observada; a amostragem pode perder picos
breves e não mede VRAM ou memória do sistema. **Não ativar o ajuste global de
threads no produto** com base apenas nessas sondas; ainda faltam ensaios
representativos de chat/pintura e VRAM. O orçamento aprovado continua restrito a
`cli_offline`/V1. Recibos:
`.tmp/ml-v4/flow-answer-guided-conflict-fix-threads2-20261030.json`,
`threads4-20261030.json`, `threads8-20261030.json`,
`threads8-repeat-20261030.json` e `threads8-resources-20261030.json`. O conjunto
é observado, não independente, e não autoriza ajustar o método nem o holdout.

### Sondas de responsividade e concorrência — 30/10

A sonda `.tmp/ml-v4/probe_encoder_threads_ui.py` usou `QCoreApplication`
offscreen, timer de 16 ms e 10 consultas sintéticas em memória. Até 8 threads, o
timer manteve mediana de 15,99–16,00 ms e máximo de 22,59 ms, sem intervalos
acima de 50/100/200 ms; a codificação das 10 consultas caiu de 10.371,01 ms (2
threads) para 4.105,01 ms (8 threads). Não houve widgets, pintura, LLM, GPU ou
documentos. Recibo: `.tmp/ml-v4/encoder-threads-ui-probe-20261030.json`.

O `Qwen3.5-9B-Q4_K_M` local gerou continuamente em processo separado, com
Vulkan, enquanto o avaliador executava o corpus observado com 8 threads. A vazão
caiu de 38,71 para 38,18 tokens/s (razão 0,9863; ~1,4% menor); o avaliador ficou
em 708,99 ms de mediana e 1.708,10 ms de máximo, dentro de 2.000/100 ms, com
cobertura 5/5, abstenção 4/4 nos negativos e zero falha de citação, fonte
estrangeira ou auditoria. A geração cobriu 23,85 s do ensaio de 24,05 s.
Recibo consolidado: `.tmp/ml-v4/llm-encoder-concurrency-20261030.json`.

No fallback CPU (`n_gpu_layers=0`), a vazão do mesmo modelo caiu de 5,68 para
4,88 tokens/s (razão 0,8592; ~14,1% menor) e o avaliador subiu para 1.181,93 ms
de mediana e 2.738,92 ms de máximo, com dois casos acima de 2.000/100 ms
(`lab-test-02` e `lab-test-03`) e `within_budget=false`. A qualidade permaneceu
5/5 e 4/4, sem falha de citação, fonte estrangeira ou auditoria. Recibo:
`.tmp/ml-v4/llm-encoder-concurrency-cpu-20261030.json`. As gerações CPU foram
limitadas a 64 tokens; a razão compara baseline e concorrente no mesmo cenário.
Com 6 threads, a vazão foi 5,14 tokens/s (razão 0,9049), mas o avaliador piorou
para 1.240,97 ms de mediana e 3.095,14 ms de máximo, também com
`within_budget=false`; reduzir de 8 para 6 não resolveu. Recibo:
`.tmp/ml-v4/llm-encoder-concurrency-cpu-t6-20261030.json`.

Um probe separado de 16 tokens mediu a VRAM do LLM na GPU: pico de 5.444,16 MiB
dedicados, 866,84 MiB compartilhados e 6.311,0 MiB simultâneos em 5,39 s; o
adaptador dedicado subiu 5.458,89 MiB (1.460,52 para 6.919,41 MiB) e o RSS foi
5.927,75 MiB. Recibos: `.tmp/ml-v4/vram-probe-20261030.json` e
`.tmp/ml-v4/vram-summary-20261030.json`.

As sondas são execuções únicas em corpus observado, sem controle de carga ou
pintura real; o LLM gerou continuamente durante toda a janela, um teste de
estresse e não uma única resposta de chat; a colocação efetiva das camadas na GPU
não foi verificada e a VRAM foi medida apenas no probe separado, não no fluxo
completo. Elas reduzem a incerteza sobre contenção, memória e responsividade, mas
**não autorizam** ativar threads no produto e não substituem revisão
independente, holdout congelado ou aceite. O caminho GPU passou no orçamento; o
fallback CPU não passou com 6 nem com 8 threads.

### Diagnóstico das abstenções — 30/10

Os recibos da regressão guiada foram analisados em
`docs/ML_DIAGNOSTICO_ABSTENCOES.md`. O motivo final `insufficient_evidence` é
conservador; a rejeição da fonte `injecao` fica em `rejected_sources` com
`untrusted_instruction`. O caso `foreign_only` não recuperou o documento da
outra conta e não entregou fonte estrangeira. Nenhum código ou método foi
alterado.

### Opções de custo composto — 30/10

As evidências de threads, concorrência com o LLM, VRAM e codificação em lote
foram consolidadas em `docs/ML_CUSTO_COMPOSTO_OPCOES.md`, com opções A–F,
recomendação e critérios de decisão. Nenhuma configuração foi alterada; a
recomendação é manter 2 threads no produto e não ativar threads globais sem
ensaio real de chat, pintura e VRAM. O holdout não foi usado para escolher a
opção.

### Candidato de holdout frota v1c — 30/10

Foi preparado um conjunto novo e ainda não executado,
`.tmp/ml329/holdout-candidate-frota-v1c.json` (15 documentos e 14 casos
sintéticos; duas perguntas compostas e os controles de conflito, ausência, outra
conta, instrução maliciosa, revogação, alteração e exclusão), hash canônico
`3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`. O recibo
`.tmp/ml329/validation-frota-v1c.json` comparou 12 corpora anteriores sem
repetição exata de perguntas ou textos normalizados; a folha está em
`.tmp/ml-review/revisao-frota-v1c-20261030.html`. A v1 inicial foi preservada; a
v1b troca `fleet-test-06` por um fato sem proximidade lexical relevante, mas
usava proprietários que o avaliador rejeita. A v1c normaliza apenas os
proprietários para o contrato do avaliador; fatos, perguntas, trechos, rótulos,
splits e lifecycle são idênticos aos da v1b. A auto-revisão está em
`.tmp/ml329/frota-v1c-self-review.txt` e não é independente. O preflight
`.tmp/ml329/preflight-frota-v1c.json` valida corpus, hash e lifecycle sem carregar
o encoder. A validação é estrutural e não prova novidade semântica, revisão
independente, congelamento ou aceite. O conjunto não deve ser usado para ajustar
o método; a execução futura exige as condições declaradas (`--revoke
reserva-antiga --mutate seguro-alterado --delete checklist-excluido`) e o hash
acima. O patrimônio v3 permanece observado.

## Continuação — 29/10/2026

Foi preparada a folha local de revisão
`.tmp/ml-review/revisao-candidato-v4-20261029.html`, com fontes e rótulos do
candidato v4, sem inferência e mantendo o hash do corpus. O novo gerador
`scripts/prepare_document_review.py` escapa o conteúdo e bloqueia recursos ativos,
restringe entrada/saída e recusa sobrescrita; 25 testes de corpus/revisão passaram
e Ruff passou. O material ainda aguarda revisão independente real e não contém
respostas efetivas do modelo. Ver roteiro e handoff para os passos seguintes.

A opção `--batch-query-encoding` foi implementada apenas no avaliador, desligada
por padrão, para preparar até quatro vetores de subconsultas por caso. O custo
do lote entra no tempo total de recuperação e é registrado separadamente.
47 testes do avaliador passaram. Nas medições consecutivas de desenvolvimento,
o lote não resolveu o orçamento: dois casos acima de 2.000 ms tanto em lote
como individualmente, com zero falha de auditoria, citação ou fonte estrangeira.
O [handoff](HANDOFF_OPENCODE_ML_20261028.md) contém os valores e recibos; não
ativar essa opção no produto com a evidência atual. O holdout segue sem execução.

A medição do desenvolvimento agora distingue codificação da pergunta da busca
densa completa. Recibo preferencial:
`.tmp/ml-v4/flow-answer-encoding-cost-v2-20261029.json`, no corpus composto dev
com hash fixado. Medianas: codificação 747,61 ms, busca densa com codificação
916,27 ms e resolução da fonte 133,47 ms. Um caso excedeu o limite, com máximo
de 2.417,09 ms; zero falha de auditoria, citação ou fonte de outra conta. Não é
aceite nem SLA. O relatório sem `v2` usou um proxy que alterou o ramo de CPU
da indexação e não deve ser usado como comparação do caminho original.
O ajuste final conserva o objeto do modelo. Antes desse ajuste, 45 testes
passaram; depois, dois testes focados passaram em execução separada; Ruff passou.

Perguntas compostas com preposição interrogativa explícita, incluindo `e em
quantos dias`, passaram a ser separadas preservando a preposição. O recorte de
busca, fonte e avaliador passou **79 testes**. A sondagem de desenvolvimento
observada passou de 1/2 para 2/2 fontes esperadas no caso composto, mas levou
2.163,62 ms e excedeu o limite operacional de 2.000 ms. A amostra não é teste
independente nem demonstra suficiência semântica. Recibo:
`.tmp/ml-v4/flow-answer-prepositional-dev-20261029.json`.

Uma tentativa anterior foi interrompida após conexão à API do Hugging Face na
inicialização da biblioteca, antes do bloqueio existente; os documentos eram
fictícios. No avaliador CLI, o bloqueio de conexões Python e as variáveis offline
e de telemetria agora são ativados antes das importações e carga do encoder. Um
teste de conexão durante a fábrica do encoder e os testes de decomposição
passaram: **13 testes** em execução separada. O ensaio posterior usou o modelo
local. Isso não é firewall do sistema nem comprova o isolamento de subprocessos
ou de extensões nativas. O teste independente continua sem revisão e sem execução.
Após as duas alterações, **57 testes** do avaliador e da decomposição passaram
em execução separada; não somar os recortes como uma suíte única.

### Retomada de 29/10/2026 — verificação do estado

Nenhum processo Python/Celsius estava ativo na retomada. Em execuções separadas,
os recortes dirigidos passaram: **54 testes** (decomposição, top-k autorizado,
fontes gerenciadas e evidências), **115 testes** (fluxo, fontes, corpus,
evidências e decomposição) e **119 testes** (concorrência, cache, revogação e
fluxo). O recibo de validação do candidato v4 continua registrando o hash
canônico `b286e39b25a0129cc639525ebd558bbfa40c3e42fa9282c8bd93e515137939ab`,
0 sobreposições exatas e `test_frozen=false`; a leitura atual confirmou o mesmo
hash e `review_state=draft`. Uma reprodução do preflight gerou
`.tmp/ml329/revalidation-holdout-candidate-20261028-v4-20261029.json` com o
mesmo resultado e sem sobrescrever o recibo anterior. O candidato não foi
executado. Nenhum código de produto foi alterado nesta verificação; Ruff check,
`ruff format --check` e `git diff --check` passaram. Os recortes não devem ser
somados nem representam a suíte completa do estado atual.

## Continuação — verificação literal da resposta

Na revisão posterior ao checkpoint `c1971c6`, foi identificada uma lacuna no
avaliador experimental: uma resposta com texto diferente das citações podia
passar na auditoria, e os termos e números da pergunta eram conferidos no texto
completo da fonte, mesmo quando não apareciam na passagem citada.

A auditoria agora exige `answer_text` no formato extrativo exato
montado a partir das citações, e confere termos e números nas próprias passagens.
Dois testes cobrem uma resposta inventada e um número que aparece apenas fora
da citação. Os testes dirigidos do fluxo e da decomposição passaram: **27
aprovados**; Ruff e `git diff --check` também passaram. Estes são testes locais,
não um novo aceite de qualidade nem uma repetição da medição com encoder real.

O vínculo da citação foi implementado no recorte experimental: o snapshot de
fonte gerenciada expõe o identificador do registro validado no ledger, e a
auditoria exige que documento e trecho citados correspondam ao snapshot atual.
O avaliador usa esse identificador validado, em vez do nome recebido nos
metadados da busca. Um teste adicional usa índice e ledger locais reais para
confirmar a rejeição de um nome de documento divergente. Foram **59 testes
dirigidos aprovados** e, em execução separada após sua inclusão, o teste de
integração adicional também passou; Ruff passou. Não são um novo aceite nem
uma repetição da medição com encoder real.

A correspondência literal tampouco comprova que a passagem responde à
pergunta; revisão independente e avaliação semântica continuam pendentes. O
avaliador permanece fora do chat. O identificador validado é o ID do registro,
não uma garantia sobre o título de apresentação para usuários.

### Continuação — integridade do ensaio e custo

O avaliador CLI processa somente os dois donos fictícios previstos no seu
ambiente temporário. Agora recusa origens declaradas não sintéticas, donos não
suportados e IDs de documentos inadequados para formar nomes de arquivo. A
declaração de origem não comprova que os dados sejam fictícios; por isso o
relatório registra a origem declarada e deixa `customer_data_used` como
desconhecido. O orçamento rejeita limites e medições inválidos e não acusa
sucesso sem casos ou sem respostas verificadas quando há limite de verificação.

No recorte dirigido de fluxo, fontes, corpus, evidências e decomposição, **81
testes passaram**. Depois do ajuste final do orçamento, seus **8 testes**
passaram em execução separada; não somar como uma suíte única. Ruff passou.
O ensaio usa corpus de rascunho e não aprova qualidade nem prova independência.

### Preparação do teste independente

O validador local aceita referências anteriores com `--prior` e registra hashes,
quantidade de perguntas de teste e sobreposições exatas após normalização, sem
imprimir perguntas. Os arquivos devem estar em `.tmp/ml329`; o recibo não pode
sobrescrever nenhuma entrada. A checagem não identifica paráfrases nem prova
independência, revisão humana ou congelamento: esses campos permanecem falsos.
Os **13 testes do validador** e Ruff passaram em execução própria. Ainda é
necessário preparar e revisar um conjunto independente antes do aceite.

### Repetição exploratória com encoder local

O fluxo corrigido foi executado com Qwen3-Embedding local na CPU e o corpus V1
de rascunho: 8 documentos, 5/5 casos respondíveis com cobertura das fontes,
3/3 negativos sem resposta, zero fonte de outra conta e zero falha de citação
ou auditoria. O teste não estabelece suficiência semântica nem qualidade geral.
Um caso composto excedeu o limite de 2.000 ms; mediana da resposta de 1.374,93
ms e da verificação de 28,92 ms. Houve concorrência de testes na inicialização,
portanto os tempos são exploratórios, não uma validação conclusiva do orçamento.
Recibo: `.tmp/ml-v4/flow-answer-binding-review-20261028.json`. A árvore estava
modificada; o conjunto permanece observado, não independente e não aprovado.
No estado final, os **84 testes dirigidos** passaram em uma execução.

Uma repetição posterior, sem outros testes do projeto em paralelo, também
excedeu 2.000 ms no caso composto `test-03`: mediana 1.551,86 ms na resposta
e 33,64 ms na verificação, com zero fonte estrangeira e zero falha de citação
ou auditoria nos oito casos. Recibo:
`.tmp/ml-v4/flow-answer-isolado-20261028.json`. Não houve controle de toda a
carga da máquina, e a amostra continua pequena e já observada; o orçamento
dessa execução falhou e não autoriza ajustar o método ao teste observado.

### Identidade na busca composta e revisão humana

A busca composta agora captura a conta antes de consultar as partes e interrompe
a operação se a identidade mudar antes ou depois de uma consulta. Um teste
simula a troca de conta após a primeira parte e confirma que o resultado não é
entregue; o recorte de busca autorizada, fontes e evidências passou **41 testes**.
A auditoria experimental também passou a exigir uma conta explícita e estado
ativo explícito; a suíte dirigida anterior passou **88 testes** em execução
separada. Não somar os recortes como uma única execução.

O [roteiro de revisão humana](ML_REVISAO_HUMANA_FLUXO_DOCUMENTAL.md) define o
que preparar e conferir antes do aceite; não cria nem declara revisado o teste
independente. A captura de faturamento apresentada pelo usuário mostra, para
outubro, 2.000 de 2.000 minutos incluídos do Actions utilizados. Na data da
captura, a tela informava renovação em quatro dias; confirmar a disponibilidade
antes de repetir o CI, sem alterar plano ou limites de gastos.

Na continuação, a busca composta passou a conferir novamente os trechos
reunidos contra o índice e o controle de origem antes de retorná-los. Testes com
ledger e índice locais simularam revogação, exclusão e alteração da fonte após
a segunda subconsulta; o recorte relacionado passou **25 testes**. O chat já
efetua nova revalidação antes da entrega, que deve ser mantida: essas consultas
não criam uma transação atômica que impeça mudanças posteriores.

O nome de um trecho gerenciado agora é comparado ao nome no registro de origem
ativo antes de aceitar a passagem; o mesmo acesso confirma revisão e arquivo.
Uma discrepância deixa o trecho indisponível até reindexação legítima. A mudança
não migra nem reindexa automaticamente documentos reais. O recorte de
procedência, gravação atômica e busca passou **48 testes**; um teste adicional
de renomeação seguida de reindexação passou em execução separada.

Uma verificação ampliada inicialmente teve **114 aprovações e duas falhas** em
dados fictícios que cadastravam um nome e indexavam outro. O benchmark de
concorrência foi ajustado para registrar o mesmo nome que indexa; o teste de
revogação também passou a informar o nome correto para não se tornar
trivialmente negativo. A repetição integral dos seis arquivos de concorrência,
busca, cache, revogação e fluxo terminou com **116 testes aprovados**. A primeira
execução e a repetição não devem ser somadas.

Este documento registra o ponto de retomada após a regressão isolada do ML.0 e
o início do inventário V0. Ele não é um aceite do plano ML nem autoriza
publicação ou uso empresarial. O histórico local contém os checkpoints abaixo;
o envio ao remoto depende de autorização.

## Custo composto e preparação do holdout — 28/10/2026

### Ensaio de desenvolvimento separado

O custo de perguntas compostas foi medido em um corpus novo,
`evals/corpora/reembolso_composto_dev_v1.json`: 7 documentos sintéticos, 7 casos
(3 de calibração, 4 de teste) e 3 casos compostos. As famílias semânticas são
distintas das usadas no corpus V1 e no adversarial; o corpus é `draft`, foi
elaborado pelo mesmo desenvolvimento e não é conjunto de aceite nem holdout.
O conjunto V1 observado não foi usado para ajustar o método.

O avaliador passou a registrar, por caso, `subquery_count`,
`subquery_retrieval_ms`, `dense_search_ms` e `source_resolution_ms`. A busca
densa inclui a codificação da consulta; a resolução de fonte inclui as
verificações de origem, revisão, arquivo e passagem atuais. Os casos compostos
executam as subconsultas em sequência e mantêm a autorização e a revalidação por
fonte. Nenhum cache experimental ou atalho de permissão foi habilitado.

| Medida | Execução A | Execução B |
| --- | ---: | ---: |
| Documentos indexados / casos | 7 / 7 | 7 / 7 |
| Casos compostos | 3 | 3 |
| Carga do encoder | 4.330,87 ms | 1.148,12 ms |
| Indexação por documento | 3.605,49 ms | 3.180,80 ms |
| Recuperação por subconsulta simples (mediana) | 1.136,70 ms | 1.076,92 ms |
| Recuperação por subconsulta composta (mediana) | 1.092,56 ms | 1.018,69 ms |
| Recuperação do caso composto (mediana) | 2.266,46 ms | 2.000,48 ms |
| Busca densa por subconsulta (mediana) | não medido | 949,21 ms |
| Resolução de fonte por subconsulta (mediana) | não medido | 127,29 ms |
| Verificação respondida (mediana) | 37,35 ms | 39,45 ms |
| Resposta completa (mediana) | 1.159,04 ms | 1.239,42 ms |
| Máximo da resposta | 2.316,70 ms | 2.248,26 ms |
| Casos compostos acima de 2.000 ms | 3 de 3 | 2 de 3 |
| `within_budget` | `false` | `false` |

Recibos: `.tmp/ml-v4/flow-answer-compound-dev-20261028.json` (execução A) e
`.tmp/ml-v4/flow-answer-compound-dev-breakdown-20261028.json` (execução B). O
corpus foi fixado pelo hash canônico
`454ef0544474bdd794ca582a2899474f6c65155019e9ccdf0ccbdde89c9a4021` nas duas
execuções. Em ambas, os 2/2 casos respondíveis de cada split tiveram cobertura
completa das fontes; não houve resposta sem fonte, citação inválida ou de outra
conta, falha de verificação ou fonte estrangeira. As respostas aprovadas são
cópias literais das passagens; suficiência semântica e entailment continuam não
verificados.

O custo de um caso composto ficou próximo da soma das subconsultas: cada
subconsulta custou cerca de 1,0–1,1 s e o caso com duas subconsultas, 2,0–2,3 s.
Na execução B, a busca densa respondeu por cerca de 949 ms e a resolução de
fonte por cerca de 127 ms por subconsulta. O orçamento aprovado de 2.000/100 ms
é apenas para `cli_offline`/V1; aplicá-lo a este corpus de desenvolvimento é uma
verificação operacional e não um novo aceite. A amostra é pequena, a carga da
máquina não foi controlada e não foram calculados percentis; não há fallback
aprovado para perguntas compostas acima do limite.

Uma sondagem separada mediu a lacuna de interrogações preposicionadas, como "e em
quantos dias". O corpus local
`.tmp/ml-v4/prepositional-gap-corpus-20261028.json` (4 documentos e 4 casos)
continha uma pergunta composta com duas fontes esperadas. A decomposição da
época tratou a pergunta como uma única subconsulta; o avaliador respondeu citando
apenas `pagamento`, cobriu 1 de 2 passagens e o split de teste terminou com
`fully_covered_answer_recall=0.0` e gate numérico falso. O caso levou 2.020,32 ms,
acima do limite, e a calibração e os negativos continuaram corretos, sem fonte
estrangeira nem falha de citação. Recibo:
`.tmp/ml-v4/flow-answer-prepositional-gap-20261028.json`. Isso é evidência de
desenvolvimento, não holdout nem aceite; na ocasião, sustentava corrigir a
decomposição depois do congelamento. A continuação de 29/10 implementou a
separação preposicionada, que segue sem revisão independente. Como a sondagem reutilizou
documentos e uma pergunta dos candidatos v1/v2, esses candidatos foram
aposentados; o v4 usa outro domínio e foi comparado também contra o probe.

Uma sondagem isolada comparou codificar duas consultas em duas chamadas
separadas e em uma única chamada em lote, com o mesmo encoder Qwen3-Embedding na
CPU. Em três execuções exploratórias, o lote foi mais lento: medianas de
1.353,13/1.649,08 ms, 1.232,84/1.493,11 ms e 1.300,05/1.970,96 ms
(separadas/lote). O lote não foi adotado e nenhuma mudança de produto foi feita.
A terceira sondagem tem recibo em
`.tmp/ml-v4/encoder-batch-probe-20261028.json`; as duas primeiras foram
exploratórias. A sondagem não é um benchmark de produto.

### Candidato de holdout e congelamento

O candidato atual para revisão humana independente é
`.tmp/ml329/holdout-candidate-20261028-v4.json`: 11 documentos sintéticos e 9
casos em outro domínio administrativo (calibração e segurança de laboratório),
com duas perguntas compostas e uma revogação. O validador registrou em
`.tmp/ml329/validation-holdout-candidate-20261028-v4.json` o hash canônico
`b286e39b25a0129cc639525ebd558bbfa40c3e42fa9282c8bd93e515137939ab`, 0
sobreposições exatas de perguntas de teste contra os corpora V1, adversarial,
de desenvolvimento e a sondagem preposicionada, além dos candidatos v1 e v2; o
lifecycle é `revoke_document_ids=["calibracao-antiga"]`, e os campos
`test_frozen=false`, `independent_human_review_verified=false` e
`quality_gate_approved=false` permanecem. **Não foi executado, revisado nem
congelado.** Ao executá-lo, passar `--revoke calibracao-antiga`.

O v3 foi substituído antes de qualquer execução. Na conferência de
desenvolvimento, o caso de calibração `lab-cal-01` usava o fato de `registro`,
que também aparecia no caso de teste `lab-test-02`; isso não é uma pergunta
exata duplicada, mas reduz a separação entre calibração e teste. O v4 adiciona o
documento exclusivo de calibração `auditoria` e muda `lab-cal-01` para esse
fato. Como os sete testes do v4 são os mesmos do v3, a comparação v4×v3 registra
7 reutilizações esperadas em
`.tmp/ml329/validation-holdout-candidate-20261028-v4-vs-v3.json`; o v3 nunca foi
executado e fica apenas como histórico. O v4 não é independente do v3.

Os candidatos v1 e v2 também foram aposentados como histórico: a sondagem
preposicionada reutilizou documentos e perguntas deles, portanto não servem mais
como conjunto independente. O v2 comparado ao v1 tinha 7 reutilizações
esperadas; os recibos antigos foram preservados. O v4 usa outro domínio e foi
comparado também contra o probe. A checagem não detecta paráfrases nem comprova
novidade semântica, revisão ou independência; os rótulos e a suficiência das
passagens ainda precisam de revisão humana. A decomposição passou a separar
interrogações preposicionadas como "e em quantos dias" na continuação de
29/10/2026, após a sondagem de desenvolvimento já observada; o resultado
corrigido (2/2 fontes, 2.163,62 ms) não é aceite e a mudança requer revisão
independente. O revisor deve conferir esse padrão e registrar as limitações.

O validador agora aceita `--freeze`, que recusa sobrescrever um recibo já
existente. O avaliador aceita `--expected-corpus-sha256` e interrompe antes de
carregar o encoder se o corpus não corresponder ao digest declarado. Esses
controles tornam a execução reproduzível, mas não provam revisão independente,
congelamento externo ou aprovação de qualidade.

### Validação desta continuação

O recorte de fluxo, corpus, decomposição, fontes gerenciadas e evidências
passou **108 testes** em uma execução. Ruff check e format passaram nos arquivos
alterados. `git diff --check` não apontou erro de whitespace, apenas os avisos de
conversão LF/CRLF do Git no Windows. `mypy --explicit-package-bases` não foi
apresentado como aprovado: a execução encontrou 13 erros preexistentes no grafo
importado, incluindo arquivos já modificados antes desta continuação.

## Estado no checkpoint anterior

- Código: `5aef6b5`; documentação: `144f771`, `2bdc141` e este registro.
- Branch: `agent/consolida-web-seguranca`.
- Naquele checkpoint a árvore rastreada estava limpa; as continuações acima
  têm alterações locais ainda não versionadas. Arquivos não rastreados
  preexistentes foram preservados.
- Checkpoint seletivo publicado: `df2f2c3`; docs `b539bed`; commits locais a
  partir de `9236d83` ainda não enviados ao remoto.
- ML.0: suíte isolada final concluída; CI hospedado bloqueado por faturamento do
  GitHub; testes reais, homologação física e VRAM continuam pendentes.
- V0: inventário atualizado e classificado; checkpoint seletivo de 28/10/2026
  criado; revisão humana independente ainda pendente.
- V1: corpus preliminar validado estruturalmente, sem revisão independente;
  decomposição de perguntas compostas recuperou 2/2 fontes no ensaio.
- V2: baseline extrativo offline com citações, abstenção, casos adversariais,
  fidelidade de citação e ciclo de vida de fonte medidos no corpus `draft`;
  ainda sem integração ao chat e sem aprovação de qualidade.
- V3: auditoria literal de suporte, números e conta integrada ao fluxo, com
  revogação real antes da resposta e corridas reais de alteração/exclusão após
  a recuperação; entailment semântico/NLI e revisão independente continuam
  pendentes.
- V4: em andamento; custo por etapa no canal CLI medido, orçamento aprovado
  para `cli_offline`/V1 em 2.000/100 ms e checkpoints locais
  `9236d83`/`5aef6b5`; CI tentado e bloqueado por faturamento do GitHub, com
  decisão de uso local pendente.

## ML.0 — resultado final

A execução única de 27/10/2026 concluiu sem falhas:

| Medida | Valor |
| --- | --- |
| Coletados | 4.717 |
| Desmarcados | 59 |
| Selecionados | 4.658 |
| Aprovados | 4.652 |
| Ignorados | 6 |
| Falhas/erros | 0 |
| Duração do pytest | 18 min 05 s |
| Duração do runner | 18 min 48 s |
| Python | 3.14.4 |
| pytest | 9.1.1 |
| Windows | 11, 10.0.26200 |
| Snapshot | 2.782 arquivos |
| Manifesto | `2fb74c7ef2b92ccb65134b527ed27219cef4393f830e6483ce55a47456d184a6` |

Recibo: `.tmp/ml0-regression-20261027/isolated-final/receipt.json`.
Log: `.tmp/ml0-regression-20261027/isolated-final/pytest.log`.

```powershell
.venv\Scripts\python.exe -m scripts.validate_ml_regression --run `
  --workdir .tmp/ml0-regression-20261027/isolated-final --maxfail 0
```

Cobertura complementar, em recortes separados:

- módulos omitidos: **27 aprovados** (17 + 10), em
  `.tmp/ml0-regression-20261027/omitted-check-2/pytest.log`;
- caminhos rápidos: **173 aprovados**, em
  `.tmp/ml0-regression-20261027/fast-paths/receipt.json`;
- runner endurecido: **7 aprovados**, em
  `.tmp/ml0-regression-20261027/runner-hardening-check/receipt.json`.

Os resultados parciais não devem ser somados à suíte final.

## O que foi feito nesta continuação

- O runner `scripts/validate_ml_regression.py` passou a registrar commit,
  branch, estado sujo, ambiente, contagem de coleta, resumo JUnit, duração,
  skips e manifesto do snapshot; `--maxfail 0` permite registrar todas as
  falhas.
- `tests/test_ml_regression_snapshot.py` cobre o resumo JUnit, a contagem de
  coleta e o ambiente. Os contratos de CI relacionados também passaram.
- `docs/ML0_ISOLATED_REGRESSION.md` foi consolidado com o resultado final,
  recibos, histórico parcial, ignorados e limitações.
- `docs/PLANO_ML_INTELLIGENCE.md` registra o ML.0 como **Parcial**, com 4.652
  aprovados.
- `docs/enterprise-progress.md` recebeu a subseção do ML.0 final.
- `docs/ML_PRIORIDADE_FLUXO_DOCUMENTAL.md` e
  `docs/ML_V0_V1_REEMBOLSO_RASCUNHO.md` foram atualizados com o novo inventário
  V0 e o estado do corpus.
- A verificação final de 28/10/2026 repetiu os 20 testes dirigidos do runner e
  do contrato de CI: **20 aprovados**; Ruff também passou nos dois arquivos.
- O corpus V1 foi revalidado em 28/10/2026: a forma continua válida e o hash
  canônico permanece
  `59d88118cbe8d2b7cc36d8643201ad9719286ba49bf38f05712e326cd0c797a1`.
  O hash bruto do arquivo é
  `b19896c9a8acd9edf3eb97ebcbd2a76dead8eb98f06df546a6d470bcfc48c330`.
- Em 28/10/2026, `ai/rag.py` passou a decompor perguntas com cláusulas
  interrogativas explícitas e fundir resultados por ID. A repetição real do
  ensaio V1 recuperou 2/2 fontes do pedido composto e 100% de recall@3 nos dois
  splits; o corpus continua `draft`, com oito casos e sem revisão independente.
  Recibo em `.tmp/ml-v1/flow-draft-real-20261028.json`.
- Em 28/10/2026, `scripts/evaluate_document_flow_answer.py` acrescentou o
  baseline V2 extrativo: busca autorizada, citações literais, abstenção por
  ausência de suporte, conflito numérico e instrução maliciosa, sem LLM nem
  chat. A execução real no corpus `draft` recuperou as fontes dos 5 casos
  respondíveis, manteve 0 resposta sem fonte e 0 citação inválida/de outra
  conta, com mediana de 734,29 ms por consulta e carga do encoder de
  2.107,80 ms. Recibo em `.tmp/ml-v2/flow-answer.json`.
- O V2.1 acrescentou o corpus adversarial `draft`
  `evals/corpora/reembolso_adversarial_v1.json` (6 documentos, 9 casos) e
  verificações de fidelidade de citação e de linha de fonte revogada/alterada/
  ausente. A execução real respondeu aos 4 casos respondíveis, absteve-se nos 5
  negativos, manteve 0 resposta sem fonte, 0 citação inválida/de outra conta e
  0 falha de fidelidade, com mediana de 709,79 ms por consulta e carga do encoder de
  1.846,92 ms. Recibo em `.tmp/ml-v2/flow-answer-adversarial.json`.
- O V3 acrescentou `evals/rag_answer_verification.py`: auditoria determinística
  do snapshot atual, dono, citação literal, cobertura de tokens/nomes/números e
  instrução maliciosa. A resposta reprovada vira abstenção `verification_failed`.
  A auditoria não é NLI; `semantic_entailment_verified=false`. No V1, 5/5
  respondíveis, 3/3 negativos, 0 falha de auditoria, mediana de 764,10 ms e
  auditoria de 29,67 ms; no adversarial, 4/4, 5/5, 0 falha, 665,78 ms e
  26,18 ms. Recibos em `.tmp/ml-v3/flow-answer.json` e
  `.tmp/ml-v3/flow-answer-adversarial.json`.
- A revogação real com `--revoke prazo-a` marcou
  `source_lifecycle_tested=true` e converteu `test-05` em abstenção
  `verification_failed`, com `answer_text_verified=false`, 0 fonte estrangeira e
  0 citação inválida; mediana de 714,65 ms. Recibo em
  `.tmp/ml-v3/flow-answer-revoked.json`. O CLI expõe `--revoke`, `--mutate`,
  `--delete`, `--mutate-after-retrieval` e `--delete-after-retrieval`.
- As corridas reais `--mutate-after-retrieval transporte` e
  `--delete-after-retrieval transporte` alteraram/removeram a fonte já
  selecionada antes da verificação. Em ambas, `cal-02` virou abstenção
  `verification_failed` com falha `source_not_current`,
  `answer_text_verified=false`, 1 falha de auditoria, 0 fonte estrangeira e
  0 citação inválida. Medianas: 716,90 ms/26,22 ms (alteração) e
  671,35 ms/27,89 ms (exclusão). A recall de calibração caiu para 0,5 porque
  o caso alterado é respondível; o split de teste permaneceu em 1,0. Recibos em
  `.tmp/ml-v3/flow-answer-mutated-after-retrieval.json` e
  `.tmp/ml-v3/flow-answer-deleted-after-retrieval.json`.
- Com `.venv\Scripts\python.exe`, a suíte ampliada de 12 arquivos de RAG, corpus,
  evidência, fluxo, V2, V3 e isolamento passou **167 testes**, e o arquivo do
  fluxo passou **22**. O benchmark ML.3.10 passou. Ruff check/format e mypy
  passaram nos arquivos alterados.

## V4 — custo por etapa (em andamento)

O avaliador passou a registrar o canal `cli_offline`, a carga fria do encoder, a
indexação e, por caso, recuperação, predição, verificação e resposta completa.
A recuperação inclui a codificação da consulta; a indexação inclui a codificação
dos documentos. A verificação respondida é medida só nos casos com resposta; a
versão `all_cases` inclui zero nos casos de abstenção.

| Medida | V1 | Adversarial |
| --- | ---: | ---: |
| Casos | 8 | 9 |
| Carga do encoder | 2.422,84 ms | 2.404,86 ms |
| Indexação total | 13.423,63 ms | 13.126,41 ms |
| Indexação por documento | 1.677,95 ms | 2.187,74 ms |
| Recuperação (mediana) | 907,40 ms | 931,28 ms |
| Predição (mediana) | 0,26 ms | 0,20 ms |
| Verificação respondida (mediana) | 35,79 ms | 39,96 ms |
| Resposta completa (mediana) | 925,79 ms | 931,53 ms |
| Primeiro caso / casos quentes | 967,70 / 902,14 ms | 1.075,87 / 893,76 ms |
| Máximo da resposta | 1.729,80 ms | 1.811,35 ms |
| RAM livre informada | 15,64 GB | 15,69 GB |

Os dois recortes mantiveram recall 1,0 nos splits, 0 fonte estrangeira, 0 falha
de citação e 0 falha de verificação. Não há VRAM porque o encoder roda em CPU;
a RAM registrada é a memória livre do gate, não o pico do processo. Com 8 e 9
casos, não foram calculados percentis. Em 28/10/2026 foram aprovados limites
apenas para `cli_offline`/V1: resposta completa ≤ 2.000 ms e verificação
≤ 100 ms; `run()` e o CLI usam esses valores por padrão (`configured=true`).

O recibo com o orçamento aprovado,
`.tmp/ml-v4/flow-answer-cost-budget-approved.json`, tem 8 casos,
`code_version=5aef6b5`, `worktree_dirty=false` e
`evaluator_sha256=6e20124563431440bf93640d37d6c41e2035085c0521694ad46dd2520fd9265f`;
ficou `within_budget=true`: encoder 2.110,82 ms, indexação 12.690,02 ms
(1.586,25 ms/documento), recuperação 886,81 ms, predição 0,23 ms, verificação
34,31 ms, resposta 916,77 ms e máximo 1.702,92 ms. Não é SLA e não cobre chat,
GPU ou outros canais; o mesmo teto aplicado a outros recortes é verificação
operacional, não aceite.

Os recibos anteriores foram gerados antes do checkpoint local `9236d83` e
registram `code_version=b539bed`, `worktree_dirty=true` e o hash do avaliador
`718936142daa0b9593bf72a72251250fb1dd719a67abc074d55ba9f033050b60`. Recibos em
`.tmp/ml-v4/flow-answer-cost.json`,
`.tmp/ml-v4/flow-answer-cost-adversarial.json`,
`.tmp/ml-v4/flow-answer-cost-budget.json` e
`.tmp/ml-v4/flow-answer-cost-budget-approved.json`. O checkpoint local
`9236d83` contém a instrumentação inicial; `5aef6b5` aplica o orçamento
aprovado.

O CI hospedado foi acionado no PR #16 para `b539bed` (execução
`40636051134`), mas todos os jobs falharam antes dos passos: a anotação do GitHub
informa pagamento recente com falha ou limite de gastos do Actions, não erro de
código. As execuções `40635888632` e `40635832678` tiveram o mesmo bloqueio. Os
commits locais a partir de `9236d83` não foram enviados; portanto a matriz
3.11/3.12/3.14 ainda não cobre este checkpoint. O registro fica como evidência
de indisponibilidade externa, não como aprovação de CI. O aceite de uso local
continua pendente.

## Inventário V0 atualizado

Captura de 28/10/2026, anterior ao checkpoint `df2f2c3`; o worktree atual já não
corresponde a esta tabela:

| Medida | Valor |
| --- | --- |
| Linhas em `git status --short` (diretórios colapsados) | 352 |
| Caminhos rastreados modificados | 113 |
| Caminhos preparados | 0 |
| Arquivos não rastreados expandidos | 2.354 |
| Caminhos únicos | 2.467 |
| Diff rastreado | +5.164 / −1.175 linhas |

Classificação heurística por caminho, para triagem — **não é seleção para
commit**:

| Grupo | Caminhos | Arquivos rastreados | Linhas |
| --- | ---: | ---: | ---: |
| ML.0, CI e regressão | 15 | 11 | +373 / −149 |
| Fluxo documental V0/V1/V3 | 112 | 14 | +1.431 / −172 |
| Segurança e identidade P0 | 41 | 17 | +655 / −173 |
| Web, canais e UI | 56 | 25 | +1.697 / −513 |
| Modelo, runtime e operação | 28 | 19 | +639 / −102 |
| Docs, evidências, scripts e testes | 59 | 22 | +185 / −33 |
| Outros/transversais | 7 | 5 | +184 / −33 |
| Local gerado ou privado | 2.149 | 0 | 0 |
| **Total** | **2.467** | **113** | **+5.164 / −1.175** |

O grupo local gerado inclui `output/` (2.102 arquivos), `tmp/` (12), `~/` (3) e
arquivos de rascunho na raiz (32). Esses caminhos não foram copiados para
documentação nem propostos para versionamento. O inventário local completo está
em `.tmp/ml-v0-document-flow-20261028/inventory-private.json`; o resumo
sanitizado está em `inventory-summary.json` no mesmo diretório.

O mapa estático de dependências cobre 127 arquivos Python dos grupos ML.0,
documental e de segurança: 256 arestas internas, 432 imports para fora do
recorte e quatro imports do namespace `scripts` sem `__init__.py` (não são
falhas de execução). O mapa está em `dependency-map.json`. As ligações
principais confirmam que o fluxo documental depende do grupo de segurança:

- `core/documents.py` → `ai/rag.py`, `core/document_job_ownership.py`,
  `core/resource_access.py`, `core/module_tool_access.py`;
- `ai/rag.py` → `core/rag_catalog.py`, `core/rag_source_provenance.py`,
  `core/vector_store.py`, `core/resource_access.py`;
- `scripts/evaluate_document_flow_draft.py` → `ai/rag.py`, `core/embeddings.py`,
  `core/rag_source_provenance.py`, `evals/rag_corpus.py`.

Isso é triagem estática, não prova de dependência em runtime.

## Revisão V0 — achados

A revisão inicial comparou os 113 diffs rastreados na captura, leu os arquivos
novos dos grupos prioritários, conferiu imports e executou os testes dirigidos.
Ela não substitui revisão linha a linha nem autoriza checkpoint.

**Ordem recomendada dos pacotes:**

1. ML.0/CI e runner — 15 caminhos, sem dependência do fluxo documental.
2. Segurança/identidade — 41 caminhos; é a base de `resource_access` e
   `module_tool_access` usada pelo fluxo documental.
3. Fluxo documental V0/V1/V3 — 112 caminhos; depende do grupo anterior.
4. Web/canais/UI — 56 caminhos; separar do núcleo documental.
5. Modelo/runtime/operação — 28 caminhos.
6. Docs/evidências/scripts/testes — 59 caminhos; não misturar recibos locais.
7. Outros/transversais — 7 caminhos; revisar individualmente.

**Segurança e identidade:** o desenho agora é default-deny para contas sem
versão de permissões válida; `LOCAL` e `SYSTEM` recebem apenas os módulos
conhecidos e explícitos. A migração legada é offline, exige escritores parados,
backup e digest do plano, e não é executada no login. Dispositivos usam
SQLite com digests, rotação de refresh e revogação por sessão; memórias têm
escopo pessoal/empresarial, linhas legadas ficam em quarentena e não recebem
proprietário por inferência. A varredura de padrões não encontrou chave ou
credencial real no diff rastreado; as ocorrências são tokens sintéticos de
teste e placeholders.

Riscos registrados no checkpoint: a migração de permissões legadas
concede os direitos conhecidos antigos (por desenho), mas isso precisa ser
aprovado explicitamente; as quatro memórias reais sem proprietário continuam
sem classificação; e a recuperação de dispositivo depende do banco/backup
operacional. A suíte dirigida de segurança passou **320 testes**.

**Fluxo documental:** a nova posse de trabalho, fases, cancelamento e
recuperação são opt-in (`durable_reindex_ownership`), preservando o caminho
normal. Naquela etapa, os testes dirigidos passaram **178 testes**, incluindo isolamento,
corpus, evidência estruturada, verificação seletiva e recuperação. O V2 agora
tem um baseline extrativo com citações: ele respondeu aos 5 casos respondíveis,
absteve-se nos 3 negativos, recusou a instrução maliciosa e não entregou fonte
de outra conta. O V2.1 respondeu aos 4 casos respondíveis do corpus adversarial,
absteve-se nos 5 negativos e não teve falha de fidelidade de citação. O V3
acrescentou auditoria literal do snapshot atual, conta, números e entidades, com
abstenção quando a resposta não passa; a revogação real antes da resposta e as
corridas de alteração/exclusão após a recuperação foram exercitadas. Os testes
de ciclo de vida também revalidam linhas capturadas como revogadas, alteradas
ou ausentes; a busca normal já filtra essas fontes. O texto continua cópia
literal, sem entailment semântico independente. Os corpora V1 e adversarial continuam
`draft`, sem revisão humana e sem conjunto de teste congelado; a decomposição de
perguntas compostas ainda precisa ser revisada contra falsos cortes. O caminho
opt-in precisa de revisão própria antes de ser habilitado por padrão.

**Fronteiras ainda ambíguas:** `core/chat_service.py` mistura ciclo de vida do
chat e guarda de dispositivo; `core/model_catalog.py` e `core/embeddings.py`
são compartilhados entre modelo e fluxo documental; os testes/documentos web
de documentos estão no grupo documental por conveniência. Esses arquivos devem
ser atribuídos ao pacote correto antes de qualquer commit.

**Evidência de teste:** a suíte isolada completa já tinha 4.652 aprovados; os
recortes dirigidos desta revisão são subconjuntos e não devem ser somados como
uma nova suíte. `git diff --check` não apontou erro de whitespace.

## Limites e pendências

- A suíte final partiu de uma árvore suja, não de um commit limpo; o snapshot é
  anterior à atualização documental, que não é lida pelos testes selecionados.
- CI hospedado na matriz 3.11/3.12/3.14 foi tentado, mas está bloqueado por
  faturamento do GitHub; nenhum job chegou a executar passos.
- Testes reais de modelo, homologação física/WhatsApp, VRAM efetiva e aceites
  globais E1–E9 continuam abertos.
- O incidente nativo Qt continua aberto.
- Quatro memórias legadas sem proprietário permanecem preservadas para revisão;
  não atribuir proprietários por inferência.
- O corpus V1 e o corpus adversarial são sintéticos, estão em `draft` e não
  passaram por revisão humana independente; `quality_gate_approved=false`.
- O V2 é um baseline extrativo, não uma resposta generativa: o texto é uma
  citação literal, a suficiência semântica não foi verificada e o fluxo não
  está integrado ao chat. A decomposição de perguntas compostas melhorou o
  ensaio, mas ainda não tem conjunto independente.
- A auditoria V3 verifica correspondência literal, conta, cobertura e números,
  não entailment semântico. A revogação real antes da resposta e as corridas de
  alteração/exclusão após a recuperação foram exercitadas; revisão humana
  independente e entailment continuam pendentes.
- O benchmark ML.3.10 passou no `.venv`; o Python do sistema não tinha
  `psutil`, então as execuções com ele não cobrem esse benchmark.
- O corpus de desenvolvimento de perguntas compostas foi elaborado pelo mesmo
  desenvolvimento, está em `draft` e foi observado em duas execuções; não é
  conjunto independente nem holdout. A amostra de custo é pequena, a carga da
  máquina não foi controlada e não há percentis nem fallback aprovado para
  compostos acima do limite.
- A sondagem de codificação em lote é exploratória, não um benchmark de produto,
  e não autoriza mudança no caminho de busca. Nenhum cache ou atalho experimental
  foi habilitado.
- A decomposição passou a separar interrogações preposicionadas como "e em
  quantos dias" em 29/10/2026, depois da sondagem de desenvolvimento já
  observada; a sondagem corrigida cobriu 2/2 fontes, mas levou 2.163,62 ms e
  excedeu o limite operacional. A mudança não é aceite, não foi aplicada ao
  holdout e requer revisão independente.
- O candidato de holdout v4 (11 documentos e 9 casos, dois compostos e uma
  revogação declarada) foi apenas preparado e validado estruturalmente; não foi
  executado, revisado, congelado para aceite nem verificado quanto a novidade
  semântica. O v3 foi substituído antes de qualquer execução porque a calibração
  reutilizava um fato do teste; o v4 compartilha os sete testes do v3, que nunca
  foi executado. Os candidatos v1/v2 foram aposentados porque a sondagem
  preposicionada reutilizou seus documentos e perguntas. O hash fixado e o
  `--freeze` não substituem revisão independente.
- `mypy --explicit-package-bases` encontrou 13 erros preexistentes no grafo
  importado; o typecheck não é apresentado como aprovado nesta continuação.

## Próximos passos

1. **V0:** concluir a revisão linha a linha dos grupos priorizados e resolver
   as fronteiras de `core/chat_service.py`, catálogo/embeddings e testes web.
   O checkpoint seletivo de 28/10/2026 já inclui os 318 caminhos triados; a
   revisão humana independente e os gates de qualidade seguem pendentes.
2. **V1:** o holdout `frota v1c` foi congelado e executado uma vez em
   03/11/2026; ele está observado e não serve mais como teste independente. A
   recusa indevida de `fleet-cal-01` foi reproduzida em corpus de
   desenvolvimento separado e corrigida no avaliador em 04/11/2026 (ver seção
   acima). O candidato `condomínio v1` foi reconfirmado, congelado e executado
   uma única vez em 04/11/2026; passou os critérios pré-registrados no recorte
   CLI, mas está observado e também não serve mais como teste independente.
   Próximo gate: commit seletivo da instrumentação e das correções, revisão
   independente real e decisão sobre o orçamento de compostos antes de ampliar
   o uso. Não usar o frota v1c, o condomínio v1 nem o corpus de desenvolvimento
   para ajustar o método e chamá-lo de independente.
3. **V2/V3:** o baseline, o recorte adversarial, a auditoria literal, a
   revogação real e as corridas pós-recuperação estão medidos. Antes do chat,
   obter revisão humana independente e, se houver modelo NLI local autorizado,
   medir entailment. Manter o fallback e os componentes experimentais fora do
   chat até os gates.
4. **V4:** o custo por etapa no canal CLI, o orçamento aprovado de 2.000/100 ms
   para `cli_offline`/V1 e os metadados de reprodutibilidade estão nos
   checkpoints locais `9236d83`/`5aef6b5`. O ensaio composto mostrou custo
   aproximadamente aditivo por subconsulta e casos de 2,0–2,3 s; decidir um
   limite ou fallback específico para compostos antes de ampliar o uso, sem
   tratar a medição observada como SLA. Resolver o bloqueio de faturamento e
   executar o CI, e só então discutir uso local limitado. CI hospedado e
   homologação empresarial seguem necessários.

## Arquivos de referência

- `docs/PLANO_ML_INTELLIGENCE.md`
- `docs/ML_PROTOCOLO_CONDOMINIO_V1.md`
- `.tmp/ml329/holdout-candidate-condominio-v1.json`
- `.tmp/ml329/validation-condominio-v1b.json`
- `.tmp/ml329/preflight-condominio-v1b.json`
- `.tmp/ml329/validation-condominio-v1c.json`
- `.tmp/ml329/preflight-condominio-v1c.json`
- `.tmp/ml329/flow-answer-condominio-v1-20261104.json`
- `.tmp/ml329/condominio-v1-execution-20261104.txt`
- `.tmp/ml329/condominio-v1-self-review.txt`
- `.tmp/ml329/condominio-v1-review-20261104.txt`
- `.tmp/ml329/condominio-v1-review-20261104-correcao.txt`
- `.tmp/ml-review/revisao-condominio-v1f.html`
- `.tmp/ml-review/revisao-condominio-v1g.html`
- `docs/ML0_ISOLATED_REGRESSION.md`
- `docs/ML_PRIORIDADE_FLUXO_DOCUMENTAL.md`
- `docs/ML_V0_V1_REEMBOLSO_RASCUNHO.md`
- `docs/enterprise-progress.md`
- `scripts/validate_ml_regression.py`
- `tests/test_ml_regression_snapshot.py`
- `ai/rag.py`
- `tests/test_rag_query_decomposition.py`
- `scripts/evaluate_document_flow_answer.py`
- `evals/rag_answer_verification.py`
- `evals/rag_corpus.py`
- `tests/test_document_flow_answer.py`
- `tests/test_rag_corpus.py`
- `evals/corpora/reembolso_adversarial_v1.json`
- `evals/corpora/reembolso_composto_dev_v1.json`
- `evals/corpora/biblioteca_conflito_escopo_dev_v1.json`
- `.tmp/ml-v4/flow-answer-conflict-scope-dev-final-20261104.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-scope-regression-20261104.json`
- `.tmp/ml-v4/flow-answer-compound-dev-20261028.json`
- `.tmp/ml-v4/flow-answer-compound-dev-breakdown-20261028.json`
- `.tmp/ml-v4/encoder-batch-probe-20261028.json`
- `.tmp/ml-v4/prepositional-gap-corpus-20261028.json`
- `.tmp/ml-v4/flow-answer-prepositional-gap-20261028.json`
- `.tmp/ml329/holdout-candidate-20261028.json`
- `.tmp/ml329/validation-holdout-candidate-20261028.json`
- `.tmp/ml329/holdout-candidate-20261028-v2.json`
- `.tmp/ml329/validation-holdout-candidate-20261028-v2.json`
- `.tmp/ml329/validation-holdout-candidate-20261028-v2-vs-v1.json`
- `.tmp/ml329/holdout-candidate-20261028-v3.json`
- `.tmp/ml329/validation-holdout-candidate-20261028-v3.json`
- `.tmp/ml329/holdout-candidate-20261028-v4.json`
- `.tmp/ml329/validation-holdout-candidate-20261028-v4.json`
- `.tmp/ml329/validation-holdout-candidate-20261028-v4-vs-v3.json`
- `.tmp/ml329/revalidation-holdout-candidate-20261028-v4-20261029.json`
- `.tmp/ml329/reembolso_composto_preposicional_dev_20261028.json`
- `.tmp/ml0-regression-20261027/isolated-final/receipt.json`
- `.tmp/ml-v2/flow-answer.json`
- `.tmp/ml-v2/flow-answer-adversarial.json`
- `.tmp/ml-v3/flow-answer.json`
- `.tmp/ml-v3/flow-answer-adversarial.json`
- `.tmp/ml-v3/flow-answer-revoked.json`
- `.tmp/ml-v3/flow-answer-mutated-after-retrieval.json`
- `.tmp/ml-v3/flow-answer-deleted-after-retrieval.json`
- `.tmp/ml-v4/flow-answer-cost.json`
- `.tmp/ml-v4/flow-answer-cost-adversarial.json`
- `.tmp/ml-v4/flow-answer-cost-budget.json`
- `.tmp/ml-v4/flow-answer-cost-budget-approved.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads2-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads4-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-repeat-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-resources-20261030.json`
- `.tmp/ml-v4/encoder-threads-ui-probe-20261030.json`
- `.tmp/ml-v4/probe_encoder_threads_ui.py`
- `.tmp/ml-v4/llm-encoder-concurrency-20261030.json`
- `.tmp/ml-v4/llm-concurrency-baseline-20261030.json`
- `.tmp/ml-v4/llm-concurrency-generation-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-llm-concurrency-20261030.json`
- `.tmp/ml-v4/llm-encoder-concurrency-cpu-20261030.json`
- `.tmp/ml-v4/llm-concurrency-cpu-baseline-20261030.json`
- `.tmp/ml-v4/llm-concurrency-cpu-generation-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-llm-concurrency-cpu-20261030.json`
- `.tmp/ml-v4/llm-encoder-concurrency-cpu-t6-20261030.json`
- `.tmp/ml-v4/llm-concurrency-cpu-t6-baseline-20261030.json`
- `.tmp/ml-v4/llm-concurrency-cpu-t6-generation-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-llm-concurrency-cpu-t6-20261030.json`
- `.tmp/ml-v4/probe_llm_encoder_concurrency.py`
- `.tmp/ml-v4/llm_generate_probe.py`
- `evals/corpora/laboratorio_regressao_guiada_v1.json`
- `.tmp/ml-v0-document-flow-20261028/inventory-private.json`
- `.tmp/ml-v0-document-flow-20261028/dependency-map.json`
- `.tmp/ml329/validation-20261028.json`
