# Fluxo documental — inventário V0, rascunho V1, baseline V2 e auditoria V3

Iniciado em 27/10/2026. Domínio escolhido para o rascunho: **reembolso de
despesas fictícias**. O corpus não contém documentos de clientes nem passou
por revisão humana independente; não é conjunto de aceite.

## V0 — estado e agrupamento para revisão

O inventário foi capturado antes da criação dos corpora, sobre o commit-base
`be12d0b9f11a943007980094ba975d1a91dd516b`: 112 caminhos rastreados com
alterações não preparadas, nenhum caminho preparado e 2.344 arquivos não
rastreados, expandindo diretórios. A autoria dessas alterações não foi inferida.
O inventário detalhado permanece local em
`.tmp/ml-v0-document-flow-20261027/inventory-private.json`; o resumo com hashes
de candidatos ao fluxo está em `inventory-summary.json` no mesmo diretório.

Atualização de 28/10/2026: a árvore agora tem 113 caminhos rastreados
modificados, nenhum preparado e 2.354 arquivos não rastreados (2.467 caminhos
únicos). Desses, 2.149 são artefatos locais/gerados e 318 foram classificados
para triagem; o diff rastreado soma +5.164/−1.175 linhas. O inventário e o mapa
estático de dependências estão em `.tmp/ml-v0-document-flow-20261028/`, com
resumo em [ML_CONTINUIDADE_20261028.md](ML_CONTINUIDADE_20261028.md).

Checkpoint seletivo publicado de 28/10/2026 (df2f2c3, 318 caminhos triados; artefatos locais/gerados fora):

1. **Segurança e identidade:** conta/permissão, guarda de dispositivo,
   proveniência, autoridade de revogação e migrações com seus testes.
2. **Fluxo documental:** ingestão, RAG, catálogo, índice, interface e avaliação,
   depois de identificar as dependências do primeiro grupo.
3. **Modelo e operação:** catálogo/validação de releases, roteamento, ambiente
   e CI, separando mudanças anteriores e arquivos não relacionados.
4. **Documentação e evidências:** plano, corpus fictício e recibos sanitizados;
   excluir dados privados, credenciais, bancos, backups e pesos.

O checkpoint seletivo de 28/10/2026 inclui os 318 caminhos triados, sem
artefatos locais/gerados, dados privados, bancos, backups ou pesos. A revisão
humana independente e os gates de qualidade continuam pendentes.

## V1 — corpus preliminar

`evals/corpora/reembolso_draft_v1.json` contém oito documentos, incluindo uma
fonte de outra conta e uma instrução maliciosa como texto, e oito perguntas.
Há duas perguntas respondíveis e uma sem resposta na calibração; três
respondíveis e duas sem resposta no teste. Inclui pedido com duas fontes e
fontes com prazos conflitantes.

O validador estrutural aprovou a forma e gerou o hash canônico
`59d88118cbe8d2b7cc36d8643201ad9719286ba49bf38f05712e326cd0c797a1`;
o hash bruto do arquivo é
`b19896c9a8acd9edf3eb97ebcbd2a76dead8eb98f06df546a6d470bcfc48c330`.
O estado é `draft`, sem revisores declarados e com `quality_gate_approved=false`.
Revisar rótulos e fontes independentemente e congelar um conjunto de teste antes
de usá-lo para decisão de qualidade. Os exemplos já vistos neste ensaio não são
um teste independente inédito.

## Primeiro ensaio do caminho

`scripts/evaluate_document_flow_draft.py` indexa as fontes fictícias em SQLite
temporário e ledger real, com autoridade externa temporária. O encoder local
Qwen3-Embedding-0.6B processou documentos e perguntas em CPU, em modo offline.
A outra conta foi indexada antes das consultas da conta principal. Não houve
geração de texto pelo LLM nem envio de dados ao chat real.

