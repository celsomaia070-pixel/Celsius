# Continuidade ML — 28/10/2026

Este documento registra o ponto de retomada após a regressão isolada do ML.0 e
o início do inventário V0. Ele não é um aceite do plano ML nem autoriza
publicação ou uso empresarial. O histórico local contém os checkpoints abaixo;
o envio ao remoto depende de autorização.

## Estado atual

- Código: `5aef6b5`; documentação: `144f771`, `2bdc141` e este registro.
- Branch: `agent/consolida-web-seguranca`.
- Árvore rastreada limpa; arquivos não rastreados preexistentes preservados.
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
- Os testes dirigidos de RAG, corpus, evidência, fluxo, V2, V3 e isolamento
  passaram **159 testes**; o ajuste de orçamento adicionou 1 teste e o arquivo
  do fluxo passou **22**. O benchmark ML.3.10 ficou fora do recorte por falta de
  `psutil` no ambiente. Ruff check/format e mypy passaram nos arquivos alterados.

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
- O benchmark ML.3.10 não executou neste ambiente por falta de `psutil`; não
  confundir com falha do código.

## Próximos passos

1. **V0:** concluir a revisão linha a linha dos grupos priorizados e resolver
   as fronteiras de `core/chat_service.py`, catálogo/embeddings e testes web.
   O checkpoint seletivo de 28/10/2026 já inclui os 318 caminhos triados; a
   revisão humana independente e os gates de qualidade seguem pendentes.
2. **V1:** revisar rótulos e fontes, preparar conjunto independente e congelar o
   teste antes de ajustar o método; incluir casos que possam induzir a
   decomposição a separar uma locução nominal.
3. **V2/V3:** o baseline, o recorte adversarial, a auditoria literal, a
   revogação real e as corridas pós-recuperação estão medidos. Antes do chat,
   obter revisão humana independente e, se houver modelo NLI local autorizado,
   medir entailment. Manter o fallback e os componentes experimentais fora do
   chat até os gates.
4. **V4:** o custo por etapa no canal CLI, o orçamento aprovado de 2.000/100 ms
   para `cli_offline`/V1 e os metadados de reprodutibilidade estão nos
   checkpoints locais `9236d83`/`5aef6b5`; resolver o bloqueio de faturamento e
   executar o CI, e só então discutir uso local limitado. CI hospedado e
   homologação empresarial seguem necessários.

## Arquivos de referência

- `docs/PLANO_ML_INTELLIGENCE.md`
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
- `tests/test_document_flow_answer.py`
- `evals/corpora/reembolso_adversarial_v1.json`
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
- `.tmp/ml-v0-document-flow-20261028/inventory-private.json`
- `.tmp/ml-v0-document-flow-20261028/dependency-map.json`
- `.tmp/ml329/validation-20261028.json`
