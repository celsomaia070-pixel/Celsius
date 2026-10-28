# ML.3.30 — cobertura de passagens e integridade de citações

Implementado em 27/10/2026 como avaliador offline. O conjunto de referência
ML.3.29 pode declarar várias passagens obrigatórias, inclusive duas do mesmo
documento. A avaliação exige todas: encontrar somente o documento ou uma das
fontes não conta como cobertura completa de uma pergunta composta.

`evals/rag_evidence.py` compara decisões explícitas (`answer`/`abstain`) e citações
com as referências. Reprova citações inventadas, desconhecidas ou de outra conta.
Exige exatamente uma previsão por caso; registros duplicados ou ausentes não
reduzem artificialmente o denominador. A recusa de todas as perguntas tem
recall útil zero e reprova, mesmo sem falsas aceitações.

O recibo registra por conjunto cobertura completa, respostas propostas sem
fonte, citações inválidas e contagens por caso. Não exporta perguntas ou passagens.
O comando preserva ambos os arquivos de entrada, restringe caminhos a
`.tmp/ml330`, limita cada entrada a 2 MB e grava a saída atomicamente.

```powershell
.venv\Scripts\python.exe -m scripts.evaluate_rag_evidence --corpus .tmp/ml330/corpus.json --predictions .tmp/ml330/predictions.json --output .tmp/ml330/recibo.json
# Controles internos fictícios, sem carregar modelo:
.venv\Scripts\python.exe -m scripts.evaluate_rag_evidence --synthetic-controls --output .tmp/ml330/controles.json
```

Previsões são uma lista de objetos com `case_id`, `decision` e `citations`.
Cada citação contém `document_id` e `quote`. Abstenções têm citações vazias.
O corpus segue o contrato ML.3.29.

## Controles e limites

Os controles sintéticos incluem cobertura completa derivada dos próprios rótulos
(oráculo), apenas uma passagem, resposta sempre positiva por proximidade de
assunto, citação estrangeira, citação inventada e recusa total. Somente o
oráculo passa ambos os gates numéricos; ele **não é previsão de modelo**.

Cobertura de passagens não prova que uma resposta gerada é verdadeira ou que
a passagem sustenta semanticamente a afirmação. O avaliador não lê o texto
final da resposta nem verifica autorização em tempo real. Esses limites são
explícitos no recibo: `semantic_entailment_verified=false`,
`answer_text_evaluated=false`, `live_authorization_verified=false` e
`quality_gate_approved=false`.

47 testes dirigidos passaram, com 1.492 avisos não auditados, incluindo corpus,
cobertura, comparação retrospectiva, abstenção e parser do verificador local.
Não houve alteração do chat, modelos escolhidos ou permissões de produção.
Próximo aceite: previsões reais em corpus independente revisado, fidelidade da
resposta e resistência a instruções maliciosas nas fontes.