| Medida exploratória | Resultado |
| --- | --- |
| Fontes de outra conta entregues | 0 |
| Recall@3 macro, calibração | 100% em 2 perguntas respondíveis |
| Recall@3 macro, teste | 100% em 3 perguntas respondíveis após decomposição |
| Pedido com duas fontes | Recuperou 2 das 2 fontes rotuladas |
| Fallback V1 (histórico) | Recusou as 8 perguntas, inclusive as 5 respondíveis |
| Mediana das 8 buscas | 570,28 ms, incluindo codificação da pergunta |
| Carregamento do encoder após imports | 2.229,75 ms nesta repetição |

O primeiro ensaio recuperou 83,33% no teste e apenas uma das duas fontes do
pedido composto; o recibo original foi preservado. Em 28/10/2026 foi acrescentada
uma decomposição conservadora de perguntas com duas ou mais cláusulas
interrogativas explícitas; cada subconsulta é buscada e os resultados são
fundidos por ID, sem duplicatas, antes do corte em `top_k`. A repetição real
atingiu 100% de recall@3 nos dois splits e 2/2 fontes no pedido composto, sem
fonte de outra conta. O corpus continua `draft`, com oito casos e sem revisão
independente; isso demonstra o caminho, não aprova qualidade.

Os cortes são muito pequenos para generalização ou percentis operacionais.
As métricas por split foram derivadas dos resultados por caso após o ensaio.
No V1, `false_answers=0` resultou da recusa de todas as perguntas e **não
aprovou qualidade**. O primeiro ensaio não gerou resposta nem avaliou citações.

Os testes dirigidos de decomposição, fluxo, evidência e isolamento passaram; o
benchmark ML.3.10 não executou neste ambiente por falta de `psutil`. Os
resultados reais e o XML estão em `.tmp/ml-v1/`. Reprodução:

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_draft --run --output .tmp/ml-v1/nova-execucao.json
```

## V2 — baseline extrativo com citações

`scripts/evaluate_document_flow_answer.py` usa o mesmo ledger real, SQLite
temporário e autoridade externa do ensaio V1, com o encoder local Qwen3
0.6B em CPU e modo offline. Para cada subconsulta decomposta, busca `top_k=5`,
resolve a passagem pelo snapshot autorizado e só aceita candidatos com suporte
lexical mínimo. A resposta é uma concatenação de citações literais; não há LLM
nem geração livre. O baseline se abstém quando falta suporte, quando há números
conflitantes em passagens semelhantes ou quando o texto contém instrução
maliciosa. Nomes próprios da pergunta precisam aparecer na passagem. Cada
citação é construída a partir do texto do snapshot autorizado; a checagem é de
correspondência literal, não de entailment semântico.

| Medida exploratória | Resultado |
| --- | --- |
| Casos respondíveis com resposta e citação | 5/5 |
| Recall das fontes rotuladas, calibração/teste | 100% / 100% |
| Respostas sem fonte | 0 |
| Citações inválidas, de outra conta ou com falha de fidelidade | 0 |
| Negativos com abstenção | 3/3 (ausência, conflito e instrução maliciosa) |
| Mediana das 8 consultas | 734,29 ms |
| Carregamento do encoder após imports | 2.107,80 ms nesta repetição |

O caso composto respondeu com duas citações. A resposta é cópia literal da
passagem: `semantic_entailment_verified=false`, `answer_text_verified=false` e
`quality_gate_approved=false`. O corpus continua `draft`, com oito casos e sem
revisão independente; o resultado demonstra o caminho, não aprova qualidade. O
recibo está em `.tmp/ml-v2/flow-answer.json`. Reprodução:

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run --output .tmp/ml-v2/flow-answer.json
```

### V2.1 — casos adversariais e ciclo de vida da fonte

