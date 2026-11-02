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

O resultado será exploratório mesmo que satisfaça os números: a amostra é pequena,
não há comprovação de independência, os critérios globais seguem abertos, e não
se avalia chat real, isolamento físico, concorrência com LLM ou todos os formatos
de conflito. Ações de alteração e exclusão após a recuperação são ensaios
separados. Não ajustar o método usando este conjunto e depois chamá-lo de
independente. A revisão deve registrar identidade, data, correções e eventuais
casos inconclusivos antes do congelamento.
