# Celsius — ML.3.6: expansão no pipeline RAG e suficiência de evidências

Data: 13/10/2026.
**Estado: experimento local sintético; nenhum rollout em produção.**

## Objetivo

Validar a hipótese levantada na ML.3.5 usando o mecanismo RAG real
(RAGService._hybrid_search, o mesmo encoder Qwen3 Embedding 0.6B,
SQLite vetorial e BM25), em vez de apenas recombinar IDs exportados
de outro benchmark.

O avaliador usa 40 fontes de uma página cada, obtidas dos **fatos
inventados da ML.3.3**, com passagens curtas para reduzir o custo
de indexação em CPU. O particionador usado é o do próprio RAG,
e o SQLite recebe os embeddings calculados pelo modelo local real.
Este corpus **não é o mesmo índice longo de 120 chunks da ML.3.3**:
as comparações diretas de qualidade entre as etapas seriam incorretas.

São usadas três coortes distintas, sem misturar denominadores:
- as 24 perguntas de ML.3.3 (21 com fonte; 3 sem);
- nove perguntas previamente usadas na ML.3.5 (6 com fonte; 3 sem);
- 14 perguntas adicionais da ML.3.6 (6 com fonte; 8 sem). Quatro das
  negativas novas usam termos dos próprios documentos mas pedem fatos ausentes.

O conjunto de 14 perguntas é novo, mas a base de documentos já era
conhecida; resultados continuam restritos a casos sintéticos e não
representam generalização sobre documentos privados ou PDFs reais.

## Método e segurança

O arquivo scripts/benchmark_ml36_real_rag_evidence.py exige --run,
cria banco temporário e configuração isolada e desabilita a camada
de decisão e o reranker durante o ensaio. As conexões de rede
são bloqueadas. Usa apenas o encoder previamente disponível no
cache; não baixa modelos ou dados.

Para cada pergunta, o avaliador executa o método de recuperação híbrida
real com a mesma dimensão de pool usada quando search_context recebe
top_k=3: min(rerank_top_k, 9). Aplica o mesmo limite de distância e
preserva suas três primeiras passagens; depois, o BM25 complementar
(que consulta **os textos e IDs lidos do mesmo SQLite**) pode anexar
até três passagens adicionais. Mantém a ordem e as passagens originais.
Isso **não reclassifica** as candidatas nem envia seis documentos
automaticamente para o LLM.

A avaliação de suficiência é **somente diagnóstica**. Mede diferentes
limiares de cobertura lexical das perguntas pelas passagens candidatas,
registrando matrizes de confusão contra rótulos de presença/ausência de
fonte no corpus. Presença de tokens semelhantes não prova resposta
factual correta, e ausência de tokens não comprova inexistência de
evidência. Nenhum limiar é aplicado a usuários e nenhuma abstenção
automática é habilitada.

O avaliador consulta RAGService._hybrid_search diretamente, mas não
é um benchmark ponta a ponta de permissões, ingestão de PDF com número
de página original, respostas completas do LLM ou exclusão de índice
após revogação. O relatório só inclui identificadores sintéticos,
métricas, hash, latências e memória; não inclui perguntas nem conteúdo.

## Arquivos

- scripts/benchmark_ml36_real_rag_evidence.py
- tests/test_ml36_real_rag_evidence.py
- docs/ML36_REAL_RAG_EVIDENCE.md
- .tmp/ml36/ml36-hardnegatives-20261013.json (relatório principal com negativos difíceis, não versionado)
- .tmp/ml36/ml36-real-rag-20261013.json (primeira rodada sem negativos difíceis, não versionado)

## Critérios de aceitação e próximos gates

- Medir cobertura por página Hit@1, Hit@3, Hit@6 e MRR@3/@6.
- Comparar overhead lexical incremental, tempo de indexação, custo
  do modelo, latência da recuperação e RSS; não confundir com SLA.
- Separar falsos alertas sobre perguntas válidas de aceitações indevidas
  de perguntas sem suporte, sem escolher limiar neste conjunto.
- Não alterar produção, módulos, permissões ou seleção ML.2/ML.3.
- Para implantação futura, repetir em corpus mais representativo,
  com fontes/páginas/versionamento realmente rastreados, autorização
  por usuário e avaliação de respostas citadas.
- Nenhum push para GitHub como parte deste pacote.

Reprodução local (sem baixar modelos):

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml36_real_rag_evidence.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml36_real_rag_evidence.py --run --output .tmp/ml36/outra-medicao.json

**Resultados da execução** serão anexados ao final deste documento após
validação do relatório real; não inferir qualidade a partir de testes com
vetores artificiais.

## Resultado real — 47 consultas com o Qwen3 local (13/10/2026)

