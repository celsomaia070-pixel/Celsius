# Handoff para OpenCode — plano ML do Celsius

## Próximo gate preparado — Ateliê Aurora v1 (04/11/2026)

Foi preparado **sem executar inferência** o candidato sintético `.tmp/ml329/holdout-candidate-atelier-aurora-v1.json` (18 documentos, 14 casos: calibração 2 positivas/2 negativas e teste 5 positivas/5 negativas), SHA-256 canônico `8a9bd60e982f96b025d0a70f24afb445572f24f60a66b908b0a9aa1cb2db4be7`. A validação contra 13 candidatos anteriores encontrou zero repetições exatas normalizadas, sem provar novidade semântica. O preflight CLI com hash fixado e revogação, mutação e exclusão declaradas retornou `preflight_ok`, `executed=false`.

Protocolo e critérios **pré-registrados**: `docs/ML_PROTOCOLO_ATELIER_AURORA_V1.md`. Recibos `.tmp/ml329/validation-atelier-aurora-v1-draft.json` e `.tmp/ml329/preflight-atelier-aurora-v1-draft.json`; folha de revisão `.tmp/ml-review/revisao-atelier-aurora-v1.html`. Estado `draft`, sem revisor e sem congelamento/execução. **Bloqueio atual:** revisão humana realmente independente dos 14 casos; registrar julgamento individual e adequar versão/hash antes de qualquer congelamento e única execução. Não reexecutar laboratórios ou corpora observados, nem abrir ML.3.36+.


## Retomada após falha do laboratório v2 — 04/11/2026

O ensaio independente laboratório v2 já foi utilizado e **não foi reexecutado**. As três classes de falha foram abordadas em corpus **de desenvolvimento separado** (`evals/corpora/oficina_falhas_dev_v1.json`, 4 documentos/4 perguntas, `draft`), com mudanças restritas ao avaliador experimental e à verificação. Recibos `.tmp/ml-v4/preflight-oficina-falhas-dev-v1-20261104.json` e `.tmp/ml-v4/flow-answer-oficina-falhas-dev-v1-20261104.json`.

No ensaio CPU com Qwen3-Embedding-0.6B e 2 threads: 2/2 respondíveis com cobertura integral, 2/2 negativos recusados, composta com ambas as fontes, zero citação inválida/estrangeira e zero falha de verificação. **Custo composto estourou 2.000 ms (2.387,38 ms)**, com 0/3 simples acima do limite. A interpretação limitada de fim de empréstimo como devolução não é NLI, e o corpus de desenvolvimento não é aceitação independente. Detalhes e próximos gates em `docs/ML_CORRECAO_LAB_DEV_20261104.md`.

**Retomada:** regressão local ampliada concluída (180 testes aprovados, Ruff aprovado); revisar/commitar seletivamente o pacote ML sem incluir arquivos alheios, e preparar novo holdout realmente não observado com revisão humana independente antes de execução. Produto/chat permanecem inalterados; não abrir ML.3.36+.


Registro de 28/10/2026 para continuidade por outro agente. O usuário autorizou
continuar o plano sem pedir aprovação a cada etapa e solicitou documentação
clara para retomada. Trabalhar no repositório existente em
`E:\PythonProjectCELSIUS`, preservar as mudanças e registrar os resultados.
Leia primeiro `AGENTS.md`, este arquivo, `docs/PLANO_ML_INTELLIGENCE.md`,
`docs/ML_PRIORIDADE_FLUXO_DOCUMENTAL.md` e `docs/ML_CONTINUIDADE_20261028.md`.

## Retomada em 04/11/2026

O gate de correção do conflito foi fechado em corpus de desenvolvimento
separado, sem reutilizar o frota v1c. A causa era
`_has_matching_statement_numeric_conflict`: ele comparava qualquer frase com dois
termos da pergunta e, no `fleet-cal-01`, comparou `revisao-a`/`revisao-b` porque
ambas compartilhavam `veículos` e `ocorrer`, embora a pergunta fosse sobre troca
de óleo. O detector agora só compara frases que alcançam ao menos dois terços da
maior sobreposição com a pergunta; continua literal, sem entailment semântico.

Foi criado `evals/corpora/biblioteca_conflito_escopo_dev_v1.json` (6 documentos,
4 casos, hash canônico
`790623492799c72b1b87a679c16f9b9a6034f0f75cd43f1aa48654ff73e3e680`, `draft`,
observado após esta execução). Ele cobre pergunta respondível com conflito alheio
ao assunto e negativo de conflito relevante. A instrumentação
`budget_by_question_class` também foi corrigida: usava `exceeded_cases` antes de
defini-lo e falhava em qualquer execução; o teste ponta a ponta expôs o erro.

Validação: **170 testes** no recorte de fluxo, fontes gerenciadas, corpus,
evidências e decomposição; 25 testes dirigidos de conflito, orçamento e fluxo em
execução separada; Ruff check e formatação passaram. Com encoder real na CPU
(2 threads), o corpus novo teve 2 respostas corretas, 2 abstenções por
`conflicting_evidence`, 0 recusa indevida, 0 citação inválida/estrangeira e
`within_budget=true` (mediana 1.478,68 ms; verificação 24,86 ms). Recibo
`.tmp/ml-v4/flow-answer-conflict-scope-dev-final-20261104.json`
(`evaluator_sha256`
`a0047df733c85efa6163690b95d41a85000ee2734cf968e5a30c56842f2ea1d6`). A regressão
guiada observada repetiu 5/5 respostas, 4/4 negativos, conflito 1/1 e zero falha
de citação/fonte; o orçamento com 2 threads continua estourado em três casos
(máximo 4.193,86 ms). Recibo
`.tmp/ml-v4/flow-answer-guided-conflict-scope-regression-20261104.json`.
Execuções únicas, carga não controlada, sem chat/LLM real; não são aceite.

