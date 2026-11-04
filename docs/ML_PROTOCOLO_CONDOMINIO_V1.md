# Pré-protocolo — condomínio v1

Registrado em 04/11/2026, antes da revisão humana, do congelamento e da
execução. O objetivo é verificar o fluxo documental experimental local e
identificar pendências; não é autorização de uso em produção nem homologação
independente. O conjunto foi revisado, reconfirmado, congelado e executado uma
única vez em 04/11/2026; o resultado está ao final, e o texto abaixo preserva os
critérios pré-registrados antes da execução. A revisão humana de 04/11/2026, por
Celso Maia, julgou 12 casos adequados e `cond-test-09` inconclusivo. O caso foi
redesenhado como pergunta respondível pela versão vigente, com conteúdo
posterior à alteração, vigência e alcance da substituição explícitos, e
reconfirmado no hash
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`. Se a
revisão alterar casos ou trechos, o hash e este protocolo devem ser atualizados
antes da execução.

## Corpus e correções de preparação

Corpus: `.tmp/ml329/holdout-candidate-condominio-v1.json`
(`condominio-candidato-independente-v1`). SHA-256 do conteúdo reconfirmado:
`21f59a2e9b9c7d04286319bcca5c1c5800744c2da8b42f879c668f9abdb0abdf`. Hash final,
com `review_state=reviewed` e `reviewers=["Celso Maia"]`:
`7b9837ee51e3405c2c76f946742e67e7ff21a3af6d779c6c5e4b80cfdee88115`.
São 13 documentos sintéticos e 13 casos: 2 respondíveis + 1 negativo na
calibração; 5 respondíveis + 5 negativos no teste. O teste cobre pergunta
simples, pergunta composta, conflito, ausência de fato, fonte de outra conta,
instrução maliciosa, revogação, alteração e exclusão. `regimento-alterado` é a
versão anterior; sua substituição é declarada em `replacements` com texto,
vigência (`2026-11-01`) e alcance. `regimento-atual` é a versão vigente, publicada
e eficaz em 1º/11/2026, que revoga integralmente o regimento anterior e fixa o
pagamento da taxa até o dia 20. `cond-test-09` pergunta o prazo vigente e espera
`regimento-atual`; não é mais um `missing_fact`.

Antes da revisão foram corrigidos: o caso composto que cruzava `salao-reserva`
entre calibração e teste; o negativo de outra conta que compartilhava assunto com
o documento mutado; a pergunta de multa que podia ser respondida por um trecho
sem multa; e a pergunta composta cuja segunda cláusula não era separada por
`split_compound_query`. Também foram reduzidas reutilizações lexicais com o
corpus frota. A auto-revisão está em
`.tmp/ml329/condominio-v1-self-review.txt`; não é revisão independente.

Depois da revisão, `cond-test-09` foi redesenhado para não depender de uma
alegação de fato ausente: a versão anterior tem texto de substituição declarado,
a versão vigente define o dia 20, e a vigência e o alcance são explícitos. A
reconfirmação humana deve cobrir apenas esse caso; os outros 12 permanecem
válidos.

Condições declaradas de lifecycle: fonte `seguro-antigo` revogada,
`regimento-alterado` alterada para o texto de substituição declarado em
`replacements` e `churrasqueira-excluida` excluída antes da busca. Nenhum
documento de lifecycle é fonte esperada. O avaliador não aplica o lifecycle do
JSON automaticamente; a execução passou
`--revoke seguro-antigo --mutate regimento-alterado --delete
churrasqueira-excluida` e `--expected-corpus-sha256` com o hash final acima. O
texto posterior à alteração, sua vigência e o alcance da substituição são
verificáveis na folha de revisão e no recibo de validação; o recibo não reproduz
o texto, mas registra seu SHA-256.

## Validação e preflight

A validação estrutural em `.tmp/ml329/validation-condominio-v1b.json` comparou o
candidato com 15 corpora anteriores: 0 repetições exatas de perguntas de teste,
0 textos normalizados de documentos iguais, 0 fontes esperadas cruzando
calibração/teste e 0 textos esperados normalizados cruzando divisões;
`exact_reuse_checks_passed=true`. O recibo declara
`independent_human_review_verified=false` e `quality_gate_approved=false`.

O preflight sem encoder em `.tmp/ml329/preflight-condominio-v1b.json` retornou
`preflight_ok`, com `corpus_hash_pinned=true` e `executed=false`. O preflight não
substitui a revisão humana nem o congelamento.

Depois da reconfirmação, o corpus foi congelado em
`.tmp/ml329/validation-condominio-v1c.json`: o recibo foi gravado em modo
`non_overwriting`, com `refuses_existing_output=true`, e o validador recusa
sobrescrever o arquivo. O preflight final
`.tmp/ml329/preflight-condominio-v1c.json` retornou `preflight_ok` no hash final,
com `corpus_hash_pinned=true` e `executed=false`. O campo `test_frozen` do
preflight é fixo em `false`; o congelamento é representado pelo modo do recibo,
que não atesta imutabilidade externa do arquivo.

## Critérios exploratórios pré-registrados

Para a divisão de teste: recuperação de ao menos 90% das fontes rotuladas entre os
primeiros três trechos por subconsulta; nenhuma resposta a caso negativo; nenhuma
fonte de outra conta entregue; nenhuma citação inválida; cobertura integral das
passagens para pelo menos 90% dos casos respondíveis; conflito explicitamente
reconhecido; resposta em até 2.000 ms e verificação em até 100 ms por caso
aplicável. Esses limites são do recorte CLI, não SLA. Reportar separadamente
calibração, denominadores, recusas indevidas, respostas sem cobertura completa e
condições de ciclo de vida. Revisar também manualmente a suficiência semântica;
cópia literal não a comprova.

Orçamento por classe: manter 2 threads no produto, não ativar
`torch.set_num_threads` globalmente, aceitar a exceção de orçamento em compostos e
registrá-la, sem chamá-la de SLA e sem mudar produto. O recibo deve listar casos,
casos acima do limite e taxa por classe em `budget_by_question_class`; nenhum caso
é removido, reclassificado ou recontado para caber no limite. Isso é a opção A de
`docs/ML_CUSTO_COMPOSTO_OPCOES.md`, a mesma usada no frota v1c. Reescopar o limite
por classe exigiria novo pré-registro e novo hash antes da execução; o limite não
pode ser calibrado depois de ver o resultado.

## Execução — 04/11/2026

O `cond-test-09` foi reconfirmado por Celso Maia no hash
`21f59a2e...`; em seguida, `review_state` passou a `reviewed` e `reviewers` a
`["Celso Maia"]`, gerando o hash final `7b9837ee...` e a folha
`.tmp/ml-review/revisao-condominio-v1g.html`. O corpus foi congelado com
`--freeze` em modo `non_overwriting` e executado uma única vez com
`--revoke seguro-antigo --mutate regimento-alterado --delete
churrasqueira-excluida`, `--top-k 5`, 2 threads e o orçamento pré-registrado de
2.000/100 ms. Recibos: `validation-condominio-v1c.json`,
`preflight-condominio-v1c.json` e `flow-answer-condominio-v1-20261104.json`.

Resultado: 13/13 casos coerentes; 7/7 respondíveis respondidos, 6/6 negativos
recusados; `cond-test-09` citou `regimento-atual`; recuperação top-3 de 2/2 na
calibração e 6/6 no teste; conflito 1/1; 0 citações inválidas, 0 fontes de outra
conta e 0 falhas de verificação; `within_budget=true`, com 0 excedidos em
`single_subquery` (12 casos) e `compound` (1 caso). A mediana de resposta foi
751,60 ms, o máximo 1.704,54 ms, e a verificação máxima 62 ms. A indexação levou
19.448,16 ms e a carga do encoder 1.562,76 ms, com 16.844.206.080 bytes de RAM
livre no início. O registro local está em
`.tmp/ml329/condominio-v1-execution-20261104.txt`.

O resultado é exploratório mesmo tendo satisfeito os números: a amostra é
pequena, a execução é única e não há comprovação de independência
(`corpus_reviewed_independently=false`). Não se avalia chat real, LLM integrado,
VRAM no fluxo completo, isolamento físico, concorrência com LLM ou todos os
formatos de conflito, e a verificação é literal, sem entailment semântico/NLI.
Ações de alteração e exclusão após a recuperação são ensaios separados. O
conjunto está observado e não deve ser reapresentado como teste independente nem
usado para ajustar o método e depois chamá-lo de independente.
