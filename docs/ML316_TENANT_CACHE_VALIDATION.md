# Celsius — ML.3.16: cache exato multiusuário, proveniência e limites de RAM

**Data:** 14/10/2026. **Branch:** `agent/consolida-web-seguranca`.
**Estado:** laboratório sintético aprovado nos testes direcionados.
**Ativação empresarial ou no RAG de produção: NÃO AUTORIZADA.**

## Objetivo e contexto

ML.3.15 observou aproximadamente 98x de aceleração em uma
consulta exata aquecida de 100.000 vetores sintéticos de 1.024
dimensões, mas excluía todos os documentos gerenciados, não
implementava controle global de RAM e não testava concorrência
entre contas. Nesta ML.3.16, o experimento foi ampliado sem
modificar `ai/rag.py`, `core/vector_store.py` ou o modelo ativo.

Os scripts novos `scripts/benchmark_ml316_tenant_cache.py` e
`scripts/benchmark_ml316_lab.py` são um **protótipo de pesquisa**,
sem importação no fluxo de produção. Os resultados foram validados
com `tests/test_ml316_tenant_cache.py`.

## Medidas de segurança implementadas no experimento

- **Isolamento por conta:** cada matriz usa obrigatoriamente a
  identidade de `current_principal()`, permissão `knowledge:read`
  e o caminho privado obtido por `rag_db_path(data_dir, owner)`.
  Não admite o principal legado local nem herda documentos de outra
  conta. Não confia em `owner_id` informado pelo usuário.
- **Cota global e LRU:** parâmetro máximo de bytes por processo,
  número máximo de contas e limite por conta; consulta bloqueada
  antecipadamente quando a matriz excederia o orçamento.
  O gerenciador remove caches de uso mais antigo e fecha os handles
  SQLite, em vez de manter todas as contas residentes.
- **Concorrência entre threads:** bloqueio `RLock` do gerenciador
  envolve obtenção, uso, invalidação e fechamento do snapshot,
  permitindo que uma thread remova o cache de outra sem acesso à
  conexão já fechada. SQLite read-only usa
  `check_same_thread=False` somente porque o gerenciador
  serializa essas operações. A primeira tentativa reproduziu uma
  exceção de afinidade de thread; ela foi corrigida e testada.
- **Revisões / tombstones:** `PRAGMA data_version` acompanha
  mudanças de outros handles tanto do SQLite vetorial quanto do
  ledger de origem. Quando qualquer um muda, a matriz é descartada
  e reconstruída antes de buscar novamente.
- **Integridade e revogação de fonte gerenciada:** a presença do
  vetor na matriz **não** torna o documento válido. Para cada trecho
  candidato gerenciado, o protótipo chama
  `SourceLedger.valid_passage`, que confere proprietário, revisão,
  tombstone, passagem e SHA-256 dos bytes atuais do arquivo.
  A checagem é repetida antes da entrega. Arquivos removidos,
  modificados, inexistentes ou com recibos forjados são bloqueados.
- **Revalidação de conta:** a permissão é verificada antes e depois
  de calcular o ranking, incluindo mudanças do resolver de contas;
  conta desativada ou acesso de leitura revogado durante a consulta
  não recebe o resultado.
- **Ranking:** multiplicação matricial NumPy mais refinamento dos
  candidatos próximos ao limite com as operações escalares do
  `LocalVectorCollection.query`. O benchmark informa comparação
  dos IDs top-5 **na mesma ordem** no corpus sintético.

## Resultados sintéticos medidos

Arquivo do benchmark:
`.tmp/ml316/tenant-cache-20261014.json`.

Gates: **16/16** verificações no runner, com quatro contas,
32 documentos simples mais uma fonte gerenciada por conta.
Cota de demonstração: 17.360 bytes para no máximo **duas**
matrizes residentes. Todas as contas recuperaram apenas seus
documentos, sem conteúdo de outra conta. A mutação do arquivo
original, tombstone e remoção do vetor bloquearam o trecho.
Os testes adicionais cobrem cinco contas em threads, perda de
autorização durante consulta, revisão do documento e metadados
de proveniência falsos.