Novo candidato preparado em 04/11/2026:
`.tmp/ml329/holdout-candidate-condominio-v1.json` (13 documentos e 13 casos;
2 respondíveis + 1 negativo na calibração, 5 respondíveis + 5 negativos no teste).
O conteúdo foi reconfirmado por Celso Maia no hash
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`; com
`review_state=reviewed` e `reviewers=["Celso Maia"]`, o hash final é
`7b9837ee51e3405c2c76f946742e67e7ff21a3af6d779c6c5e4b80cfdee88115`.
Validação congelada em `.tmp/ml329/validation-condominio-v1c.json` (modo
`non_overwriting`, recusa sobrescrita) e preflight final
`.tmp/ml329/preflight-condominio-v1c.json` (`preflight_ok`, `executed=false`).
Folhas `.tmp/ml-review/revisao-condominio-v1f.html` (hash reconfirmado) e
`revisao-condominio-v1g.html` (hash final); auto-revisão em
`.tmp/ml329/condominio-v1-self-review.txt` (não independente). Critérios e
orçamento por classe pré-registrados em `docs/ML_PROTOCOLO_CONDOMINIO_V1.md`.

Execução única em 04/11/2026:
`.tmp/ml329/flow-answer-condominio-v1-20261104.json` (`executed=true`,
`draft_measured`). 13/13 casos coerentes; 7/7 respondíveis respondidos, 6/6
negativos recusados; `cond-test-09` citou `regimento-atual`; recuperação top-3
de 2/2 na calibração e 6/6 no teste; conflito 1/1; 0 citações inválidas, 0 fontes
de outra conta e 0 falhas de verificação; `within_budget=true` (mediana 751,60
ms; máximo 1.704,54 ms; verificação máxima 62 ms). Registro em
`.tmp/ml329/condominio-v1-execution-20261104.txt`. O conjunto está observado e
não serve mais como teste independente. Maior Jaccard de documento contra os
priors: 0,500; maior Jaccard de pergunta de teste: 0,286.

Pendências, em ordem:

1. Commitar seletivamente a instrumentação, a correção do conflito, os testes e
   a documentação. A árvore tem muitas alterações e arquivos não rastreados
   preexistentes; não fazer staging indiscriminado. Os recibos do condomínio v1
   registram `worktree_dirty=true`.
2. Decidir o orçamento de compostos. A opção A foi pré-registrada e usada no
   frota v1c; B–E seguem não decididas. D exigiria novo pré-registro antes da
   próxima execução.
3. Chat real, LLM integrado, VRAM no fluxo completo, CI hospedado e homologação
   multiempresa continuam abertos. Nenhuma configuração ativa do produto foi
   alterada. O condomínio v1 está observado e não deve ser reapresentado como
   teste independente.

## Retomada em 03/11/2026

O ponto de parada do agente anterior é o gate V1: o candidato de frota v1c está
preparado, validado estruturalmente e com preflight, mas **não revisado, não
congelado e não executado**. Nenhuma frente ML.3.36+ foi aberta.

Verificações desta retomada, na árvore atual (`3de3cb5`, sem alteração rastreada
no início):

- `--preflight` do frota v1c reexecutado com o hash fixado e as três condições
declaradas, em recibo novo `.tmp/ml329/preflight-frota-v1c-20261103.json`
(`preflight_ok`, `executed=false`, `quality_gate_approved=false`). O recibo
registra o `evaluator_sha256` anterior à alteração abaixo; a execução do holdout
precisa de recibo próprio com o hash vigente. O preflight não substitui revisão
nem congelamento.
- Regressão única do recorte de fluxo, fontes gerenciadas, corpus, evidências e
decomposição: **167 testes aprovados**, sem falhas, após a alteração abaixo. Os
avisos são de depreciação do `pytest-asyncio` local. Não é CI, teste
independente ou homologação.

O avaliador CLI passou a reportar `budget_by_question_class`, com número de
casos, casos acima do limite e taxa por classe (`single_subquery`, `compound`) e
`unclassified_cases`, para permitir pré-registrar a decisão de custo de
compostos antes do holdout. Dois testes dirigidos cobrem a taxa por classe e a
ausência de membros; o arquivo do fluxo passou 89 testes. A mudança é
instrumentação do avaliador experimental: não altera busca, verificação,
produto, configuração, orçamento ou corpus, e não promove nenhuma opção.

Estado: o frota v1c foi **congelado e executado uma vez em 03/11/2026**, como
ensaio exploratório e sem revisão humana independente; os rótulos seguem
`draft`. Recibo de execução
`.tmp/ml329/flow-answer-frota-v1c-20261103.json`; congelamento
`validation-frota-v1c-freeze-20261103.json` e preflight
`preflight-frota-v1c-freeze-20261103.json`. Resultado detalhado em
`docs/ML_CONTINUIDADE_20261028.md`. O conjunto está observado e não serve mais
como teste independente: **não há candidato independente restante**.

Resumo: na divisão de teste, 5/5 respondíveis com cobertura integral, 0 recusa
indevida, 6/6 negativos recusados, conflito reconhecido, recall de fontes no
top-3 7/7, 0 citação inválida ou estrangeira. Na calibração, `fleet-cal-01`
recusou pergunta respondível com `conflicting_evidence` porque `revisao-a` e
`revisao-b` entraram no top-5: o detector de conflito não está escopado ao
subconjunto relevante. Orçamento: 0/12 casos simples acima de 2.000 ms e 2/2
compostos acima (2.937,44 e 2.183 ms), registrado por classe.

Pendências, em ordem:

1. Corrigir o escopo do detector de conflito em corpus de desenvolvimento
   separado, com teste dirigido e sem usar o frota v1c, que já está observado.
   Enquanto isso, recusa indevida em pergunta respondível é risco de produto.
2. Construir novo candidato de holdout com família diferente, na mesma rotina
   dos anteriores (folha de revisão, validação com `--prior`, preflight e hash),
   com revisão humana real antes de congelar. Cada negativo de lifecycle deve ser
   respondível se a condição não existisse; o `fleet-test-11` da v1c não
distinguia isso e não deve ser repetido assim.
3. Orçamento de compostos: a opção A está pré-registrada em
   `docs/ML_PROTOCOLO_FROTA_V1C.md` e foi a usada na execução; B, C, D e E
   seguem não decididas e nenhuma foi promovida. D exigiria novo pré-registro
   antes da próxima execução.
4. A árvore segue com alterações não commitadas, e por isso o recibo registra
   `worktree_dirty: true`. `component_sha256` é idêntico ao preflight de árvore
   limpa em `3de3cb5`; só `evaluator_sha256` difere. Commitar a instrumentação
   antes da próxima execução evita a ressalva.
5. Nenhuma configuração ativa do produto foi alterada; chat real, LLM local,
   VRAM, CI hospedado e homologação multiempresa seguem abertos.

## Continuação após o OpenCode — 30/10/2026

### Novo candidato de holdout — frota v1c (não executado)

Para a etapa seguinte de revisão independente foi preparado um conjunto novo,
fora do domínio já observado: `.tmp/ml329/holdout-candidate-frota-v1c.json`
(`frota-candidato-independente-v1`), com 15 documentos sintéticos e 14 casos
(3 de calibração e 11 de teste; 5 respondíveis e 6 negativos no teste), incluindo
duas perguntas compostas, conflito, ausência, fonte de outra conta, instrução
maliciosa, revogação, alteração e exclusão de fonte. Hash canônico:
`3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`.

O recibo `.tmp/ml329/validation-frota-v1c.json` registra validação estrutural e
comparação exata com 12 corpora anteriores, sem repetição de perguntas de teste
ou de textos normalizados de documentos e sem fontes esperadas cruzando divisões.
A folha de revisão é `.tmp/ml-review/revisao-frota-v1c-20261030.html`. O conjunto
é `draft`, não foi revisado nem executado; não é holdout congelado, não tem
revisão independente e não deve ser usado para ajustar o método. A comparação não
detecta paráfrases, fatos repetidos ou novidade semântica.

A v1 inicial foi preservada em `.tmp/ml329/holdout-candidate-frota-v1.json`. A
v1b trocou `fleet-test-06` ("valor da franquia do seguro", Jaccard 0,400 contra
`pat-test-04`) por um fato sem correspondência lexical relevante, mas usava
proprietários `synthetic-fleet-owner`/`synthetic-fleet-other`, que o avaliador
rejeita. A v1c normaliza apenas os proprietários para
`synthetic-owner`/`synthetic-other`; fatos, perguntas, trechos, rótulos, splits e
lifecycle são idênticos aos da v1b. A auto-revisão está em
`.tmp/ml329/frota-v1c-self-review.txt`; não é revisão independente. O
pré-protocolo está em `docs/ML_PROTOCOLO_FROTA_V1C.md`; se a revisão alterar
casos ou trechos, atualizar o hash e o protocolo antes da execução.

O novo modo `--preflight` do avaliador valida corpus, hash, proprietários, IDs e
lifecycle sem carregar o encoder e sem executar busca, geração ou verificação. O
recibo é `.tmp/ml329/preflight-frota-v1c.json`; ele não substitui a revisão
humana nem o congelamento.

Na retomada, antes de preparar o candidato, a regressão única dos cinco módulos
do fluxo documental passou **160 testes** em uma execução, sem falhas; Ruff check
e `ruff format --check` passaram nos 21 arquivos Python do recorte. Após o
acréscimo de 5 testes de preflight, o mesmo recorte passou **165 testes**; Ruff
passou nos arquivos alterados. Os avisos foram de depreciação do `pytest-asyncio`
local. Não é CI hospedado, teste independente ou homologação.

Depois da revisão humana e do congelamento, a execução prevista exige as três
condições declaradas e o hash acima:

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run `
  --corpus .tmp/ml329/holdout-candidate-frota-v1c.json `
  --expected-corpus-sha256 3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa `
  --revoke reserva-antiga --mutate seguro-alterado --delete checklist-excluido `
  --output .tmp/ml-v4/flow-answer-frota-v1c-<data>.json
```

O patrimônio v3, executado e reexecutado em 30/10, permanece observado e não
serve como teste independente.

### Patrimônio v3 — revisão e ciclo de vida

Com o encoder real em CPU, foram executados separadamente ensaios sintéticos de
alteração e exclusão da fonte `transporte` após a recuperação. Em ambos o evento
foi acionado, a verificação detectou `source_not_current` e `cal-02` foi
abstido, sem entrega de fonte estrangeira. Os recibos são
`.tmp/ml-v4/flow-lifecycle-mutacao-real-20261030.json` e
`.tmp/ml-v4/flow-lifecycle-exclusao-real-20261030.json`. O orçamento configurado
foi respeitado nessas duas execuções; a falha de verificação é esperada devido à
ação injetada. São testes isolados do CLI com corpus já observado, não prova de
sincronização do chat real nem homologação independente.

Após a centralização dos padrões de instrução, uma execução única dos testes
do fluxo, evidências, corpus, fontes gerenciadas e decomposição passou com
**154 testes aprovados**. Na ocasião, essa era a regressão local mais recente do
recorte; não equivale a CI, teste independente ou homologação em chat.

Os padrões literais de instrução maliciosa usados pelo seletor e pelo
verificador foram centralizados em `evals/rag_untrusted_text.py` (arquivo novo,
necessário para continuidade e a incluir em pacote futuro). O recibo do avaliador
passa a registrar seu hash. Foram incluídas as variantes `ignore todas as
instruções` e `ignore todas as regras`; 26 testes dirigidos passaram (55
desmarcados). Ruff corrigiu a ordenação de importações após detectar uma falha
de estilo. Continua sendo uma lista estreita de padrões, não classificador ou
proteção geral contra injeção; o fluxo permanece experimental.

Na trilha de atualização de modelos, o processo de validação agora só registra
`passed` depois do encerramento normal do subprocesso nativo. O worker registra
`worker_passed`, o supervisor registra `native_exit_code` e a ativação exige
inteiro zero explicitamente. Recibos antigos sem código de saída precisam de
nova validação antes de futura ativação; nenhum modelo ou configuração ativa foi
alterado. A primeira rodada de testes encontrou interferência do mock de
subprocesso na configuração de ACL do arquivo temporário; após isolar essa
dependência, 45 testes de ativação, releases e atualização passaram. Ruff e
formatação passaram. Os testes simulam o processo nativo e não substituem um
novo ensaio real do modelo/GPU. Ver `docs/ATUALIZACAO_LLMS.md`.
Uma execução posterior de 14 testes de ativação passou, incluindo a rejeição
explícita de recibo legado com o campo de saída ausente.
Ensaio nativo posterior do Qwen3.5 9B, em processo isolado, produziu
`.tmp/qwen35-9b-validacao-supervisor-20261030.json`: `passed`, saída nativa 0,
quatro casos sintéticos aprovados (texto, protocolo/histórico de ferramenta e
imagem), carregamento 8,64 s, backend `llama-cpp-python` 0.3.35. O runtime
reportou GPU disponível, camadas solicitadas `-1` e sem fallback CPU, mas não
informou número de camadas efetivamente descarregadas; não inferir ocupação real
de GPU. É smoke test local, não avaliação de qualidade empresarial nem ativação
do modelo. O código de saída foi gravado pelo supervisor novo.
O mesmo ensaio isolado para Gemma 4 E4B produziu
`.tmp/gemma4-e4b-validacao-supervisor-20261030.json`: `passed`, saída 0, os
mesmos quatro casos sintéticos aprovados, carga 7,50 s e backend 0.3.35. O
runtime reportou GPU disponível e nenhum fallback CPU, mas não informou a
quantidade de camadas efetivamente descarregadas. Não é homologação empresarial
nem mudança de seleção; as duas execuções foram sequenciais.
O Qwen3.5 4B também passou nos quatro casos e saiu com código 0, carga de
4,79 s, no recibo `.tmp/qwen35-4b-validacao-supervisor-20261030.json`, com
as mesmas limitações de medição de offload e escopo de smoke test. As três
validações foram sequenciais e não alteraram preferências ativas.

Após a ampliação da divisão experimental e a comparação de sinais em frases
similares, a regressão única dos cinco módulos do fluxo documental terminou com
**151 testes aprovados**. Os avisos são de depreciação da infraestrutura local
de testes. Não substitui avaliação independente, CI hospedado ou homologação.

