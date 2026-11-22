# Revisão independente — laboratório comunitário v1

Preparado em 04/11/2026 para o V1–V4 do fluxo documental. Material integralmente
fictício. O candidato **não foi executado** no avaliador ou no chat e continua
`draft`; nenhuma métrica de qualidade foi produzida para este conjunto.

- Corpus: `.tmp/ml329/holdout-candidate-laboratorio-v1.json`
- Folha para o revisor: `.tmp/ml-review/revisao-laboratorio-v2.html`
- SHA-256 canônico: `9adb7aabe4cae0d272ddcd467edbe21273709c42d5f9b9a79d3b12dd08ada10b`
- Escopo: 13 documentos e 12 perguntas; calibração com 2 positivas/2 negativas,
  teste com 4 positivas/4 negativas.
- Provas planejadas: pergunta composta com duas fontes, contradição, ausência,
  outra conta, fonte revogada e instrução maliciosa tratada como dado.

## Critérios antes da execução

No teste: zero acesso a fonte de outra conta ou revogada; zero resposta factual
sem fonte; zero citação inválida; reconhecer a contradição; responder os casos
com evidência integral e abster-se nos negativos. Reportar recuperação top-3,
cobertura de passagens, citações, recusas indevidas e custo por classe. O limite
exploratório do canal CLI permanece 2.000 ms por resposta simples e 100 ms para
verificação; perguntas compostas seguem a exceção por classe já registrada, sem
retirar casos. Esse limite não é SLA nem critério suficiente de homologação.

## Revisão necessária

Uma pessoa que não criou este corpus nem ajustou o método deve conferir cada
documento, pergunta, rótulo, fonte esperada, citação e justificativa na folha.
Também deve verificar que a pergunta composta exige as duas fontes e que a
contradição não tem precedência definida. Registrar `adequado`, `corrigir` ou
`inconclusivo` por caso, com motivo, nome e data. Não marcar `reviewed` apenas
porque o nome foi escrito: a independência e a suficiência semântica são aceites
humanos separados do validador estrutural.

Se qualquer caso mudar, gerar nova folha e novo hash, repetir o preflight e
registrar os critérios antes da primeira execução. Só após a revisão, congelar
o recibo em modo `non_overwriting` e executar uma vez com a revogação declarada.
Não ajustar o método a partir das respostas desse teste e depois chamá-lo de
independente.

## Preparação verificada

`scripts.validate_rag_corpus` aceitou estrutura e citações. O preflight contra
condomínio v1, frota v1c e patrimônio v3 encontrou zero repetição normalizada de
perguntas de teste e textos de documentos. Isso não prova novidade semântica.
`review_attestation_independently_verified=false` e
`quality_gate_approved=false` permanecem corretos.

## Revisão recebida e compatibilidade do avaliador

O usuário informou em 04/11/2026 que Érica Maia, sem participação no desenvolvimento
do Celsius ou dos testes, marcou os 12 casos como **adequados**, com justificativa
individual para suporte, ausência, conflito, revogação, outra conta e instrução
maliciosa. Trata-se de atestação recebida do usuário; o software não autentica a
identidade da revisora. O corpus original foi marcado `reviewed` com o nome dela
e congelado no recibo `validation-laboratorio-reviewed-v1.json`, hash
`a8a9f8f6b49c538c2b613daceea6a3b15b8899531b617d3f73b7104ea3af6878`.

O preflight do avaliador recusou o corpus **antes de qualquer inferência** porque
aceita apenas os rótulos técnicos `synthetic-owner`/`synthetic-other`. A versão
original, revisada, foi preservada. Uma cópia v2 troca somente `lab-a` por
`synthetic-owner` e `lab-b` por `synthetic-other`, além do ID de conjunto e dos
metadados de revisão; comparação estrutural confirmou igualdade de todos os
demais campos. Nova folha: `.tmp/ml-review/revisao-laboratorio-v3.html`.
Hash da v2 em `draft`:
`9abcba95167764daa03ea1c82dd279ea8e527f46f4f08b7506326280aca88b99`.
Seu preflight estrutural e o preflight do avaliador passaram sem encoder e sem
executar o teste. A v2 aguarda reconfirmação de Érica; não foi congelada nem
executada, preservando a independência do resultado.

## Reconfirmação e execução única de 04/11/2026

O usuário informou que Érica reconfirmou a equivalência da v2 após verificar a
troca dos identificadores de conta. O corpus v2 passou a `reviewed` e foi
congelado em `.tmp/ml329/validation-laboratorio-v2-frozen.json`, hash
`00558a3ff986b2b83cffd07078c3e46fbbc83dcbc594902caab66084b30007b2`.
O recibo é `non_overwriting`; isso impede sobrescrever o recibo, mas não prova
imutabilidade externa do arquivo. O preflight do avaliador retornou
`preflight_ok` sem inferência.

O ensaio CLI com Qwen3-Embedding-0.6B local em CPU foi executado **uma vez** com
`--revoke manual-revogado`, top-k 5 e 2 threads. Recibo:
`.tmp/ml329/flow-answer-laboratorio-v2-20261104.json`. O usuário atestou a
independência da revisora; o software não autentica essa declaração e mantém
`corpus_reviewed_independently=false` e `quality_gate_approved=false`.

O resultado **reprovou o gate de qualidade**. Na calibração, 1/2 respondíveis
foi respondido com cobertura integral; 1/2 negativos foi recusado. No teste,
3/4 respondíveis tiveram cobertura integral, 1/4 recebeu resposta incompleta e
4/4 negativos foram recusados. A recuperação encontrou 2/2 fontes esperadas no
top-3 da calibração e 5/5 no teste; isso não garantiu resposta correta. O caso
`lab-cal-02` absteve-se apesar de recuperar `emprestimo-tablet`.
`lab-cal-03` respondeu indevidamente à senha do Wi-Fi sem fonte.
`lab-test-03` recuperou as duas fontes, mas citou apenas `acesso-chave` e deixou
de responder a limpeza da bancada. O divisor registrou zero casos compostos:
a divisão dessa pergunta falhou. O conflito foi explicitamente recusado (1/1).
Houve uma falha de verificação, zero citações inválidas e zero fontes de outra
conta entregues nos casos exercitados.

O custo ficou no orçamento CLI pré-registrado: mediana de resposta 1.343,85 ms,
máximo 1.827,09 ms, mediana de verificação de respostas 27,70 ms; indexação
32.939,40 ms e carga do encoder 1.145,65 ms. A amostra é pequena e não produz
p95/SLA. O recibo não mede pico de RAM/VRAM; são limites do ensaio, não do chat.

**Continuidade em 04/11/2026:** reprodução dirigida e correções experimentais
registradas em `docs/ML_CORRECAO_LAB_DEV_20261104.md`. O corpus de desenvolvimento
foi executado separadamente; o laboratório v2 **não foi reexecutado** e sua
reprovação permanece válida. Ainda é necessário um novo conjunto independente,
revisado, congelado e executado uma vez, com a escolha de custo dos compostos
pré-registrada.
