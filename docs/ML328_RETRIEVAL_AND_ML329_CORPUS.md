# ML.3.28 e ML.3.29 — comparação e corpus verificável

Execução local em 27/10/2026. Sem alteração de configuração de produção,
treinamento, download ou uso de dados de clientes. O carregador offline de
ML.3.26 passou a aceitar uma função de medição; seu comportamento padrão foi
preservado e testado. Qwen3-Embedding-0.6B real em CPU codificou o mesmo corpus.

## ML.3.28 — resultado retrospectivo

Doze documentos fictícios; calibração com seis positivos e seis negativos;
avaliação com seis positivos e oito negativos. O teste já havia sido observado:
esta é comparação retrospectiva, não novo conjunto independente. O corte denso
de ML.3.26 foi congelado em 0,535302988067357, sem nova calibração. Os outros
dois cortes foram escolhidos somente na calibração.

| Método | Recall@3 das 12 perguntas respondíveis | Fontes corretas aceitas na avaliação | Sem fonte aceitas indevidamente |
| --- | ---: | ---: | ---: |
| Denso, cosseno | 100% | 6/6 | 3/8 |
| BM25, score bruto | 91,67% | 4/6 | 3/8 |
| Híbrido min-max 70% denso / 30% BM25 | 100% | 0/6 | 0/8 |

**Todos reprovaram o gate numérico.** O híbrido recusou tudo, inclusive os
positivos de calibração; portanto, zero falsas aceitações não é um sucesso.
Sua normalização por consulta elimina a interpretação de score como confiança.
O BM25 também recusou todos os positivos de calibração; o corte não generalizou.

O ensaio aplica a fórmula híbrida sobre todos os documentos do corpus pequeno,
sem janelas de candidatos ou reranker. Não comprova paridade com o RAG de
produção, autorização ou fidelidade de respostas. O cosseno mede proximidade
temática, não prova que o documento contém o fato pedido. Nenhum LLM respondeu
às perguntas neste ensaio.

Relatório: `.tmp/ml328/comparison-real-20261027.json`.

```powershell
.venv\Scripts\python.exe -m scripts.benchmark_ml328_retrieval_comparison --run --output .tmp/ml328/nova-execucao.json
```

## ML.3.29 — contrato executável de corpus

`evals/rag_corpus.py` valida estrutura, rótulos explícitos, escopo e citações.
O corpus inclui `schema_version=1`, `dataset_id`, `origin` (`synthetic` ou
`authorized_redacted`), `review_state` (`draft` ou `reviewed`), `reviewers`,
`documents` e `cases`.

Cada documento exige `id`, `owner_id` e `text`. Cada caso exige `id`, `family`,
`split` (`calibration` ou `test`), `owner_id`, `question`, `answerable`,
`expected_document_ids`, `evidence` e `rationale`. Evidências são pares
`document_id`/`quote`, com passagem literal do documento esperado.

Negativos têm fontes/evidências esperadas vazias e `negative_kind` entre
`missing_fact`, `foreign_only`, `no_source` e `contradiction`. Ambos os conjuntos
precisam conter positivos e negativos. Fontes esperadas de outra conta,
duplicatas normalizadas, famílias entre conjuntos e citações ausentes/inventadas
são rejeitadas. Dados pessoais não devem ser introduzidos sem autorização.

```powershell
# Colocar o corpus autorizado explicitamente nesta pasta; o comando só valida.
.venv\Scripts\python.exe -m scripts.validate_rag_corpus --input .tmp/ml329/corpus.json --output .tmp/ml329/validacao.json
```

Entrada/saída restritas a `.tmp/ml329`, leitura limitada a 2 MB e saída atômica.
O recibo não contém perguntas, fontes ou citações. O comando não sobrescreve o
próprio corpus. Registra hash para congelamento do conjunto.

**Estrutura válida não certifica suficiência semântica nem revisão independente.**
Identificadores de revisores são declarações; o validador não verifica identidade.
Quatro casos são o mínimo estrutural, não amostra suficiente para aceite.
`quality_gate_approved` permanece falso. Não foi criado um falso corpus humano.

## Validação e próximo recorte

31 testes dirigidos passaram, incluindo o comportamento anterior de ML.3.25/26,
falsas aceitações, recusa total, entradas não finitas, isolamento do corpus,
hashes, citações e proteção da entrada. Avisos da suíte não foram auditados.
CI global, carga prolongada e aceites empresariais continuam abertos.

Próximo recorte: avaliação de suficiência por passagem, perguntas compostas e
negativos próximos do assunto em corpus independente revisado. Não recalibrar
no teste já observado nem ativar decisões por score de recuperação. ML.4 e o
classificador treinado continuam sem ativação.
