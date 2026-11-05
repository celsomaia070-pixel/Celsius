# ML — evidência de temperatura em graus Celsius (desenvolvimento, 04/11/2026)

## Contexto e limite do recorte

Continuação do fluxo documental V1–V4 após o commit `676fee1` da branch `agent/consolida-web-seguranca`.
O conjunto `Condomínio v1` **já** havia sido reconfirmado, congelado e executado uma vez: 13/13 decisões automáticas coerentes no registro, mas `corpus_reviewed_independently=false`. Não foi reexecutado. O `Ateliê Aurora v1` também já havia sido revisado/executado e reprovado por resposta sem suporte e excesso de tempo simples; os resultados históricos permanecem intactos.

A lacuna de desenvolvimento em `ML_CORRECAO_ATRIBUTO_DEV_20261104.md` era uma recusa indevida de `at-test-03`: a fonte sintética informa a câmara fria correta operando a 4 graus Celsius sem escrever a palavra `temperatura`. Uma regra baseada só nessa palavra recusava a citação. A regra precisava evitar transferir graus de outro objeto ou unir fragmentos de duas fontes.

## Implementação (não ativa na instalação normal)

- `core/rag_lexical_support.py`: adicionada **ponte lexical restrita**, somente para pergunta contendo objeto de pelo menos dois termos, predicado simples reconhecido e valor numérico em `graus Celsius` ligados na mesma frase. Não confunde graus Fahrenheit, horas ou uma temperatura atribuída a outro objeto. Formas fora do padrão continuam podendo ser recusadas; não é parser semântico.
- `core/rag_answer_verification.py`: para temperatura implícita, exige o suporte completo em **uma única citação**, pois concatenar frases parciais de fontes distintas podia produzir falso positivo de validação literal.
- `tests/test_ml_temperature_bridge_dev.py`: onze casos dirigidos: positivo com câmara fria e Celsius, negativo sem temperatura, número de horas, unidade Fahrenheit, dois tipos de objeto diferente, outra instalação, frase com fonte diferente, caso já explícito, pergunta genérica e duas citações que formavam uma falsa afirmação quando concatenadas. O caso de duas citações **reproduziu um falso positivo antes da correção** e passou após a correção.

## Validação proporcional

- Teste novo inicialmente falhou no positivo e depois identificou falso positivo entre citações. Após as alterações: **11/11** testes novos aprovados.
- Regressão dirigida do verificador, extração, conflito e modo sombra: **24/24 aprovados** em uma execução; não é teste universal nem aceite do produto.
- Ruff `check` e `format --check` nos dois módulos alterados e no arquivo novo: aprovados; `git diff --check` sem erro.
- Preflight offline do corpus sintético `evals/corpora/atributos_dev_v1.json`: `preflight_ok`, sem executar o modelo; recibo `.tmp/ml-v4/preflight-atributos-dev-v1-bridge-20261104.json`.
- Única reexecução **de desenvolvimento** com `Qwen3-Embedding-0.6B` real, CPU, duas threads, top-k 5 e hash de corpus fixado em `49ff10df84e98d707de0b389203255cbe757d5f7e13c156def7770fb408d14b3`. Recibo `.tmp/ml-v4/flow-atributos-dev-v1-bridge-20261104.json` (SHA-256 do arquivo `c30537426d36688f190d62c50b8601dac5ef22601576ea27f629a96d244ec212`).
- Resultado: calibração **1/1** positiva respondida e **1/1** negativa recusada; teste **2/2** positivas respondidas, **1/1** negativa recusada. Caso `at-test-03` passou a responder. Recuperação top-3: 1/1 na calibração e 2/2 no teste; nenhuma citação inválida, fonte estrangeira entregue ou falha de verificação na amostra.
- Desempenho do ensaio CLI: 5 perguntas simples, 0 acima do orçamento exploratório de 2.000 ms/100 ms; mediana de resposta **1.289,92 ms**, máximo **1.452,34 ms**; carga do encoder 1.221,10 ms e indexação 12.425,99 ms. Sem p95, SLA, carga concorrente, GPU nem LLM gerador.

## Interpretação e decisão

`quality_gate_approved=false`, `semantic_entailment_verified=false` e `corpus_reviewed_independently=false` permanecem corretos. As respostas são extrativas e os checks lexicais podem aceitar associações erradas não cobertas pelos padrões, ou recusar boas redações. Nenhum teste mediu resposta natural do LLM integrado, revisão humana independente, mudança de fonte na interface, custo do chat com modelo real ou CI.

**Decisão:** manter observação/documentos experimentais desligados por padrão. Não reapresentar Condomínio, Ateliê, Estação Cedro, Posto Serra ou Viveiro Vale como novos holdouts. O próximo gate do V1–V4 é desenho e revisão realmente independente de um novo conjunto, execução única após congelamento e avaliação humana das respostas, incluindo relação objeto/valor e custo composto. ML.3 continua em avaliação; ML.4–ML.11 continuam abertas. As alterações desta continuação permanecem **locais e sem commit/push** até revisão posterior.