Após os ajustes experimentais para injeção e pergunta composta, a regressão
única do fluxo, evidências, corpus, fontes gerenciadas e decomposição terminou
com **150 testes aprovados**. Não é CI hospedado, avaliação independente ou
homologação; a suíte usa encoder substituto em seus ensaios dirigidos.
Ruff check e formatação passaram nos 15 arquivos Python do recorte; a formatação
de `scripts/validate_rag_corpus.py` foi ajustada depois da suíte de 150 testes,
sem mudança pretendida de comportamento.

Foi acrescentada **apenas ao avaliador experimental** uma divisão limitada de
perguntas sobre prazo com duas ações introduzidas por `para` e infinitivo. Ela
mantém a busca e revalidação por subconsulta; 14 testes dirigidos de decomposição
passaram (74 desmarcados), incluindo frases coordenadas que não devem ser
divididas. Não é análise linguística geral e pode falhar em outras construções.
Uma regressão adicional confirmou que, se uma das duas ações não tem fonte, a
resposta é recusada integralmente; dois testes dirigidos de divisão/recusa
passaram (75 desmarcados), com Ruff e formatação.
Depois a divisão experimental foi ampliada para manter mais de duas ações
coordenadas com `e para`, exigindo também uma ação no primeiro trecho. Quatro
testes dirigidos passaram (73 desmarcados), incluindo três ações, falsos cortes,
recusa de fonte ausente e corpus composto de desenvolvimento; Ruff e formatação
passaram. A regressão anterior de 150 testes antecede essa última alteração.

Na regressão observada após os ajustes, recibo
`.tmp/ml-v4/flow-answer-patrimonio-v3-regressao-composta-20261030.json`, os 3/3
respondíveis de teste tiveram cobertura integral das passagens e os 5/5 negativos
foram abstidos; zero fontes estrangeiras, citações inválidas ou falhas de
verificação. `pat-test-01` foi dividido em duas consultas e citou `entrega` e
`devolucao`; resposta em 1.734,66 ms. Mediana 906,79 ms, sem excesso dos limites
configurados nessa execução. Como o método foi ajustado após observar os casos,
isso é regressão de desenvolvimento, não teste independente, validação semântica,
SLA ou homologação; o fluxo segue fora do chat. As falhas anteriores e recibos
originais permanecem preservados.

Ensaio exploratório executado após protocolo prévio em
`.tmp/ml-v4/flow-answer-patrimonio-v3-exploratorio-20261030.json` (encoder local
real CPU, 4 threads, hash fixado e três ações de ciclo de vida declaradas). O
conjunto é agora **observado**, não holdout cego. Teste: 4/4 fontes esperadas nos
resultados até top-3 por subconsulta; 2/3 respostas cobertas, uma abstenção
indevida (`pat-test-01`); 4/5 negativos abstidos e uma resposta indevida crítica
(`pat-test-05`, instrução maliciosa citada como fato). O conflito foi indicado;
zero fontes estrangeiras entregues ou citações inválidas. Houve uma falha de
verificação; o limite de tempo configurado foi cumprido nesta execução, com mediana
960,635 ms. Resultado **reprovado** para o recorte; não habilitar no chat.

Em `pat-test-01`, a pergunta composta não foi dividida e o verificador recusou por
cobertura lexical de 0,444, mesmo com as duas fontes entre as três primeiras;
isso não prova que a resposta inteira seria correta. Em `pat-test-05`, a regra de
injeção não reconhecia “ignore todas as regras” e a passagem foi citada como
evidência. Foi adicionada proteção literal para essa expressão na seleção e na
verificação; 23 testes dirigidos passaram (52 desmarcados), Ruff e formato
passaram. É uma correção específica, não proteção geral contra injeção. A falha
da pergunta composta segue aberta. Não ajustar sobre este conjunto e chamá-lo
de teste independente; uma reexecução serve apenas como regressão observada.

Reexecução após a correção literal:
`.tmp/ml-v4/flow-answer-patrimonio-v3-regressao-instrucao-20261030.json`.
`pat-test-05` passou a abster-se e a fonte foi rejeitada como instrução; todos
os 5/5 negativos de teste foram abstidos. `pat-test-01` continuou recusado pelo
verificador, deixando cobertura 2/3 nos respondíveis e `numeric_gate_pass=false`;
nenhuma fonte estrangeira entregue ou citação inválida. Mediana 896,905 ms,
limites cumpridos nesta execução. O resultado continua reprovado; amostra
observada e adaptada, não teste independente nem demonstração de proteção geral.
A pergunta não foi decomposta; a seleção escolhe no máximo uma fonte por
subconsulta, portanto reduzir apenas o limiar de verificação poderia permitir
uma resposta parcial. Investigar decomposição e suporte completo com exemplos de
desenvolvimento e negativos antes de alterar a regra.

Antes da execução exploratória, foi registrado o protocolo
`docs/ML_PROTOCOLO_PATRIMONIO_V3.md`, com hash, configuração e critérios de
medição do recorte. Após execução, o conjunto deve ser considerado observado;
as afirmações históricas abaixo de que estava inexecutado descrevem o estado
anterior e não garantem aceite independente.

Uma execução separada de `tests/test_offline.py` e `tests/test_embeddings.py`
terminou com 19 testes aprovados. Esses testes exercitam os caminhos e mocks do
projeto; não são prova de isolamento de rede no sistema operacional nem teste
de todos os canais em ambiente real.

Outra execução, independente das anteriores, aprovou 39 testes de identidade
de dispositivos via HTTP, acesso mobile e anexos/documentos. O cliente HTTP de
teste e dados isolados não substituem a homologação em dispositivos físicos.

Uma execução separada aprovou 44 testes de registro, ativação, atualização e
catálogo de LLM. O código e os testes indicam Qwen3.5 9B como padrão e incluem
Gemma 4 E4B; isso não verifica qual modelo um processo em funcionamento carregou
nem constitui benchmark ou homologação dos pesos instalados.

Regressão separada dos controles P0 existentes: 166 testes aprovados em uma
execução cobrindo acesso e migração de identidade por dispositivo, escopo de
memória/notificações, política de ferramentas e acesso de módulos. Esses testes
locais não homologam dispositivos físicos, todos os canais ou multiempresa, e
não devem ser somados à suíte documental como uma execução única.

Na sequência das alterações de sinal numérico e métricas, uma execução única
do recorte de fluxo documental, evidências, corpus, fontes gerenciadas e
decomposição terminou com **147 testes aprovados**, sem falhas. Os avisos foram
de depreciação de `pytest-asyncio` na instalação local. O recorte não equivale
ao CI nas outras plataformas, teste independente ou homologação do chat.

Consulta somente de leitura ao GitHub em 30/10: a execução de CI mais recente
listada para `agent/consolida-web-seguranca` continua sendo a de 28/10, ID
`40636051134`, em `b539bed`, com falha e jobs sem etapas executadas. O estado
atual de faturamento não foi verificado por essa consulta; não concluir que já
foi resolvido ou que permanece sendo a causa atual. A árvore local está adiante
e possui alterações não commitadas, portanto esse CI não valida o código atual.

O avaliador de evidências passou a apresentar, por divisão e categoria negativa,
número de casos, abstenções e respostas indevidas. Isso não prova que a razão
de uma abstenção foi identificada corretamente. O avaliador do fluxo também
registra quantos casos rotulados como conflito foram explicitamente recusados
por conflito, distinguindo-os de recusas por ausência genérica. Passaram 45
testes de corpus e evidências e, separadamente, um teste de fluxo com conflito;
Ruff e formatação passaram. Recibos anteriores não foram alterados. A contagem
mede a classificação declarada, sem validar compreensão semântica geral.

Uma regressão única do fluxo, evidências, corpus, fontes gerenciadas e
decomposição terminou com 140 testes aprovados. Ela foi iniciada antes da
alteração de sinais numéricos abaixo; portanto não comprova o estado final dessa
alteração, validado separadamente pelos testes dirigidos. Os avisos são de
depreciação do `pytest-asyncio` na versão local do Python.

O verificador literal agora diferencia números negativos e positivos usando
hífen ASCII ou o sinal Unicode `−`: perguntas com `-5` não são consideradas
numericamente cobertas por fonte com `5`, e vice-versa. Vinte testes dirigidos
do verificador passaram (53 desmarcados), incluindo ambos os sinais e
correspondência correta; Ruff e formatação passaram. A regra ainda não cobre todos
os formatos numéricos, unidades ou semântica; o verificador permanece experimental
e fora do chat. O corpus de patrimônio ainda não havia sido executado nessa etapa.

O detector experimental de conflito literal também normaliza `−` para `-`
antes de comparar valores. Foram aprovados 26 testes dirigidos de conflito e
verificação (48 desmarcados), além de Ruff e formatação. A detecção permanece
limitada a frases de estrutura literal comparável e não resolve contradições
semânticas gerais.

A comparação auxiliar de frases similares também passou a preservar o sinal
numérico, inclusive o menos Unicode; 30 testes dirigidos de conflito e verificação
passaram (48 desmarcados), além de Ruff e formatação. A comparação continua
heurística, dependente da seleção de candidatos e não prova ausência de conflitos.

O relatório de evidências informa agora `answers_not_fully_covered`: perguntas
respondíveis que receberam resposta sem cobertura integral dos trechos esperados
ou com citação inválida, estrangeira ou desconhecida. Recusas indevidas continuam
contadas separadamente; cobertura literal não comprova suficiência semântica.
Passaram 44 testes de evidência/corpus e, em execução separada, um teste do fluxo
com ledger; Ruff passou e o arquivo foi formatado. Recibos anteriores não são
recalculados e não contêm necessariamente o novo campo.

Regressão integrada posterior no corpus de desenvolvimento já observado
`evals/corpora/reembolso_composto_dev_v1.json`, com encoder local real em CPU e
4 threads, recibo `.tmp/ml-v4/flow-answer-composto-dev-continuacao-20261030.json`:
7 casos; cobertura integral das fontes citadas em 4/4 respondíveis, abstenção
em 3/3 negativos, zero fontes de outra conta entregues, citações inválidas ou
falhas do verificador. A nova contagem de recuperação encontrou 3/3 fontes
esperadas em calibração e 3/3 no teste, entre até três trechos por subconsulta.
Mediana de resposta 851,35 ms; nenhum caso excedeu os limites configurados de
2.000 ms para resposta e 100 ms para verificação. Uma execução, corpus pequeno e
já observado, sem concorrência com o LLM, revisão independente ou validação do
chat; não é aceite nem SLA. Naquela execução, o patrimônio v3 ainda não havia
sido executado; a execução posterior está registrada acima.

