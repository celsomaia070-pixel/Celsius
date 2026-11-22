# Pré-protocolo — frota v1c

Registrado em 30/10/2026, antes da revisão humana e da execução. O objetivo é
verificar o fluxo documental experimental local e identificar pendências; não é
autorização de uso em produção nem homologação independente. Os rótulos ainda
não foram revisados de forma independente; o conjunto não foi executado nem
congelado. Se a revisão alterar casos ou trechos, o hash e este protocolo devem
ser atualizados antes da execução.

Histórico: a v1 inicial foi preservada. A v1b trocou `fleet-test-06` por um fato
sem proximidade lexical relevante, mas usava proprietários
`synthetic-fleet-owner`/`synthetic-fleet-other`, que o avaliador rejeita. A v1c
normaliza apenas os proprietários para `synthetic-owner`/`synthetic-other`; fatos,
perguntas, trechos, rótulos, splits e lifecycle são idênticos aos da v1b. A v1b
não foi executada.

Corpus: `.tmp/ml329/holdout-candidate-frota-v1c.json`, SHA-256 canônico
`3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`.
Condições declaradas: fonte `reserva-antiga` revogada, `seguro-alterado` alterada
e `checklist-excluido` excluída antes da busca. O avaliador não aplica o
lifecycle do JSON automaticamente; a execução deve passar
`--revoke reserva-antiga --mutate seguro-alterado --delete checklist-excluido`
e `--expected-corpus-sha256` com o hash acima.

Antes da execução, `--preflight` valida corpus, hash, proprietários, IDs e
lifecycle sem carregar o encoder; o recibo fica em
`.tmp/ml329/preflight-frota-v1c.json`. O preflight não substitui a revisão humana
nem o congelamento.

Critérios exploratórios pré-registrados para a divisão de teste: recuperação de
ao menos 90% das fontes rotuladas entre os primeiros três trechos por subconsulta;
nenhuma resposta a caso negativo, fonte de outra conta entregue ou citação
inválida; cobertura integral das passagens para pelo menos 90% dos casos
respondíveis; conflito explicitamente reconhecido; resposta em até 2.000 ms e
verificação em até 100 ms por caso aplicável. Esses limites são do recorte CLI,
não SLA. Reportar separadamente calibração, denominadores, recusas indevidas,
respostas sem cobertura completa e condições de ciclo de vida. Revisar também
manualmente a suficiência semântica; cópia literal não a comprova.

Orçamento por classe, pré-registrado em 03/11/2026, antes de qualquer execução:
os limites acima continuam sendo o critério do recorte CLI, mas são aplicados e
reportados separadamente por classe de pergunta — `single_subquery` (uma
subconsulta) e `compound` (mais de uma subconsulta). O recibo lista casos, casos
acima do limite e taxa por classe em `budget_by_question_class`; nenhum caso é
removido, reclassificado ou recontado para caber no limite, e caso sem
`subquery_count` inteiro entra em `unclassified_cases` em vez de ser agrupado.
Isso é a opção A de `docs/ML_CUSTO_COMPOSTO_OPCOES.md`: manter 2 threads no
produto, não ativar `torch.set_num_threads` globalmente, aceitar a exceção de
orçamento em compostos e registrá-la, sem chamá-la de SLA e sem mudar produto.
Reescopar o limite por classe (opção D) exigiria novo pré-registro e novo hash
antes da execução; o limite não pode ser calibrado depois de ver o resultado.

Apontamento de revisão ainda aberto, registrado antes da execução: em
`fleet-test-11` a fonte responde "em toda viagem", o que não é um intervalo e
pode não sustentar literalmente uma pergunta por frequência. Aceitar o rótulo
como resposta de frequência ou trocar a pergunta por uma que a fonte responda
diretamente; qualquer mudança de pergunta altera o hash e exige nova folha,
validação e preflight antes de congelar. O caso não deve ser ajustado depois de
ver o resultado.

O resultado será exploratório mesmo que satisfaça os números: a amostra é pequena,
não há comprovação de independência, os critérios globais seguem abertos, e não
se avalia chat real, isolamento físico, concorrência com LLM ou todos os formatos
de conflito. Ações de alteração e exclusão após a recuperação são ensaios
separados. Não ajustar o método usando este conjunto e depois chamá-lo de
independente. A revisão deve registrar identidade, data, correções e eventuais
casos inconclusivos antes do congelamento.

## Execução — 03/11/2026

Congelado e executado uma única vez, sem revisão humana independente, portanto
sem valor de homologação. Recibos em `.tmp/ml329/`:
`validation-frota-v1c-freeze-20261103.json` (congelamento),
`preflight-frota-v1c-freeze-20261103.json` e
`flow-answer-frota-v1c-20261103.json` (execução). Resultado e limites em
`docs/ML_CONTINUIDADE_20261028.md`. O apontamento de `fleet-test-11` não foi
corrigido antes da execução e o caso recusou por `missing_evidence`; nenhum
método foi ajustado após ver o resultado. O conjunto está observado e não deve
ser reapresentado como teste independente.
