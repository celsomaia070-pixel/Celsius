# ML.3.25 — piloto de relevância em português

Executado em 26/10/2026 com Qwen3-Embedding-0.6B já disponível localmente,
CPU, `local_files_only=True` e flags offline. Durante a codificação e a busca,
conexões de rede também foram bloqueadas no processo do ensaio.

São 12 documentos fictícios e 16 perguntas, quatro delas exigindo duas fontes.
Documentos e consultas receberam embeddings reais de 1.024 dimensões. O RAG
usou SQLite temporário, cache experimental desligado e autorização por conta.
Cópias idênticas das fontes com outro proprietário foram incluídas no índice
temporário como controle adversarial. Nenhuma delas foi entregue.

## Resultado medido

| Métrica, k=3 | Denso local | Controle por interseção de palavras |
| --- | ---: | ---: |
| Recall macro | 100% | 81,25% |
| Precisão macro | 41,67% | 33,33% |
| MRR | 1,0 | 0,7083 |
| Perguntas sem todas as fontes esperadas | 0 | 4 |

Precisão usa três posições por pergunta. O corpus tem apenas uma ou duas
fontes relevantes por pergunta: mesmo recuperar todas não elimina os trechos
adicionais. Este ensaio não testa limiar de abstenção nem geração de resposta.
O controle lexical é simples interseção de palavras, **não BM25**.

Carga do encoder: 3.071,34 ms após imports. Codificação conjunta dos 12
documentos e 16 perguntas: 40.945,78 ms. Esse lote mistura indexação e consultas;
não é latência de uma pergunta, percentil, nem previsão de desempenho sob carga.

Seis regressões passaram, com 210 avisos não auditados: denominadores de
métricas multilabel, entradas inválidas, recusa por RAM insuficiente e integração
com encoder simulado/SQLite real. O resultado com encoder real foi medido em
processo separado e não é substituído pela simulação dos testes.

## Limites e reprodução

Este é um corpus pequeno, escrito para o piloto, sem revisão humana independente.
Não é conjunto de aceite, não mede documentos de clientes, fidelidade de citações,
reranking, modo híbrido nem perguntas sem resposta. `quality_gate_approved=false`.
Não houve treinamento, download, ativação de cache/classificador ou alteração
das escolhas de LLM. Qwen3.5 9B permanece principal.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml325_semantic_relevance --run --output .tmp/ml325/nova-execucao.json
```

Relatório: `.tmp/ml325/relevance-real-20261026.json`. Cada execução usa diretório
temporário próprio para dados. O comando recusa saída fora de `.tmp/ml325`.
Sem encoder em cache ou RAM livre suficiente, registra skipped sem baixar nada.

Próximo aceite: corpus independente revisado, negativos sem fonte, paráfrases
separadas por família e rótulos completos. Comparar denso, BM25 e híbrido com o
mesmo escopo de autorização; estabelecer abstenção sem promover limiar a partir
destes 16 exemplos. CI global, carga prolongada e homologação empresarial abertos.