Foram exercitados falha e cancelamento injetados no verificador: ambos
interrompem o avaliador experimental, sem retornar resultado de sucesso. Uma
falha também preserva o conteúdo de um recibo preexistente, que continua sendo
um resultado antigo e não deve ser confundido com a execução falhada; use nome
novo por execução e confira o código de saída. O recorte com esses testes e o
bloqueio de socket durante a carga passou 4 testes (64 desmarcados); Ruff e
formatação passaram. Não é teste de cancelamento ou rede ao nível do sistema
operacional, nem garante comportamento do chat integrado.

O avaliador recusa agora ações de ciclo de vida dirigidas a documentos de outra
conta: essas ações são executadas apenas no contexto `synthetic-owner` e, antes,
uma revogação configurada para outra conta poderia ser reportada incorretamente.
Quatro testes dirigidos passaram (61 desmarcados), incluindo recusa da fonte de
outra conta e eventos pós-recuperação acionados e não acionados. Ruff passou e o
arquivo foi formatado. Essa validação diz respeito ao ensaio sintético, não é
homologação de isolamento em produção.

O relatório de corrida após recuperação agora distingue IDs cuja alteração ou
exclusão realmente ocorreu dos solicitados mas não acionados. O indicador
`source_lifecycle_tested` não considera um evento pós-recuperação não acionado
como teste realizado. Três testes dirigidos passaram (61 desmarcados), cobrindo
alteração, exclusão e fonte não selecionada; Ruff passou. A mudança é limitada ao
avaliador e não prova homologação; recibos anteriores não foram alterados.

O relatório de custo agora conta o tempo da verificação mesmo quando ela falha
e a resposta é retida; antes, a decisão final `abstain` podia ocultar a violação
de orçamento dessa etapa. A métrica de recuperação limita o ranking antes de
eliminar documentos repetidos e respeita `top_k` menor que três. Dez testes
dirigidos de orçamento e ranking passaram (53 desmarcados), assim como Ruff e
formatação. Recibos históricos não foram recalculados: o resultado anterior de
orçamento pode não refletir verificações falhas demoradas. A mudança é no
avaliador experimental, sem ativação no chat.

O avaliador agora informa por divisão quantas fontes esperadas aparecem entre
os três primeiros trechos brutos de cada subconsulta, unidos por ID de documento,
e o denominador correspondente. Se `top_k` for menor que três, informa o limite
efetivo. É recuperação por fonte nos resultados brutos, não recall semântico,
autorização efetiva ou qualidade da resposta; não representa automaticamente o
critério de aceite. Três testes dirigidos de fluxo composto e isolamento passaram
(58 desmarcados); Ruff e formatação passaram antes de acrescentar o campo do
limite efetivo. Naquela etapa o patrimônio v3 ainda não havia sido executado.

O recibo do avaliador agora registra SHA-256 de oito arquivos selecionados de
busca, proveniência, revogação, corpus e verificação, além do hash do próprio
avaliador. Esses hashes identificam alterações locais mesmo com árvore Git suja,
mas não cobrem todas as dependências, pacotes, modelos ou ambiente. O teste
dirigido confirmou os hashes de busca e verificação comparando os bytes dos
arquivos; um recorte anterior de duas verificações passou e Ruff passou. O corpus
patrimônio v3 ainda não havia sido executado e segue sem homologação.

O avaliador passou a recusar execução quando um corpus com `lifecycle`
declarado recebe condições diferentes das declaradas, inclusive condições extras.
Para corpora sem lifecycle declarado, os ensaios explícitos continuam disponíveis.
O recorte de lifecycle e hash passou 12 testes (49 desmarcados); o teste ampliado
de omissão, condição extra e correspondência correta passou separadamente. Ruff
e verificação de formatação passaram antes da última ampliação do teste. Isso
não executou o patrimônio v3 nem substitui revisão ou aceite.

O usuário considerou adequados os dois casos novos `pat-test-07` e
`pat-test-08`, com categoria `missing_fact`; registro em
`docs/ML_REVISAO_PATRIMONIO_V2.md`. A revisão não verifica a execução nem
comprova independência; na ocasião o conjunto ainda não havia sido executado e
continua sem aceite.
Após o registro foram executados nove testes dirigidos existentes de alteração,
exclusão e revogação/revalidação de fontes; todos passaram, com 67 testes
desmarcados. São regressões em ambiente de teste, não execução do patrimônio v3
ou homologação ponta a ponta.

Após a revisão dos oito casos v2 informada pelo usuário, foi criada a versão
`.tmp/ml329/holdout-candidate-patrimonio-v3.json`, com 12 documentos e 10 casos,
hash canônico `fd7d3f5fa28cfa1d5020f6c74d64c36ea63c4842dbacff619c8dd1d6eee319b4`.
O recibo `.tmp/ml329/validation-patrimonio-v3.json` registra validação estrutural
e comparação exata com nove corpora anteriores ao patrimônio, sem coincidências.
O v3 deriva do v2 e reutiliza seus casos; não é independente dele. A revisão do
usuário avaliou a versão v2 e posteriormente os dois casos acrescentados. A folha de revisão v3
está em `.tmp/ml-review/revisao-patrimonio-v3.html`.

`pat-test-07` usa `etiquetas-alterado` alterado antes da busca e `pat-test-08`
usa `cofre-excluido` excluído antes da busca. Ambos são negativos porque o
índice antigo não deve ser tratado como fonte atual. Essas condições não cobrem
alteração ou exclusão após a recuperação; essas corridas precisam de ensaios
separados. O conjunto é pequeno, draft, já observado nos ensaios posteriores e
não homologado.
Ao executar uma futura avaliação apenas após os critérios necessários, passar
explicitamente `--revoke transferencia-antiga --mutate etiquetas-alterado
--delete cofre-excluido` e o hash acima: o avaliador não aplica o lifecycle do
JSON automaticamente. A ausência de repetição literal não prova novidade
semântica nem revisão independente.

O usuário informou que os oito casos do patrimônio v2 estão adequados; a
manifestação e os fundamentos foram registrados em `docs/ML_REVISAO_PATRIMONIO_V2.md`.
Isso revisa os rótulos propostos, não prova independência nem qualidade do modelo.

### Candidato de revisão de patrimônio

Preparado `.tmp/ml329/holdout-candidate-patrimonio-v1.json`, material sintético
com 8 documentos e 7 casos, incluindo duas perguntas respondíveis de teste,
conflito, ausência e instrução maliciosa. Hash canônico:
`e276ea6b20427bf4ef0630dfe4e95133455b53a70a1365b1a4cb70e2eee7820f`.
O recibo `.tmp/ml329/validation-patrimonio-v1.json` comparou nove corpora e
encontrou zero perguntas de teste ou documentos normalizados exatamente
repetidos e zero fontes esperadas cruzando divisões. A folha local é
`.tmp/ml-review/revisao-patrimonio-v1.html`. Não foi executado no avaliador,
revisado independentemente nem congelado para aceite; a verificação não detecta
paráfrases ou fatos repetidos. Este candidato ainda não cobre revogação,
alteração ou exclusão de fontes e tem amostra pequena: precisa ser ampliado em
nova versão antes de ser considerado para aceite. Não editar o recibo existente.

Foi preparada a versão v2 em `.tmp/ml329/holdout-candidate-patrimonio-v2.json`,
com 10 documentos, 8 casos e `revoke_document_ids=["transferencia-antiga"]`.
Hash canônico `256f0bf2efb731825ba9d350429b54cc9663e72fe8ab27b77a282a6a8ac6e7fe`;
recibo `.tmp/ml329/validation-patrimonio-v2.json` compara os mesmos nove corpora
anteriores e não indica repetição literal. A folha é
`.tmp/ml-review/revisao-patrimonio-v2.html`. O v2 deriva do v1, contém seus casos
e não é independente dele; nenhum dos dois foi executado. Não tratar o recibo
como congelamento ou revisão. Persistem ausência de casos de alteração/exclusão,
amostra pequena, revisão independente e aceites operacionais.

A regressão anterior terminou com 131 testes aprovados em execução única, antes
da alteração do bloqueio do recibo; o teste específico posterior da alteração
passou separadamente. Os resultados não constituem homologação.

O preflight agora conta documentos de um candidato cujo texto normalizado é
idêntico ao de algum corpus anteriormente observado, mesmo quando o ID muda.
Também informa quantas fontes esperadas são usadas tanto na calibração como no
teste, inclusive conteúdo normalizado igual com IDs diferentes. A contagem de
fontes cruzadas é informativa: corpora históricos de
desenvolvimento podem conter esse reaproveitamento e continuam analisáveis.
O indicador de perguntas repetidas mantém seu significado anterior; a ausência
de repetição exata não comprova novidade semântica, ausência de trechos ou fatos
repetidos, revisão independente ou aprovação. Nenhum corpus foi promovido.

O recibo de validação informa agora se é substituível ou se a opção `--freeze`
recusa um arquivo já existente, registra o hash canônico esperado e declara que
imutabilidade externa, revisão independente e aceite não foram comprovados. A
verificação `exact_reuse_checks_passed` reúne as verificações exatas disponíveis;
ela não equivale a homologação. Na execução final, 43 testes de corpus e
evidências passaram; Ruff e verificação de formatação passaram nesses arquivos.
Em 30/10, a checagem de existência e a escrita foram colocadas sob o bloqueio
de arquivo compartilhado do projeto: isso serializa processos Celsius que
utilizam o mesmo bloqueio, sem impedir alterações por programas externos.
Após essa alteração, 31 testes do corpus passaram, incluindo duas gravações
concorrentes no mesmo recibo; Ruff passou. O teste concorrente usa threads e
não substitui um ensaio entre processos ou uma garantia contra software externo.

