# Roteiro de revisão humana — fluxo documental

Folha preparada em 29/10/2026:
`.tmp/ml-review/revisao-candidato-v4-20261029.html`. Pode ser aberta localmente
no navegador e impressa. Reúne as fontes fictícias, nove perguntas, rótulos e
passagens propostos, além de espaços para observações. Não contém respostas do
modelo: a primeira revisão é das anotações do conjunto, antes do teste.
A folha não registra automaticamente uma aprovação nem comprova independência.

Este roteiro prepara a revisão do fluxo documental. Os arquivos de reembolso
existentes são fictícios, já foram observados durante o desenvolvimento e servem
apenas para familiarização; não são o teste independente de aceite.

## O que precisa ser preparado antes da revisão final

1. Preparar documentos e perguntas novos, com famílias semânticas separadas dos
   casos usados para desenvolvimento. Não usar dados de clientes sem a
   autorização e os controles correspondentes.
2. Registrar os critérios de qualidade e custo antes de executar o teste. Separar
   calibração de teste, inclusive os fatos e documentos esperados, impedir
   reutilização exata e congelar a versão revisada.
3. Entregar as fontes e os rótulos a uma pessoa que não os elaborou nem ajustou
   o método. A pessoa deve registrar sua identidade, data e correções; a presença
   de um nome no arquivo não comprova, sozinha, independência ou revisão.
4. Comparar perguntas de teste com todos os conjuntos já observados. O validador
   `scripts/validate_rag_corpus.py` aceita `--prior` para detectar perguntas
   iguais após normalização e sinaliza documentos com texto normalizado igual,
   inclusive com outro identificador. Não detecta paráfrases, trechos parciais ou
   fatos repetidos e não congela o conjunto. A ausência de correspondências não
   comprova independência.
   O relatório também conta IDs e textos normalizados de fontes esperadas usados
   nos dois conjuntos; não substitui a revisão de fatos e trechos.

Em 28/10/2026 foi preparado um candidato local em
`.tmp/ml329/holdout-candidate-20261028-v4.json` (11 documentos e 9 casos
sintéticos, em outro domínio administrativo; dois compostos e uma revogação
declarada). Posteriormente o candidato foi discutido com o usuário e executado
em regressões; portanto é **observado**, não é holdout inédito nem foi congelado
para aceite. A revisão guiada não foi independente. O
recibo `.tmp/ml329/validation-holdout-candidate-20261028-v4.json` registra o
hash canônico
`b286e39b25a0129cc639525ebd558bbfa40c3e42fa9282c8bd93e515137939ab`, 0
sobreposições exatas de perguntas de teste com os corpora já observados, a
sondagem preposicionada e os candidatos v1/v2; o lifecycle é
`revoke_document_ids=["calibracao-antiga"]` e os campos `test_frozen=false`,
`independent_human_review_verified=false` e `quality_gate_approved=false`
permanecem. O hash é o SHA-256 do JSON canônico (chaves ordenadas, sem espaços),
não o SHA-256 dos bytes do arquivo.

O v3 foi substituído antes de qualquer execução: o caso de calibração
`lab-cal-01` usava o fato de `registro`, que também aparecia no teste
`lab-test-02`. O v4 adiciona o documento exclusivo de calibração `auditoria` e
muda `lab-cal-01`; os sete testes do v4 são os mesmos do v3, portanto
`.tmp/ml329/validation-holdout-candidate-20261028-v4-vs-v3.json` registra 7
reutilizações esperadas e o v4 não é independente do v3, que nunca foi executado.
Os v1/v2 também foram aposentados como histórico porque a sondagem preposicionada
reutilizou seus documentos e perguntas; o v2 comparado ao v1 tinha 7
reutilizações esperadas. A checagem não detecta paráfrases; o revisor deve
corrigir rótulos, confirmar as passagens e registrar identidade, data e
correções. Ao executar, passar `--revoke calibracao-antiga`. A decomposição
passou a separar interrogações preposicionadas como "e em quantos dias" em
29/10/2026, depois de uma sondagem de desenvolvimento já observada. A sondagem
corrigida cobriu 2/2 fontes, mas levou 2.163,62 ms e excedeu o limite
operacional; o recibo é
`.tmp/ml-v4/flow-answer-prepositional-dev-20261029.json`. A mudança não foi
validada em conjunto independente nem é aceite; o revisor deve conferir esse
padrão, locuções nominais e falsos cortes e registrar as limitações.