| Vetores sintéticos | Primeira consulta + construção | Cache aquecido p50 | p95* |
| ---: | ---: | ---: | ---: |
| 10.000 | 198,12 ms | 23,09 ms | 24,93 ms |
| 100.000 | 2.922,66 ms | 49,78 ms | 59,96 ms |

*Percentil nearest-rank de somente 9 consultas — **não** é um
SLA nem uma amostra estatisticamente robusta.

Os testes de benchmark recuperaram **top-5 idêntico em 9/9
consultas por volume**. Vetores de 1.024 dimensões, float32, e
64 centros de tópicos gerados artificialmente. Com 100 mil
vetores, a matriz de cache (incluindo normas) ocupa
**410.000.000 bytes**; pico RSS amostrado durante toda a
execução **1.141.456.896 bytes** (~1,06 GiB).
Essas medidas **não incluem** embeddings gerados por Qwen,
extração de PDF, OCR, LLM, BM25, reranking nem latência de rede.
O benchmark de 100 mil vetores só tinha fontes não gerenciadas;
a segurança de arquivos originais foi aferida nos gates com
arquivos sintéticos menores.

Comparação histórica no mesmo equipamento: o cache sem checagens
extras da ML.3.15 teve mediana de 16,50 ms com 100 mil vetores.
Nesta etapa foram observados 49,78 ms, com verificações adicionais
de conta, versão e trechos. Não declarar uma desaceleração exata
da origem, pois são execuções diferentes, com carga/ambiente variáveis.

## Reproduzir

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml316_tenant_cache.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml316_tenant_cache.py --run --output .tmp/ml316/novo-ensaio.json

Sem `--run`, o script só mostra ajuda. Saídas JSON apenas
sob `.tmp/ml316`, sempre em nome de arquivo novo; bancos
sintéticos removidos ao final. Sem migração de bancos legados,
eliminação automática, downloads ou alterações no índice real.

## Limitações e gates pendentes

1. O `RLock` global **serializa consultas** entre contas neste
   processo. A carga distribuída e throughput simultâneo não
   foram homologados; testes de threads não equivalem a
   multi-processo, cluster ou servidor compartilhado.
2. Cache é exclusivamente **em memória e experimental**:
   não trata rotação de arquivos, restauração do SQLite a partir
   de outro inode/cópia, consenso de versão entre vários nós,
   ACLs de filesystem do host nem backups com escrita concorrente.
3. O ledger local não é assinatura independente. A validação
   ocorre antes da saída do método; corridas com revogação após
   a última checagem e antes da efetiva entrega por rede exigem
   um protocolo de autorização transacional de maior alcance.
4. Rehashing repetido de PDFs reais pode consumir CPU/I/O; o
   benchmark de escala não cobre fontes gerenciadas volumosas.
5. Matrizes de 410 MB **por conta ativa** exigem quotas, métricas
   de uso, limites simultâneos e revalidação periódica em
   pré-produção. Esta versão evita exceder os budgets **nominais
   da matriz**, não controla toda a RAM de Python/NumPy/SQLite.
6. Há algoritmo heurístico para refino de quase-empates float32;
   100% de coincidência nos corpora testados não prova equivalência
   universal nem qualidade semântica do texto gerado.
7. Não existe integração com `RAGService` ou feature flag de
   liberação. Não alterar a política atual de recuperação para
   usuários sem nova aprovação e teste de rollback.

**Próxima etapa sugerida, ML.3.17:** testes de invalidade após
backup/restauração e mudança de arquivo SQLite, carga concorrente
real entre múltiplos processos, cotas do processo completo e
comparações de recall/latência com documentos gerenciados
sintéticos maiores (inclusive PDF), antes de qualquer proposta
de implementação produtiva.

**Conclusão:** ML.3.16 valida um protótipo sintético com segurança
melhor que a ML.3.15, mas NÃO homologa liberação empresarial.