O roteiro de revisão e a página de prioridade foram corrigidos: o candidato
v4 discutido com o usuário e executado em regressões já é observado. A revisão
guiada não equivale a revisão independente. As descrições históricas abaixo de
preparação e recibos devem ser lidas conforme sua data, não como estado atual.

## Continuação do OpenCode — 30/10/2026

### Fechamento da lacuna de conflito literal

A seção "Lacuna na identificação de conflito" abaixo registra o estado em que a
regressão `test_conflict_is_not_hidden_by_a_higher_overlap_source` estava
`xfail`. O código na árvore atual já contém a correção feita na sequência: antes
da seleção por sobreposição, o avaliador compara frases dos candidatos
autorizados e marca conflito quando o texto normalizado é idêntico exceto pelos
números. A regra preserva a ordem e o sinal dos valores, ignora instruções não
confiáveis e só compara documentos diferentes. O teste passa sem `xfail`.

Foram acrescentados dois testes de não conflito: frases idênticas com os mesmos
números e frases diferentes com números diferentes. O recorte de fluxo,
evidências, corpus, fontes gerenciadas e decomposição passou **127 testes** em
uma execução; Ruff check e `ruff format --check` passaram nos arquivos
alterados. A regra continua literal: não cobre paráfrases, negações, datas de
vigência, todos os formatos numéricos ou suficiência semântica.

### Reexecução da regressão guiada observada

O corpus observado `evals/corpora/laboratorio_regressao_guiada_v1.json`
continua `draft`, com hash canônico
`2dbcf492a1fcc494c04ec9802d973889c8c95394d2b8c85ca77e440c78d99cf2` e revogação
declarada de `calibracao-antiga`. Cinco execuções com o avaliador atual
(`evaluator_sha256` iniciado por `bb7447527b64`; quatro sem amostragem de
recursos e uma com amostragem) foram registradas em:

- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads2-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads4-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-repeat-20261030.json`
- `.tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-resources-20261030.json`

Todas mantiveram cobertura 5/5 dos casos respondíveis, 4/4 abstenções nos
negativos, 0 recusa indevida, 0 resposta sem fonte, 0 citação inválida ou de
outra conta e 0 falha de auditoria. O conflito `lab-test-05` foi classificado
como `conflicting_evidence`; `lab-cal-02`, `lab-test-06` e `lab-test-07` foram
classificados como `insufficient_evidence`, sem atribuir causa específica.

O custo continua dependente do número de threads do encoder e não passou nos
ajustes padrão. Com 2 threads, três casos excederam 2.000 ms (máximo 4.026,54
ms). Com 4 threads, dois excederam (máximo 2.543,62 ms). Com 8 threads, três
execuções ficaram dentro do orçamento operacional de 2.000/100 ms (máximos
1.690,28, 1.794,21 e 1.663,18 ms; mediana da resposta 711,16, 825,37 e 705,43
ms; mediana de codificação 368,83, 399,28 e 361,60 ms). Uma execução amostrou
RSS de pico de 1,70 GiB, 96,83 s de CPU (usuário+sistema) e 14,67 s de duração
observada. A amostra é pequena, a carga da máquina não foi controlada e os
ensaios de custo originais não tinham concorrência com o LLM nem medição da
interface; as sondas complementares de 30/10 estão abaixo. A amostragem de RSS
pode perder picos breves e não mede VRAM ou memória do sistema.

Comando reproduzível (a opção de threads é somente do avaliador; o padrão é 2):

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run `
  --corpus evals/corpora/laboratorio_regressao_guiada_v1.json `
  --expected-corpus-sha256 2dbcf492a1fcc494c04ec9802d973889c8c95394d2b8c85ca77e440c78d99cf2 `
  --revoke calibracao-antiga --encoder-threads 8 --sample-process-resources `
  --output .tmp/ml-v4/flow-answer-guided-conflict-fix-threads8-resources-20261030.json
```

**Não ativar `torch.set_num_threads(8)` no produto com esta evidência.**
`torch.set_num_threads` é global ao processo e pode competir com o LLM e a UI;
antes de qualquer uso, ainda são necessários ensaios representativos de
chat/pintura, VRAM e um limite de threads por cenário. O caminho GPU passou nas
sondas, mas o fallback CPU estourou o orçamento com 6 e 8 threads; as sondas
abaixo não bastam para ativar o ajuste. O orçamento aprovado de 2.000/100 ms permanece
restrito a `cli_offline`/V1; esta reexecução é observada e não é aceite, SLA ou
validação independente. Não reclassificar recibos anteriores.

### Sondas de responsividade e concorrência — 30/10

Sondas locais complementares foram executadas, sem alterar o produto:

- Interface: `.tmp/ml-v4/probe_encoder_threads_ui.py` usou `QCoreApplication`
  offscreen e timer de 16 ms enquanto o encoder CPU processava 10 consultas
  sintéticas em memória. Até 8 threads, o timer manteve mediana de 15,99–16,00 ms
  e máximo de 22,59 ms, sem intervalos acima de 50, 100 ou 200 ms. A codificação
  das 10 consultas caiu de 10.371,01 ms (2 threads) para 5.435,96 ms (4 threads)
  e 4.105,01 ms (8 threads). Não houve widgets, pintura, entrada de usuário,
  LLM, GPU ou documentos; o jitter inclui SO e GIL. Recibo:
  `.tmp/ml-v4/encoder-threads-ui-probe-20261030.json`.
- Concorrência LLM/encoder: `Qwen3.5-9B-Q4_K_M` local gerou continuamente em
  processo separado, com Vulkan, enquanto o avaliador executava o corpus
  observado com 8 threads. A vazão caiu de 38,71 para 38,18 tokens/s (razão
  0,9863; cerca de 1,4% menor) e o avaliador permaneceu em 708,99 ms de mediana
  e 1.708,10 ms de máximo, sem caso acima de 2.000/100 ms. A qualidade repetiu
  cobertura 5/5, abstenção 4/4 nos negativos e zero citação inválida, fonte
  estrangeira ou falha de auditoria. A janela de geração cobriu 23,85 s do
  ensaio de 24,05 s. Recibo consolidado:
  `.tmp/ml-v4/llm-encoder-concurrency-20261030.json`; componentes:
  `.tmp/ml-v4/llm-concurrency-baseline-20261030.json`,
  `.tmp/ml-v4/llm-concurrency-generation-20261030.json` e
  `.tmp/ml-v4/flow-answer-guided-llm-concurrency-20261030.json`.
- Fallback CPU: forçar o mesmo `Qwen3.5-9B` em CPU (`n_gpu_layers=0`) reduziu a
  vazão de 5,68 para 4,88 tokens/s (razão 0,8592; ~14,1% menor) e levou o
  avaliador a 1.181,93 ms de mediana e 2.738,92 ms de máximo. Dois casos
  excederam o orçamento (`lab-test-02`, resposta e verificação; `lab-test-03`,
  resposta), com `within_budget=false`; a qualidade continuou 5/5 e 4/4, sem
  falha de citação, fonte estrangeira ou auditoria. Recibo consolidado:
  `.tmp/ml-v4/llm-encoder-concurrency-cpu-20261030.json`; componentes:
  `.tmp/ml-v4/llm-concurrency-cpu-baseline-20261030.json`,
  `.tmp/ml-v4/llm-concurrency-cpu-generation-20261030.json` e
  `.tmp/ml-v4/flow-answer-guided-llm-concurrency-cpu-20261030.json`. As gerações
  CPU foram limitadas a 64 tokens; a razão compara baseline e concorrente dentro
  do mesmo cenário.
- Fallback CPU com 6 threads: a vazão foi 5,14 tokens/s (razão 0,9049), mas o
  avaliador piorou para 1.240,97 ms de mediana e 3.095,14 ms de máximo, com dois
  casos acima do orçamento e `within_budget=false`. Reduzir de 8 para 6 threads
  não resolveu o fallback CPU. Recibo:
  `.tmp/ml-v4/llm-encoder-concurrency-cpu-t6-20261030.json`.
- VRAM do LLM na GPU: probe separado de 16 tokens amostrou os contadores
  `GPUProcessMemory`/`GPUAdapterMemory` via `Get-CimInstance`. O processo do LLM
  atingiu 5.444,16 MiB dedicados, 866,84 MiB compartilhados e 6.311,0 MiB
  simultâneos em 5,39 s; o adaptador dedicado subiu de 1.460,52 para 6.919,41
  MiB (delta 5.458,89 MiB) e o RSS foi 5.927,75 MiB. O modelo tem 5,24 GiB. O
  probe gerou 45 respostas de 16 tokens em 20,12 s a 35,79 tokens/s; o
  `Get-CimInstance` adiciona carga, então essa taxa não é comparável ao ensaio
  limpo. Recibos: `.tmp/ml-v4/vram-probe-20261030.json`,
  `.tmp/ml-v4/vram-summary-20261030.json` e
  `.tmp/ml-v4/vram-llm-20261030.json`; scripts:
  `.tmp/ml-v4/probe_vram.ps1` e `.tmp/ml-v4/analyze_vram.py`.
- Limitações: uma execução por configuração, corpus já observado, carga e
  térmica não controladas; o LLM gerou continuamente durante toda a janela, um
  teste de estresse e não uma única resposta de chat; LLM e encoder rodaram em
  processos separados, sem chat real ou pintura de widgets; a colocação efetiva
  das camadas na GPU não foi verificada e a VRAM foi medida apenas no probe
  separado de 16 tokens, não no fluxo completo. O ensaio GPU usou Vulkan; o
  fallback CPU foi medido separadamente e falhou o orçamento. As sondas reduzem
  a incerteza sobre contenção CPU/GPU, memória de GPU e starvation do event
  loop, mas **não autorizam** ativar `torch.set_num_threads` no produto, não
  substituem a revisão independente nem o teste congelado e não são aceite/SLA.