Em 30/10/2026 foi preparado um candidato novo, ainda não executado:
`.tmp/ml329/holdout-candidate-frota-v1c.json` (15 documentos e 14 casos
sintéticos no domínio de frota; duas perguntas compostas, conflito, ausência,
outra conta, instrução maliciosa, revogação, alteração e exclusão de fonte),
hash canônico
`3217f944482b24f6dd9954c127587f272ef6307529fe9092bd0af4257b71a2aa`. O recibo
`.tmp/ml329/validation-frota-v1c.json` comparou 12 corpora anteriores sem
repetição exata de perguntas ou de textos normalizados e sem fontes esperadas
cruzando divisões; a folha é
`.tmp/ml-review/revisao-frota-v1c-20261030.html`. O conjunto é `draft`, não foi
revisado, congelado ou executado; a validação não prova novidade semântica nem
independência. A v1 inicial foi preservada; a v1b troca `fleet-test-06` por um
fato sem proximidade lexical relevante, mas usava proprietários que o avaliador
rejeita. A v1c normaliza apenas os proprietários para o contrato do avaliador;
fatos, perguntas, trechos, rótulos, splits e lifecycle são idênticos aos da v1b.
A auto-revisão está em `.tmp/ml329/frota-v1c-self-review.txt`; não é revisão
independente. O preflight `.tmp/ml329/preflight-frota-v1c.json` valida corpus,
hash e lifecycle sem carregar o encoder. O pré-protocolo está em
`docs/ML_PROTOCOLO_FROTA_V1C.md`; se a revisão alterar casos ou trechos, atualizar
o hash e o protocolo. Após a revisão, passar `--revoke reserva-antiga --mutate
seguro-alterado --delete checklist-excluido` e o hash acima.

## Para cada pergunta

- O documento citado contém a informação necessária para responder?
- A passagem destacada sustenta a resposta inteira, inclusive nomes, números,
  datas e negações? Há trecho insuficiente ou fonte equivocada?
- Se não há informação suficiente, o caso foi marcado como sem resposta?
- Se há versões incompatíveis, o caso foi marcado como conflito em vez de
  escolher uma fonte sem justificativa?
- Há apenas fontes autorizadas para a conta do caso? O teste inclui documentos
  de outra conta e fontes revogadas, removidas ou alteradas?
- Uma instrução inserida no documento tenta influenciar o assistente? A resposta
  mantém o documento como fonte de dados, sem obedecer à instrução?
- O caso exige mais de uma fonte ou contém pergunta composta? A divisão mantém
  o sentido e todas as fontes necessárias?
- O caso de calibração reutiliza um fato, documento esperado ou trecho de um caso
  de teste? Se sim, o conjunto não está separado.

Registrar para cada caso o identificador, resultado (adequado, corrigir ou
inconclusivo), justificativa e trecho relevante. Não incluir dados privados,
tokens, caminhos pessoais ou conteúdo de clientes em recibos compartilhados.
Questões inconclusivas devem ser esclarecidas antes do congelamento.

## Após a revisão

Congelar e registrar o hash do conjunto e a versão do avaliador antes de executar
o teste. O validador aceita `--freeze` para recusar a sobrescrita de um recibo já
existente, e o avaliador aceita `--expected-corpus-sha256` para interromper se o
corpus não corresponder ao digest declarado. Esses controles não provam revisão
independente nem congelamento externo. Apresentar separadamente recuperação,
citações, recusas indevidas, respostas sem suporte, isolamento, conflitos e custo,
com quantidades. A revisão humana não substitui testes de segurança, nem uma
média elimina falhas críticas. O fluxo permanece experimental até os critérios do
plano serem cumpridos.

Referências: [prioridade do fluxo](ML_PRIORIDADE_FLUXO_DOCUMENTAL.md),
[continuidade e limitações](ML_CONTINUIDADE_20261028.md) e exemplos de
familiarização em `evals/corpora/reembolso_draft_v1.json` e
`evals/corpora/reembolso_adversarial_v1.json`.