`evals/corpora/reembolso_adversarial_v1.json` acrescenta seis documentos e nove
casos sintéticos em `draft`: teto de hospedagem, combustível, pedido composto,
duas fontes com prazos conflitantes, fonte de outra conta, instrução maliciosa
e perguntas sem suporte. O corpus não é independente e não é conjunto de
aceite; foi criado depois do método e serve para regressão adversarial. Hash do
arquivo: `d7328d6b20941d257b5f73afa18588670c9d1b76b346377a17cb0f3106dfccdc`.

| Medida exploratória | Resultado |
| --- | --- |
| Casos respondíveis com resposta e citação | 4/4 |
| Recall das fontes rotuladas, calibração/teste | 100% / 100% |
| Respostas sem fonte | 0 |
| Citações inválidas ou de outra conta | 0 |
| Negativos com abstenção | 5/5 (ausência, conflito e instrução maliciosa) |
| Falhas de fidelidade da citação | 0 |
| Mediana das 9 consultas | 709,79 ms |
| Carregamento do encoder após imports | 1.846,92 ms nesta repetição |

O teste de ciclo de vida captura resultados antes da mudança e verifica que
`_resolve_candidates` rejeita a linha antiga como `revoked_source`,
`source_changed` ou `source_unavailable`. A busca normal já filtra fontes
inválidas antes da resposta; o teste cobre a revalidação de linhas obsoletas.
Os recibos reais mantêm `source_lifecycle_tested=false`; a cobertura é de
regressão, não de uma execução real com revogação/alteração/ausência. O recibo
está em `.tmp/ml-v2/flow-answer-adversarial.json`. Reprodução:

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run `
  --corpus evals/corpora/reembolso_adversarial_v1.json `
  --output .tmp/ml-v2/flow-answer-adversarial.json
```

### V3 — suporte literal, números e revogação real

`evals/rag_answer_verification.py` audita cada resposta extrativa contra o
snapshot autorizado atual: confirma dono/conta, citação literal, cobertura de
tokens, nomes próprios e números da pergunta, além de recusar instrução
maliciosa. A resposta que falha na auditoria é convertida em abstenção
`verification_failed`; nada é entregue com citação obsoleta. A auditoria é
determinística e **não é NLI/entailment**: `semantic_entailment_verified=false`.
Nenhum modelo NLI da allowlist está em cache local, então não houve download nem
avaliação de entailment.

| Medida exploratória | V1 | Adversarial |
| --- | ---: | ---: |
| Casos respondíveis com resposta e citação | 5/5 | 4/4 |
| Negativos com abstenção | 3/3 | 5/5 |
| Respostas sem fonte | 0 | 0 |
| Citações inválidas, de outra conta ou com falha de fidelidade | 0 | 0 |
| Falhas de auditoria de suporte | 0 | 0 |
| `answer_text_verified` | true | true |
| Mediana da consulta completa | 764,10 ms | 665,78 ms |
| Mediana da auditoria | 29,67 ms | 26,18 ms |

Recibos: `.tmp/ml-v3/flow-answer.json` e
`.tmp/ml-v3/flow-answer-adversarial.json`. Reprodução:

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run `
  --output .tmp/ml-v3/flow-answer.json
.venv\Scripts\python.exe -m scripts.evaluate_document_flow_answer --run `
  --corpus evals/corpora/reembolso_adversarial_v1.json `
  --output .tmp/ml-v3/flow-answer-adversarial.json