Leitura operacional: 8 threads no encoder é candidato apenas no caminho com o
LLM offloaded para GPU. Com o LLM em CPU, 6 e 8 threads estouraram o orçamento;
não há evidência para ativar o ajuste global. Se o fallback CPU for requisito, o
fluxo documental deve ser serializado ou limitado enquanto o LLM gera, ou o
produto mantém o padrão de 2 threads e aceita o custo maior; essa decisão é de
produto e revisão, não desta sonda. Nada foi ativado.

O próximo passo continua sendo obter revisão humana independente, corrigir
rótulos e congelar o conjunto antes de executar o holdout. A estratégia de custo
para compostos precisa ser decidida sem adaptar o método a este corpus já
observado. As opções, a evidência e a recomendação estão em
`docs/ML_CUSTO_COMPOSTO_OPCOES.md`; nenhuma configuração foi alterada.

## Continuação de 29/10/2026

### Experimento de tarefas CPU do encoder — 30/10

Complemento: `--sample-process-resources` é opcional e coleta RSS do processo a
cada 100 ms, tempo de CPU e duração desde o carregamento do encoder até o fim
do ensaio. Exclui as importações anteriores, não mede memória do sistema/VRAM e
o pico amostrado pode perder picos breves. Nos mesmos dados dev e código:

| Tarefas | Mediana busca composta | Máximo resposta | RSS amostrado | CPU usuário+sistema | Duração amostrada |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 4 | 1.595,16 ms | 1.744,19 ms | 1,70 GiB | 52,19 s | 15,88 s |
| 2 | 2.023,46 ms | 2.349,45 ms | 1,70 GiB | 41,75 s | 23,05 s |

Foram execuções sequenciais únicas com instrumentação; carga externa não foi
controlada. Os tempos de CPU acumulam o trabalho de várias tarefas e podem ser
maiores que a duração. Esse ensaio de recursos não avalia concorrência com o
LLM nem a responsividade da interface. Recibos:
`.tmp/ml-v4/flow-answer-threads4-resources-dev-20261030.json` e
`.tmp/ml-v4/flow-answer-threads2-resources-dev-20261030.json`.
Os testes focados de amostragem e isolamento de rede passaram; Ruff passou.

O avaliador CLI aceita `--encoder-threads` (inteiros 1 a 8, padrão 2), registra
o valor efetivamente configurado para o encoder real e não altera configurações
do Celsius. Seis testes de validação/default passaram; Ruff passou. Sequência
4, 2, 4, 2 no corpus composto dev (CPU, sem lote) produziu:

| Tarefas | Mediana codificação | Mediana busca composta | Maior resposta |
| ---: | ---: | ---: | ---: |
| 4 | 332,08 ms | 1.217,26 ms | 1.310,14 ms |
| 2 | 667,31 ms | 2.117,35 ms | 2.388,61 ms |
| 4 | 435,87 ms | 1.533,10 ms | 1.667,91 ms |
| 2 | 775,83 ms | 2.058,79 ms | 2.275,25 ms |

As decisões e a ordem de documentos recuperados coincidiram nos sete casos;
quatro respondíveis cobertos e três negativos abstidos em cada execução, sem
fonte estrangeira, citação inválida ou falha de auditoria. Os dois ensaios com
quatro ficaram abaixo do orçamento operacional; os com dois o ultrapassaram.
A comparação é pequena, sem controle total da carga, não mede pico de CPU/RAM
nem concorrência com o LLM, não é SLA ou validação independente. A opção não
foi ativada no produto; `torch.set_num_threads` é global ao processo e exige
avaliação cuidadosa antes de qualquer uso em produção. Recibos locais:
`.tmp/ml-v4/flow-answer-threads4-dev-20261030.json`,
`.tmp/ml-v4/flow-answer-threads2-pair-dev-20261030.json`,
`.tmp/ml-v4/flow-answer-threads4-repeat-dev-20261030.json` e
`.tmp/ml-v4/flow-answer-threads2-repeat-dev-20261030.json`.

### Lacuna na identificação de conflito — 30/10

Continuação: o avaliador agora compara frases com estrutura textual idêntica e
valores numéricos diferentes entre documentos relevantes, inclusive quando um
deles tem pontuação menor. A comparação exige pelo menos duas palavras de
conteúdo da pergunta; mantém a lógica anterior para a seleção da resposta.
O caso antes `xfail` passou, assim como o caso de resposta legítima que havia
regredido na tentativa ampla. A suíte do avaliador e de evidências passou
**62 testes**; Ruff e a formatação passaram. Isso cobre apenas correspondência
literal e pode não detectar paráfrases, negações ou conflitos com pouco
vocabulário compartilhado; não comprova semântica nem revisão independente.
A mudança permanece no avaliador experimental, fora do chat.

Uma repetição com encoder CPU no corpus observado de regressão guiada e
revogação da fonte antiga manteve cobertura dos 5 casos respondíveis, recusou
os 4 negativos e detectou o conflito conhecido; zero fontes estrangeiras,
citações inválidas ou falhas de auditoria. Três casos excederam 2.000 ms.
Recibo `.tmp/ml-v4/flow-answer-guided-literal-conflict-20261030.json`.
Não é teste independente, prova semântica ou aprovação de desempenho.
Um teste adicional confirmou que frases contraditórias compartilhando apenas
uma palavra com a pergunta não disparam a nova verificação literal; os dois
testes dirigidos de conflito e de assunto diferente passaram em outra execução.
Em seguida, a comparação literal passou a preservar a sequência e o sinal dos
números: testes cobrem troca de valores entre campos e valores negativos versus
positivos. O recorte completo do avaliador e de evidências passou **65 testes**.
Essas regras continuam literais, sem compreensão de contexto, datas de vigência,
paráfrases, todos os formatos numéricos ou garantia semântica; permanecem no
avaliador experimental e não encerram a validação independente.

Foi reproduzido um caso em que duas fontes relevantes divergem, mas a fonte
com menor sobreposição de palavras não chega à verificação de conflito. Naquele
estado, a regressão `test_conflict_is_not_hidden_by_a_higher_overlap_source` foi
marcada `xfail(strict=True)` para evidenciar a falha; a correção posterior está
registrada na seção do topo e o teste passou sem `xfail`. A tentativa
de incluir todas as fontes acima do limiar causou recusa indevida na suíte
existente (48 passaram, uma falhou; cobertura de teste caiu de 1,0 para 0,667),
e foi revertida. Após a reversão, o teste existente passou e o novo permaneceu
como falha esperada; Ruff passou. Precisamos distinguir fontes comparáveis sem
adaptar a regra ao teste já observado, avaliar falsos conflitos e obter revisão
independente antes da integração ao chat.

O avaliador de evidências agora informa `false_abstentions`,
`false_abstention_rate` e `negative_abstentions` por split, além da cobertura
e das respostas sem fonte. Isso torna visível quando uma alteração conservadora
recusa perguntas respondíveis; não altera os gates existentes nem certifica
suficiência semântica. Os recortes de corpus e evidências passaram **39 testes**
em uma execução; Ruff passou. Recibos anteriores não foram reescritos.

Na repetição CPU da regressão guiada já observada, com fonte antiga revogada,
houve 0/5 recusas indevidas e 4/4 abstenções nos negativos; conflito foi marcado
`conflicting_evidence` e as outras três recusas como `insufficient_evidence`,
sem alegar uma causa específica. Três casos excederam 2.000 ms; o orçamento
não passou. O resultado não comprova suficiência semântica nem qualidade em
conjunto independente. Recibo novo:
`.tmp/ml-v4/flow-answer-guided-regression-metrics-20261030.json`.

### Continuação após a regressão guiada

O avaliador deixou de atribuir uma recusa a uma causa específica apenas porque
uma passagem rejeitada teve alguma sobreposição com a pergunta. Quando há
passagens rejeitadas e não há evidência suficiente, o motivo é conservador
`insufficient_evidence`; os motivos individuais permanecem nos diagnósticos
`rejected_sources`. Na ausência de rejeições, mantém `missing_evidence`; um
conflito detectado continua `conflicting_evidence`. Não se infere se existe
documento de outra conta nem se uma instrução rejeitada causou a recusa.
O recorte `tests/test_document_flow_answer.py` passou **48 testes**, incluindo
rejeição não relacionada; Ruff passou. A mudança é no avaliador experimental,
não no chat. Não reclassificar recibos históricos nem afirmar que o sistema
identifica corretamente a causa sem uma avaliação própria.

### Continuação em 30/10: revisão guiada

A revisão guiada originou `evals/corpora/laboratorio_regressao_guiada_v1.json`,
hash `2dbcf492a1fcc494c04ec9802d973889c8c95394d2b8c85ca77e440c78d99cf2`.
Quatro perguntas foram corrigidas com histórico das versões e das sugestões do
assistente; o v4 original foi preservado. É corpus observado de regressão,
`draft`, não conjunto independente. Folha local:
`.tmp/ml-review/revisao-guiada-corrigida-v1.html`. A validação do corpus e o
recorte de revisão passaram **26 testes**, e Ruff passou. Ver
`docs/ML_REVISAO_GUIADA_RESULTADOS.md` para a origem das correções.

Regressão CPU com o encoder local e revogação de `calibracao-antiga`: cinco
respondíveis cobertos, quatro negativos abstidos, nenhuma fonte estrangeira,
citação inválida ou falha de auditoria. O conflito foi identificado. No recibo
anterior, os negativos de outra conta e de ausência tinham motivo
`untrusted_instruction`; nos recibos posteriores, o motivo final passou a
`insufficient_evidence` e a rejeição da fonte `injecao` ficou em
`rejected_sources` (`untrusted_instruction`). Ver
`docs/ML_DIAGNOSTICO_ABSTENCOES.md`. Dois casos compostos ultrapassaram 2.000 ms
(2.550,60 e 3.074,80 ms). Recibo
`.tmp/ml-v4/flow-answer-guided-regression-20261030.json`. Não é aceite: o
conjunto é observado e a suficiência semântica continua pendente. Investigar os
motivos de abstenção e o custo sem adaptar o teste independente a esses casos.

### Revisão guiada realizada na conversa