Status: measured_synthetic_real_rag_shadow. O encoder real operou em
CPU; foram produzidos **40 embeddings reais** de 40 passagens inventadas.
O índice foi armazenado em SQLite temporário. A recuperação executou
RAGService._hybrid_search e o mesmo filtro de distância de
RAGService.search_context, com o pool adequado ao top_k=3. A expansão
foi realizada sobre **as passagens efetivamente presentes no SQLite**.

| Métrica (fontes por página exata) | Híbrido top-3 | Híbrido + lexical até 6 |
| --- | ---: | ---: |
| Hit@1, 33 perguntas com fonte | 28/33 = 84,85% | 28/33 = 84,85% |
| Hit@3, 33 perguntas com fonte | 33/33 = 100% | 33/33 = 100% |
| Hit@6, 33 perguntas com fonte | 33/33 = 100% | 33/33 = 100% |
| MRR@3 | 0,91919 | 0,91919 |
| Perguntas sem suporte com candidatos | 14/14 | 14/14 |

Por coorte: 21/21 Hit@3 da ML.3.3, 6/6 do holdout **reutilizado**
de ML.3.5 e 6/6 das perguntas positivas novas. Os denominadores
separam 33 perguntas positivas e 14 negativas. A recuperação acerta
a página em posição 1 no caso **P04** mesmo sem expansão; na ML.3.3,
com os documentos *mais longos*, ela falhava no top-3. Alteração do
formato/tamanho dos documentos modifica o teste, então **não existe
prova isolada de causalidade** entre comprimento e resultado. A
expansão não foi útil neste conjunto mais curto, e não deve ser
ativada no produto com base nesses números.

Custos observados: codificação dos 40 vetores em lote ~34.753 ms;
carregamento do modelo (runtime já quente) ~1.209 ms; gravação SQLite
~5,39 ms; pico RSS do processo ~1.888 MB (sem VRAM medida).
Em 47 perguntas, recuperação híbrida p50 ~395 ms / p95 ~550 ms;
expansão BM25 adicional p50 ~0,164 ms / p95 ~0,206 ms.
Esses tempos **não** medem resposta final do assistente ou o custo
de LLM e não devem ser comparados diretamente com a ML.3.3 de
documentos mais longos. O custo de construir o índice lexical é
pequeno, mas não está incluído no valor p95 de "overhead de busca".

### Auditoria de suficiência: falsos positivos e falsos negativos

Quatro perguntas sem resposta próxima ao domínio foram introduzidas
antes da segunda execução: senha para laboratório, revisão de estoque
inexistente, localização em sala da biblioteca e preço de curso. Não
há essas informações no corpus inventado. Elas diferem das dez
negativas fáceis ou externas ao domínio: palavras e assuntos aparecem
nas fontes, mas **a afirmação solicitada não está documentada**.

Matriz de confusão do diagnóstico de *cobertura de palavras*, usando
47 casos (33 respostas possíveis e 14 negativas). TP aceita caso
positivo, FN rejeita positivo indevidamente, FP aceita negativo
indevidamente, TN rejeita negativo:

| Limiar experimental | TP | FN | FP (indesejado) | TN |
| --- | ---: | ---: | ---: | ---: |
| 0,01 | 30 | 3 | 4 | 10 |
| 0,25 | 26 | 7 | 4 | 10 |
| 0,50 | 14 | 19 | 3 | 11 |
| 0,75 | 4 | 29 | 0 | 14 |

Os quatro negativos difíceis enganam o critério nos limiares 0,01
e 0,25. Ele rejeita perguntas válidas mesmo no valor permissivo
0,01 (P01, H04, H05). Um limiar mais severo diminui falsos positivos
ao custo de muitas respostas válidas rejeitadas. São *observações
diagnósticas* com rótulo "presença da página correta no corpus", e
não verificações de veracidade de uma resposta gerada. **Não
ativar nenhuma dessas regras para abstenção automática.**

### Decisão e sequência

**ML.3.6 concluída como laboratório, sem rollout.** A expansão
barata funciona com passagens reais do índice temporário e preserva
o top-3, mas não adicionou cobertura no teste de 40 passagens curtas.
O sistema continua incapaz de saber que os 14 casos negativos não
têm fundamento, mesmo oferecendo fontes próximas.

**Próxima prioridade proposta: ML.3.7 — verificação da afirmação na
passagem e proveniência de evidências.** Projetar teste independente
de claim-evidence (entailment/contradição/ausência), separar recuperação
da decisão de resposta, adicionar revisões contraditórias, páginas
e controle de acesso/autorização e medir falsas aceitações antes de
propor qualquer ativação. Reranker ML.3.4 continua bloqueado pela
ausência de modelo completo offline.