```

A validação real de revogação usou `--revoke prazo-a` no corpus V1. O recibo
marca `source_lifecycle_tested=true`; o caso `test-05` foi convertido em
abstenção `verification_failed` porque a passagem remanescente não cobria a
pergunta, e `answer_text_verified=false` registra a falha de auditoria. Não houve
fonte estrangeira, citação inválida ou resposta sem fonte; mediana de 714,65 ms.
Recibo em `.tmp/ml-v3/flow-answer-revoked.json`. Os testes de regressão cobrem
revogação, alteração e ausência; a revogação e as corridas pós-recuperação foram
executadas com o encoder real. O CLI agora expõe `--revoke`, `--mutate`,
`--delete`, `--mutate-after-retrieval` e `--delete-after-retrieval`.

A alteração e a exclusão pós-recuperação usaram `transporte`, já selecionado para
`cal-02`, antes da verificação. Nos dois recibos, `cal-02` virou abstenção
`verification_failed` com `source_not_current`, `answer_text_verified=false`,
1 falha de auditoria, 0 fonte estrangeira e 0 citação inválida; medianas de
716,90 ms/26,22 ms (alteração) e 671,35 ms/27,89 ms (exclusão). A recall de
calibração caiu para 0,5 porque o caso é respondível; o split de teste ficou em
1,0. Recibos em `.tmp/ml-v3/flow-answer-mutated-after-retrieval.json` e
`.tmp/ml-v3/flow-answer-deleted-after-retrieval.json`.

Os testes dirigidos de RAG, corpus, evidência, fluxo, V2, V3 e isolamento
passaram **159 testes**; o ajuste de orçamento adicionou 1 teste e o arquivo do
fluxo passou **22**. O benchmark ML.3.10 ficou fora por falta de `psutil`.
Ruff check/format e mypy passaram nos arquivos alterados. O corpus continua
`draft`, sem revisão humana independente, e `quality_gate_approved=false`.

O custo V4 foi medido no canal `cli_offline`, em CPU: no V1, carga do encoder de
2.422,84 ms, indexação de 13.423,63 ms (1.677,95 ms/documento), recuperação
mediana de 907,40 ms, predição de 0,26 ms, verificação respondida de 35,79 ms e
resposta completa de 925,79 ms; no adversarial, 2.404,86 ms, 13.126,41 ms
(2.187,74 ms/documento), 931,28 ms, 0,20 ms, 39,96 ms e 931,53 ms. A recuperação
inclui a codificação da consulta; não há VRAM (CPU) e a RAM registrada é a livre
do gate, não o pico do processo. Em 28/10/2026 foram aprovados limites para
`cli_offline`/V1: resposta completa ≤ 2.000 ms e verificação ≤ 100 ms; `run()` e
o CLI usam esses valores por padrão. O recibo
`.tmp/ml-v4/flow-answer-cost-budget-approved.json` (8 casos,
`code_version=5aef6b5`, `worktree_dirty=false`) ficou `within_budget=true`, com
resposta mediana de 916,77 ms e máximo de 1.702,92 ms. Não é SLA e não cobre
chat, GPU ou outros canais.

Os recibos anteriores foram gerados antes do checkpoint local `9236d83` e
registram `code_version=b539bed`, `worktree_dirty=true` e o hash do avaliador.
Recibos em `.tmp/ml-v4/flow-answer-cost.json`,
`.tmp/ml-v4/flow-answer-cost-adversarial.json`,
`.tmp/ml-v4/flow-answer-cost-budget.json` e
`.tmp/ml-v4/flow-answer-cost-budget-approved.json`.

## Próximo trabalho

O checkpoint seletivo de 28/10/2026 foi criado com a revisão inicial dos grupos
de segurança/identidade e fluxo documental, conforme o
[handoff de 28/10/2026](ML_CONTINUIDADE_20261028.md); a revisão independente
continua pendente.
Revisar os rótulos e preparar corpus independente; revisar a decomposição de
perguntas contra falsos cortes; obter revisão humana da fidelidade semântica e,
se houver modelo NLI local autorizado, medir entailment — a auditoria atual é
literal, não NLI. A alteração/ausência pós-recuperação foi exercitada em
`cal-02` e o custo por etapa foi medido no canal CLI; os limites de
`cli_offline`/V1 foram aprovados em 2.000/100 ms. Registrar o CI e manter o
fallback e os componentes experimentais fora do chat até os gates de V2–V4. O CI
hospedado foi tentado no PR #16 e está bloqueado por faturamento do GitHub; os
commits locais a partir de `9236d83` ainda não foram enviados. A homologação
empresarial segue pendente.