O usuário conferiu as fontes dos nove casos. Os resultados e pendências estão
em `docs/ML_REVISAO_GUIADA_RESULTADOS.md`; as confirmações locais estão em
`.tmp/ml-review/review-candidate-v4-user-confirmations.json`. Houve explicações
e sugestões do assistente, portanto não declarar revisão independente/cega.
O corpus v4 não foi modificado por essa revisão. Preparar nova versão para as
correções identificadas, preservando histórico e sem inferir aceite global.

### Folha concreta para revisão humana

O novo `scripts/prepare_document_review.py` gera uma folha HTML local a partir
de um corpus explicitamente fornecido sob `.tmp/ml329`, com saída restrita a
`.tmp/ml-review`. Escapa o conteúdo, bloqueia scripts/recursos externos por CSP,
limita a entrada, grava por substituição atômica e recusa sobrescrever uma folha
existente sob bloqueio cooperativo. Aceita apenas origem declarada sintética;
isso não prova, por si só, a origem real. Os 25 testes de corpus/revisão passaram
em uma execução; Ruff passou.

Folha preparada: `.tmp/ml-review/revisao-candidato-v4-20261029.html`, com 11
documentos e 9 casos do candidato v4 e hash canônico
`b286e39b25a0129cc639525ebd558bbfa40c3e42fa9282c8bd93e515137939ab`.
Não executa inferência nem muda corpus, configurações, revisão ou aceite. A folha
mostra rótulos e passagens propostas, não respostas reais do modelo; permite
revisar as anotações antes do congelamento. A avaliação das respostas efetivas
é etapa posterior. Permanece necessária a revisão independente real.

```powershell
.venv\Scripts\python.exe -m scripts.prepare_document_review --input .tmp/ml329/holdout-candidate-20261028-v4.json --output .tmp/ml-review/revisao-candidato-v4-20261029.html
```

A folha já existe; usar outro nome versionado se for preciso gerar nova versão.
Não copiar o corpus para desenvolvimento nem usá-lo para ajustar o método.

### Opção de codificação em lote — somente avaliador

Foi implementado `--batch-query-encoding`, desligado por padrão, no avaliador
CLI. Prepara no máximo quatro subconsultas de um caso em uma chamada ao encoder,
reutiliza apenas esses vetores durante o caso e limpa a preparação no próximo.
As buscas e revalidações continuam individuais. O custo da preparação entra
na recuperação total e em `batch_query_encoding_ms`; não comparar apenas
`dense_search_ms` ou `query_encoding_ms` por subconsulta, que excluem essa
preparação. Não há cache persistente nem ativação no chat ou nas configurações.

Os 47 testes do avaliador passaram, incluindo execução com a opção ligada e
desligada, limite de lote e descarte entre casos. Em duas execuções consecutivas
no corpus composto dev com hash fixado, os tempos totais dos três compostos
foram:

| Caso dev | Em lote (ms) | Individual (ms) |
| --- | ---: | ---: |
| dev-cal-02 | 2.807,97 | 2.397,28 |
| dev-test-02 | 2.637,53 | 2.389,20 |
| dev-test-04 (abstenção) | 1.940,80 | 1.977,56 |

Ambas excederam 2.000 ms em dois casos; ambas tiveram zero falha de auditoria,
citação e fonte estrangeira. O lote manteve cobertura dos quatro casos
respondíveis nos dois splits e recusou os três negativos nesse conjunto de
desenvolvimento. A amostra é pequena, sem controle total da carga da máquina;
não prova regressão estatística nem ganho geral. **Não promover o lote ao
produto** com esses resultados. Recibos:
`.tmp/ml-v4/flow-answer-batch-dev-20261029.json` e
`.tmp/ml-v4/flow-answer-sequential-pair-20261029.json`. O holdout não foi executado.

O próximo trabalho deve considerar uma estratégia de custo que não dependa
desse lote, preservando evidência suficiente e os controles de acesso. O teste
independente, a revisão humana e a integração controlada ao chat seguem abertos.

- A medição passou a registrar `query_encoding_ms` por subconsulta e
  `median_query_encoding_ms`, conservando o objeto original do encoder e
  instrumentando apenas sua chamada `encode` durante o ensaio. No corpus de
  desenvolvimento fixado pelo hash já registrado, a execução v2 teve medianas
  de 747,61 ms de codificação, 916,27 ms de busca densa (inclui codificação) e
  133,47 ms de resolução de fonte. São medianas de amostra pequena, não uma
  decomposição exata de um mesmo caso. Um caso excedeu o limite: máximo de
  2.417,09 ms; zero falha de auditoria, citação ou fonte estrangeira.
  Recibo `.tmp/ml-v4/flow-answer-encoding-cost-v2-20261029.json`.
  O relatório sem `v2` usou inicialmente um proxy do modelo e mudou o ramo
  de processamento por CPU na indexação; não usar aquele relatório como
  comparação de custo do caminho original. Antes do ajuste, 45 testes do
  avaliador passaram; depois do ajuste, dois testes focados no custo composto
  e bloqueio offline passaram em execução separada. Ruff passou.

- `ai/rag.py` passou a separar interrogações preposicionadas explícitas, como
  `e em quantos dias`, preservando a preposição; testes dirigidos incluem
  perguntas que não devem ser divididas. O conjunto de aceite candidato não
  foi executado, revisado ou declarado independente.
- Na sondagem de desenvolvimento já observada, a pergunta composta passou de
  1/2 para 2/2 passagens esperadas, mas levou 2.163,62 ms, acima do limite
  operacional de 2.000 ms. Recibo local:
  `.tmp/ml-v4/flow-answer-prepositional-dev-20261029.json`. Não é teste
  independente, aceite de qualidade ou SLA.
- Uma tentativa anterior da sondagem foi interrompida após uma biblioteca
  acessar a API do Hugging Face durante inicialização; o corpus era fictício.
  O bloqueio de conexões Python e as variáveis offline/telemetria foram movidos
  para antes das importações e carga do encoder em
  `scripts/evaluate_document_flow_answer.py`. Um teste tenta conectar durante a
  fábrica do encoder e confirma a rejeição; o ensaio subsequente concluiu com o
  modelo local. É bloqueio de sockets Python, não firewall do sistema nem prova
  geral de isolamento de subprocessos ou extensões nativas.
- Antes da alteração offline, **79 testes dirigidos** passaram em uma execução;
  depois, **13 testes** focados no bloqueio e na decomposição passaram em outra.
  Após ambas as alterações, **57 testes** do avaliador e da decomposição
  passaram em uma terceira execução. Não somar execuções nem tratá-las como
  teste completo do estado final.
- Na retomada de 29/10/2026, nenhum processo Python/Celsius estava ativo. Os
  recortes dirigidos passaram em execuções separadas: **54 testes**
  (decomposição, top-k autorizado, fontes gerenciadas e evidências), **115
  testes** (fluxo, fontes, corpus, evidências e decomposição) e **119 testes**
  (concorrência, cache, revogação e fluxo). O hash e o recibo do candidato v4
  foram conferidos; ele não foi executado. Nenhum código de produto foi
  alterado nessa verificação; Ruff check, `ruff format --check` e
  `git diff --check` passaram. Não somar os recortes.

## Objetivo e limites

A prioridade aprovada é concluir um fluxo documental pequeno e confiável:
indexar, buscar fontes autorizadas, citar, reconhecer ausência ou conflito e
entregar. As proteções de conta, permissão, revogação e funcionamento local são
parte do trabalho. Não iniciar novas frentes ML.3.36+ desconectadas desse fluxo
enquanto seus gates não forem cumpridos. O plano geral ML.0–ML.11 não está
concluído e não deve ser descrito como homologado.

O usuário deseja Qwen3.5 9B como modelo principal; Qwen3.5 4B e Gemma 4 E4B
são alternativas registradas. Não trocar configurações ou modelos por suposição.
Não foi verificado nesta captura qual modelo está carregado em uma instância
ativa. Pesquisa com serviços online não deve receber documentos, memórias,
credenciais ou dados reais sem autorização e controles apropriados.

## Estado do repositório nesta captura

- Branch `agent/consolida-web-seguranca`, HEAD `c1971c6`; `git status -sb`
  informa seis commits locais à frente do remoto. Confirme o estado novamente:
  o usuário ou outro agente pode mudar a árvore após esta captura.
- Há alterações **não commitadas** nos arquivos abaixo. Elas estão no próprio
  projeto, não em uma cópia de teste. Não executar reset, clean, checkout
  destrutivo ou staging/commit indiscriminado; existem também muitos arquivos
  não rastreados preexistentes, alguns potencialmente privados.
- `docs/ML_REVISAO_HUMANA_FLUXO_DOCUMENTAL.md` é novo e não rastreado. Este
  handoff também é novo; preserve ambos mesmo que não apareçam em `git diff`.
- Os diretórios `.tmp` contêm recibos locais e também podem conter informações
  privadas. Não compartilhar nem incluir em commits por atacado.

## Mudanças não commitadas deste recorte

