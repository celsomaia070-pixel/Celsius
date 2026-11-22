# Desenvolvimento após o ensaio independente laboratório v2 — 04/11/2026

## Motivo e separação de evidências

O ensaio `laboratorio-comunitario-candidato-v2` de 04/11/2026 reprovou o
gate de qualidade: recusa indevida de uma pergunta de horário de empréstimo,
resposta sobre senha sem documento que contenha a senha, e resposta incompleta
para pergunta composta sobre duas ações. O conjunto e seu recibo permanecem
observados: **não foi reexecutado** depois das alterações e não será citado como
confirmação independente da correção.

Novo corpus sintético de desenvolvimento:
`evals/corpora/oficina_falhas_dev_v1.json`, `oficina-falhas-dev-v1`,
SHA-256 canônico
`ed4003f3ba575435f07d31c392023c052e95bfca7546061b5f52438e3709e464`.
São 4 documentos e 4 perguntas; calibração 1 respondível e 1 negativa, teste
1 respondível composta e 1 negativa. Todos os rótulos são `draft`, sem
revisão independente; não constitui novo holdout. Os exemplos foram criados
propositadamente para reproduzir classes de falha já observadas.

## Mudanças do avaliador experimental

- `evals/rag_lexical_support.py` acrescenta equivalências finitas de
  singular/plural no contexto explícito de empréstimo e aceita uma interpretação
  limitada de encerramento de empréstimo em horário como devolução. Essa
  interpretação pode falhar fora do cenário testado e **não é entailment/NLI**.
- A seleção e a verificação recusam resposta sobre alvo de credencial
  (`senha`, `password`, `pin`) quando o assunto não está no texto citado.
  A guarda reduz falsas aceitações, mas a simples menção ao termo não prova
  que o documento informa o valor da credencial.
- `_split_experimental_compound` agora divide uma demanda seguida de
  `e até que horas...`, evitando responder somente a uma das duas ações.
  A regra continua explícita e estreita; não resolve composição arbitrária.
- A verificação de citação mantém conta, fonte ativa, texto literal, números e
  ausência de instruções maliciosas; `semantic_entailment_verified=false`.
  O produto e a configuração do chat não foram alterados.

## Recibos e resultados locais

- Preflight estrutural, **sem inferência**:
  `.tmp/ml-v4/preflight-oficina-falhas-dev-v1-20261104.json`,
  `preflight_ok`, `executed=false`.
- Ensaio CLI offline com Qwen3-Embedding-0.6B em CPU, 2 threads, top-k 5,
  hash fixado:
  `.tmp/ml-v4/flow-answer-oficina-falhas-dev-v1-20261104.json`,
  `draft_measured`, `executed=true`.
- Os 2 casos respondíveis tiveram cobertura integral (1 na calibração e 1
  no teste). Os 2 negativos abstiveram corretamente. Na pergunta composta
  foram citadas ambas as fontes. Houve zero citação inválida/estrangeira e
  zero falha de verificação nos casos exercitados.
- Tempo de resposta: 1.084,61 ms na positiva simples, 1.340,02 ms na
  negativa simples da calibração, 1.252,05 ms na negativa simples do teste;
  2.387,38 ms na composta. Verificação da composta: 51,35 ms.
  `within_budget=false`: 0/3 simples e 1/1 composta excederam 2.000 ms.
  Manter exceção por classe (opção A), sem mudar o orçamento depois do teste.
- O ensaio único é pequeno, tem carga não controlada, não usa chat/LLM gerador,
  não mede VRAM do fluxo e não certifica qualidade semântica ou SLA.

## Regressão e integridade

Regressão ampliada: **180 testes passaram** nos módulos de resposta documental,
rascunho, corpus, evidências, decomposição de perguntas e fontes gerenciadas.
Foram emitidos 6.525 avisos de depreciação do `pytest-asyncio` no Python 3.14;
não houve falhas. Ruff check e formatação passaram nos quatro arquivos de
implementação/testes alterados.

Depois da medição, o inventário `component_sha256` do avaliador passou a incluir
a nova dependência `evals/rag_lexical_support.py`. Um **novo preflight sem
inferência** registra esse vínculo e o hash fixado no recibo
`.tmp/ml-v4/preflight-oficina-falhas-dev-v1-final-20261104.json`.
A medição original não foi sobrescrita nem reclassificada.

## Próximo gate

O recorte de regressão local foi concluído; falta validação independente.
Preparar **outro conjunto realmente não observado** e obter revisão humana
independente de fatos, negações, sentidos e fontes antes de congelar e executar
uma única vez com critérios pré-registrados. Confirmar se encerramento de
empréstimo equivale, no domínio do cliente, à obrigação de devolução.
Chat real, CI hospedado, VRAM integrada e homologação multiempresa continuam
bloqueados pelos aceites existentes. Não avançar para ML.3.36+.
