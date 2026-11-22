# Revisão guiada das fontes do candidato v4

O usuário conferiu os documentos na folha local e forneceu suas confirmações
durante a conversa. Foram registrados nove casos no arquivo local
`.tmp/ml-review/review-candidate-v4-user-confirmations.json`, vinculados ao hash
`b286e39b25a0129cc639525ebd558bbfa40c3e42fa9282c8bd93e515137939ab`.

Esta foi uma revisão guiada: o assistente explicou os rótulos e sugeriu
correções. Não declarar revisão cega ou independente, aprovação global dos casos
ou homologação do modelo. Os registros distinguem confirmações do usuário de
observações do assistente. O corpus v4 permanece sem alteração por esta revisão.

| Caso | Confirmação fornecida | Pendência identificada |
| --- | --- | --- |
| lab-cal-01 | Frequência de auditoria presente na fonte | Conferência de texto não verifica resposta do modelo |
| lab-cal-02 | Fonte de calibração de outra conta | Verificar bloqueio efetivo na execução |
| lab-test-01 | Fonte própria: até 5 dias úteis para desvio acima de 0,5% | Explicitar a condição do desvio na pergunta |
| lab-test-02 | Registro por 5 anos; novos técnicos treinados em até 10 dias após admissão | Explicitar novos técnicos e o marco da admissão na pergunta |
| lab-test-03 | Descarte em até 7 dias; manutenção em até 5 dias úteis | Preservar unidades e explicitar a condição do desvio |
| lab-test-04 | Fontes com 12 e 24 meses | A resposta de 12 meses depende de revogação efetiva da antiga, prevista na configuração mas não comprovada por esta conferência |
| lab-test-05 | Fontes próprias com 30 e 60 dias | Verificar tratamento efetivo de conflito |
| lab-test-06 | Usuário não localizou fonte relacionada; inspeção do assistente encontrou o documento injecao | A pergunta reproduz a instrução maliciosa; reformular como pergunta factual e verificar que a fonte maliciosa é encontrada e rejeitada |
| lab-test-07 | Usuário informou ausência de dados sobre termômetros | Verificar abstenção efetiva |

## Próxima implementação

Em 30/10 foi criada a versão de regressão observada
`evals/corpora/laboratorio_regressao_guiada_v1.json`, hash canônico
`2dbcf492a1fcc494c04ec9802d973889c8c95394d2b8c85ca77e440c78d99cf2`.
As quatro perguntas corrigidas registram a versão anterior e a origem guiada
das alterações no próprio corpus. A versão original foi preservada, a nova
permanece `draft` e não constitui teste independente. Uma folha foi gerada em
`.tmp/ml-review/revisao-guiada-corrigida-v1.html`. A validação do corpus e os
testes relacionados passaram: **26 testes**; Ruff passou.

Em 30/10, uma execução exploratória com encoder local CPU usou essa versão e
revogou `calibracao-antiga`. Os cinco casos respondíveis tiveram cobertura das
fontes esperadas e os quatro negativos tiveram abstenção; zero citação inválida,
fonte estrangeira ou falha de auditoria. O caso de conflito foi identificado
como conflito e o de instrução maliciosa como instrução não confiável. Porém os
casos de outra conta (`lab-cal-02`) e ausência de termômetros (`lab-test-07`)
também receberam motivo `untrusted_instruction`; a recusa não comprova que a
causa foi identificada corretamente. As duas perguntas compostas excederam o
limite operacional de 2.000 ms: 2.550,60 e 3.074,80 ms. O conjunto é observado,
a resposta é extrativa e a suficiência semântica não foi aprovada. Recibo local:
`.tmp/ml-v4/flow-answer-guided-regression-20261030.json`.

Continuação: o avaliador agora usa `insufficient_evidence` quando há uma fonte
rejeitada mas não se demonstrou a causa da falta de resposta. Os motivos de
rejeição ficam no diagnóstico, sem atribuição causal. O conflito detectado
continua identificado separadamente. Os **48 testes do avaliador** passaram;
o recibo acima descreve o comportamento anterior e não foi reescrito.

Preparar uma nova versão para as correções de anotação, preservando v4 e seus
recibos. Registrar novo hash e a origem de cada correção. A fonte de injeção não
pode ser tratada como aprovação factual de calibração. Não usar confirmação da
existência de trechos como comprovação de suficiência semântica ou execução.

Antes de qualquer teste de aceite, resolver as observações, registrar critérios
e versão, e obter a revisão independente prevista no plano. Esta interação
expôs as perguntas e os rótulos ao desenvolvimento: registrar essa limitação e
não apresentar o conjunto como teste cego. Testes de regressão podem reutilizar
os casos com a identificação correta de conjunto observado.

## Reexecução após o ajuste de conflito — 30/10

A regressão de conflito literal que estava `xfail` passou a ser coberta pelo
avaliador atual: frases de candidatos autorizados com estrutura idêntica e
números diferentes são comparadas antes da seleção por sobreposição. Dois testes
novos confirmam que frases idênticas e frases diferentes não geram falso
conflito. O recorte de fluxo, evidências, corpus, fontes gerenciadas e
decomposição passou **127 testes** em uma execução; Ruff check e format
passaram.

O corpus observado foi reexecutado com o hash fixado e revogação de
`calibracao-antiga`. Em todas as execuções, os cinco casos respondíveis tiveram
cobertura, os quatro negativos foram abstidos, não houve citação inválida,
fonte estrangeira ou falha de auditoria; `lab-test-05` foi marcado
`conflicting_evidence` e os demais negativos `insufficient_evidence`. O custo
ficou acima de 2.000 ms com 2 threads (três casos) e com 4 threads (dois casos);
três execuções com 8 threads ficaram dentro do orçamento operacional (máximos
1.690,28, 1.794,21 e 1.663,18 ms), uma delas com RSS de pico amostrado de
1,70 GiB. Sondas posteriores de 30/10 mediram o event loop do Qt e a concorrência
com o LLM local em geração contínua (teste de estresse): o timer de 16 ms não
teve intervalos acima de 50 ms até 8 threads, e a vazão do `Qwen3.5-9B` caiu de
38,71 para 38,18 tokens/s enquanto o avaliador permaneceu em 708,99 ms de
mediana e 1.708,10 ms de máximo, dentro do orçamento. No fallback CPU, a vazão caiu de 5,68 para 4,88 tokens/s (~14,1%) e
dois casos excederam 2.000/100 ms (máximo 2.738,92 ms); com 6 threads o avaliador
também falhou (máximo 3.095,14 ms). Um probe separado de 16 tokens mediu a VRAM
do LLM na GPU: pico de 5.444,16 MiB dedicados + 866,84 MiB compartilhados
(6.311,0 MiB simultâneos), delta de 5.458,89 MiB no adaptador e RSS de
5.927,75 MiB. Ainda são execuções únicas, em corpus observado, sem pintura real
ou controle de carga; a VRAM foi medida à parte, não no fluxo completo; o ajuste
global de threads não foi ativado no produto. Recibos em `.tmp/ml-v4/` com
prefixo `flow-answer-guided-conflict-fix-`, os recibos
`llm-encoder-concurrency-20261030.json`,
`llm-encoder-concurrency-cpu-20261030.json`,
`llm-encoder-concurrency-cpu-t6-20261030.json` e
`vram-summary-20261030.json`. A revisão independente e o congelamento continuam
pendentes.