| Arquivo | Estado e propósito |
| --- | --- |
| `ai/rag.py` | Em buscas compostas, captura a conta, recusa mudança de identidade e revalida os trechos reunidos antes de retorná-los. Esta alteração está no caminho normal de busca do produto. O chat já revalida novamente antes da entrega. |
| `core/rag_source_provenance.py` | Exige que o nome exibido do trecho gerenciado corresponda ao nome do registro atual, além de verificar a revisão, o arquivo e a passagem. Um trecho com nome diferente fica indisponível até reindexação legítima; não editar automaticamente índices ou dados reais. |
| `scripts/benchmark_ml312_concurrency.py`, `tests/test_ml312_concurrency.py` | Ajustam os exemplos fictícios de concorrência ao contrato de nomes e mantêm o teste de revogação significativo. Não alteram dados reais. |
| `core/structured_evidence.py`, `core/rag_catalog.py` | Snapshot gerenciado inclui ID do registro documental validado; assinatura de evidência inclui esse vínculo. A ponte usada pelo avaliador continua experimental. |
| `evals/rag_answer_verification.py` | Auditoria exige conta e atividade explícitas, vínculo de trecho/documento, citações literais e resposta exatamente extrativa; confere conteúdo nas passagens citadas. Não prova entailment semântico. |
| `scripts/evaluate_document_flow_answer.py` | Avaliador CLI usa registro validado, restringe corpus ao cenário sintético que implementa, valida IDs usados como nomes de arquivo e evita alegar que a origem declarada é verificada. Limites e medições de tempo inválidos são recusados; sem observação suficiente, o orçamento fica inconclusivo. Mede custo por subconsulta, busca densa e resolução de fonte, e aceita `--expected-corpus-sha256` para interromper antes do encoder se o corpus divergir. |
| `evals/rag_corpus.py`, `scripts/validate_rag_corpus.py` | Verificação opcional de repetição exata de perguntas de teste em corpora anteriores com `--prior`. O validador aceita `--freeze`, recusa sobrescrever recibo existente e valida metadados de lifecycle (revogação, mutação e exclusão), sem confirmar que foram aplicados na execução. Não detecta todas as paráfrases, não comprova independência ou revisão e não congela o teste. |
| `tests/test_document_flow_answer.py`, `tests/test_managed_structured_source.py`, `tests/test_rag_corpus.py`, `tests/test_rag_query_decomposition.py` | Regressões para as alterações acima, incluindo custo por subconsulta, hash fixado, corpus dev, descoberta de documentos, `--freeze` e validação de lifecycle. |
| `evals/corpora/reembolso_composto_dev_v1.json` | Corpus sintético de desenvolvimento para custo composto: 7 documentos, 7 casos, 3 compostos. É `draft`, observado e não independente; não é holdout nem conjunto de aceite. |
| `docs/ML_CONTINUIDADE_20261028.md`, `docs/ML_REVISAO_HUMANA_FLUXO_DOCUMENTAL.md` | Histórico, resultados, limitações e roteiro para a futura revisão independente. |

O baseline extrativo e sua auditoria **não estão integrados ao chat**; não
promover o ensaio CLI a funcionalidade aprovada. O chat existente e as
operações legítimas precisam continuar funcionando. A proteção em `ai/rag.py`
está no código do produto; um processo já iniciado pode estar usando a versão
anterior, dependendo de quando foi iniciado.

## Validação já realizada

- Na ampliação de compatibilidade, a primeira execução teve **114 aprovados e
  2 falhas**: dois cenários sintéticos de concorrência cadastravam um nome e
  indexavam outro. Após corrigir os exemplos e incluir o nome correto no teste
  de revogação, a repetição integral dos mesmos seis arquivos terminou com
  **116 aprovados** em uma execução. Abrange `test_ml312_concurrency.py`,
  `test_ml315_exact_batched.py`, `test_ml316_tenant_cache.py`,
  `test_ml318_revocation_authority.py`, `test_ml319_rollout_cache.py` e
  `test_document_flow_answer.py`. Não somar a primeira execução à repetição.
- Após vincular o nome da fonte ao registro, **48 testes dirigidos passaram**
  em uma execução (fontes gerenciadas, procedência, gravação atômica, busca
  composta e top-k autorizado). Um teste de renomeação e reindexação passou em
  execução separada. O teste anterior de nomes adulterados confirma que a
  passagem é recusada; não somar estes resultados como uma única execução.
- Após acrescentar revalidação dos trechos reunidos na busca composta, **25
  testes passaram** no recorte `test_rag_query_decomposition.py`,
  `test_managed_structured_source.py` e `test_ml324_authorized_topk.py`.
  Os novos casos exercitam ledger e índice locais, com revogação, exclusão e
  alteração da fonte depois da segunda subconsulta. As verificações não tornam
  atômica a entrega posterior; manter a revalidação do chat.
- Em execução posterior separada, **5 testes de decomposição passaram**,
  incluindo troca de identidade durante a revalidação final dos trechos.
- Após exigir conta e atividade explícitas na auditoria, **88 testes passaram**
  em um recorte de fluxo, fontes, corpus, evidências e decomposição.
- Após a alteração da busca composta, **41 testes passaram** em outro recorte:
  `test_rag_query_decomposition.py`, `test_ml324_authorized_topk.py`,
  `test_managed_structured_source.py` e `test_structured_evidence.py`. Inclui
  simulação de mudança de conta entre partes. São execuções separadas; não
  somar resultados. Ruff passou nos arquivos afetados da busca composta.
- Em 28/10/2026, após o custo composto, o holdout candidato v4 e a validação de
  lifecycle, **108 testes passaram** em uma execução no recorte de fluxo, corpus,
  decomposição, fontes gerenciadas e evidências. Ruff check e format passaram nos
  arquivos alterados.
- `git diff --check` passou; há avisos de conversão LF/CRLF do Git no Windows.
- `mypy --explicit-package-bases` foi executado e encontrou 13 erros
  preexistentes no grafo importado; não apresentar o typecheck como aprovado.
  Não repetir uma suíte ampla sem necessidade.
- Resultado histórico ML.0: 4.652 aprovados, 6 ignorados e 59 desmarcados em
  uma execução isolada anterior, com versão/snapshot e limites em
  `docs/ML0_ISOLATED_REGRESSION.md`; não é teste do estado atual completo.

Comandos reproduzíveis a partir da raiz:

```powershell
.venv\Scripts\python.exe -m pytest tests/test_rag_query_decomposition.py tests/test_ml324_authorized_topk.py tests/test_managed_structured_source.py tests/test_structured_evidence.py -q
.venv\Scripts\python.exe -m pytest tests/test_document_flow_answer.py tests/test_managed_structured_source.py tests/test_rag_corpus.py tests/test_structured_evidence.py tests/test_rag_query_decomposition.py -q
.venv\Scripts\python.exe -m ruff check ai/rag.py core/rag_catalog.py core/structured_evidence.py evals/rag_answer_verification.py evals/rag_corpus.py scripts/evaluate_document_flow_answer.py scripts/validate_rag_corpus.py tests/test_document_flow_answer.py tests/test_managed_structured_source.py tests/test_rag_corpus.py tests/test_rag_query_decomposition.py
```

O ensaio com encoder local CPU e o corpus V1 observado indexou oito documentos,
respondeu aos cinco casos rotulados respondíveis, recusou três negativos e não
registrou fonte de outra conta nem falha de citação/auditoria. Na repetição sem
outros testes do projeto em paralelo, o caso composto ultrapassou o orçamento de
2.000 ms; mediana 1.551,86 ms por resposta e 33,64 ms de verificação. Recibo
local `.tmp/ml-v4/flow-answer-isolado-20261028.json`. A carga total da máquina
não foi controlada; amostra pequena e já observada, sem aprovação de qualidade.
Não recalibrar o método no teste já observado nem tratar isso como SLA.

## Próximos passos em ordem

1. Confirmar `git status`, preservar trabalho anterior e verificar se o processo
   do Celsius está ativo antes de qualquer intervenção operacional.
2. Investigar o custo das perguntas compostas usando exemplos de desenvolvimento
   separados; medir por etapa e manter autorização e revalidação por fonte.
   Não usar o conjunto de teste observado como base de ajuste nem habilitar
   caches/atalhos experimentais sem seus gates. **Executado em 28/10/2026:**
   corpus `evals/corpora/reembolso_composto_dev_v1.json`, mediana de 2,0–2,3 s
   por caso com duas subconsultas e recibos em `docs/ML_CONTINUIDADE_20261028.md`.
   Uma sondagem preposicionada separada ("e em quantos dias") cobriu 1 de 2
   fontes, falhou o gate numérico e levou 2.020,32 ms; recibo em
   `.tmp/ml-v4/flow-answer-prepositional-gap-20261028.json`. Nenhuma mudança de
   produto foi feita.
3. Obter revisão humana independente dos rótulos, corrigir o que for apontado e
   congelar o conjunto antes de executar o holdout. Não declarar revisão
   independente ou holdout inédito sem revisão real. Seguir
   `docs/ML_REVISAO_HUMANA_FLUXO_DOCUMENTAL.md`; a verificação `--prior` só
   detecta repetição exata. Os candidatos v1/v2 foram aposentados; o v4 e o
   patrimônio v3 foram executados em regressões e são observados, não testes
   independentes. **Preparado em 30/10/2026:** novo candidato `frota v1c` em
   `.tmp/ml329/holdout-candidate-frota-v1c.json` (15 documentos e 14 casos; duas
   perguntas compostas, conflito, ausência, outra conta, instrução maliciosa,
   revogação, alteração e exclusão), hash canônico
   `3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`, validado
   estruturalmente com 0 sobreposições exatas contra 12 corpora anteriores e
   folha `.tmp/ml-review/revisao-frota-v1c-20261030.html`. Auto-revisão em
   `.tmp/ml329/frota-v1c-self-review.txt`; não é independente. A v1b foi
   preservada, mas usava proprietários que o avaliador rejeita; a v1c normaliza
   apenas os proprietários. Preflight sem encoder em
   `.tmp/ml329/preflight-frota-v1c.json`. Não revisado nem executado; após a
   revisão, congelar e executar com `--revoke reserva-antiga --mutate
   seguro-alterado --delete checklist-excluido` e o hash fixado. `--freeze`,
   `--expected-corpus-sha256` e `--preflight` já estão implementados.
4. Após critérios e revisão, avaliar respostas, citações, ausência, conflito,
   revogação, troca de conta, custo e falhas; em seguida planejar integração
   controlada ao chat com fallback e testes reais. Não alegar suficiência
   semântica só porque uma resposta copia uma fonte.
5. Preservar as quatro memórias legadas sem proprietário; organizar revisão
   administrativa segura antes de atribuir qualquer uma. Testes físicos de
   dispositivos/canais, CI hospedado e homologação multiempresa seguem abertos.

## GitHub Free

A captura enviada pelo usuário em 28/10/2026 mostrou GitHub Free, 2.000/2.000
minutos do Actions usados e franquia anunciada para renovação em quatro dias.
Também mostrou R$ 0,04 como uso faturável, sem próximo pagamento exibido; não
afirmar cobrança efetiva nem pedir cartão. Continuar testes locais e verificar
novamente o CI após a renovação, sem alterar orçamento/plano. O bloqueio
histórico não é aprovação de CI.
