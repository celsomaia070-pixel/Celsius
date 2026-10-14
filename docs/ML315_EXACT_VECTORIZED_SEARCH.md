# Celsius — ML.3.15: busca vetorial exata NumPy, stream vs cache de conta

Data: 14/10/2026.
Branch: agent/consolida-web-seguranca.
Status: **somente laboratório sintético offline; NÃO integrado à produção**.

## Objetivo

A ML.3.14 mediu que ANN baseado em oito hiperplanos e buckets LSH
ganhava velocidade, mas perdia aproximadamente 37% dos top-5 da busca
exata mesmo no raio 2, com 100 mil vetores. O Celsius de produção
continua com LocalVectorCollection.query (SQLite + loop Python).

Nesta etapa comparamos três caminhos sobre o **mesmo** SQLite:
1. Referência: consulta exata atual do LocalVectorCollection.query,
   com o mesmo top-5 e operações float32 existentes.
2. Busca exata vetorizada em streaming: percorrer SQLite em lotes
   de até 512, validar proprietário/SHA e metadados do trecho
   ANTES do ranking, usar NumPy para triagem, recalcular escalar
   candidatos próximos do limiar e manter top-k em heap.
3. Cache aquecido de matriz NumPy por principal: carregar até
   100 mil vetores elegíveis de um SQLite, guardar matriz e normas
   em RAM e fazer produto matricial; refinar empates próximos com
   a pontuação exata original. Comparar a versão do SQLite por
   uma conexão read-only persistente antes e depois da consulta,
   além de consultar novamente os IDs selecionados e validar SHA.

**Nenhum índice ANN, aproximação por buckets, download de pesos,
modificação em core/vector_store.py ou ai/rag.py foi utilizado.**

## Segurança — limitações da demonstração

- O dono provém de rag_owner_id (Principal autenticado), não de
  parâmetro controlado pelo texto do usuário. A busca não admite
  o principal legado local e exclui metadados de outras contas
  antes de calcular similaridade.
- SHA-256 do trecho e rag_scope_version são verificados; documentos
  com provenance_mode=managed são **sempre recusados** neste shadow,
  pois ainda falta integrar o ledger verificado de arquivo PDF
  original. Isso é fail-closed, não suporte funcional à biblioteca.
- Antes de retornar dados, a versão streaming faz leitura atual
  dos IDs; se o trecho foi apagado ou corrompido, deixa de retorná-lo.
- O cache aquecido usa PRAGMA data_version na MESMA conexão read-only
  para detectar commits realizados por outra conexão. Ao mudar
  o banco, a consulta falha e exige reconstrução da matriz.
  Trocar de principal também falha e não reutiliza dados de conta.
- Não há compartilhamento de cache entre contas; em produção,
  a RAM seria proporcional a cada conta ativa. Data_version
  NÃO substitui controle de geração de base, protocolo de backup,
  ledger/tombstones, ACLs, invalidação entre processos nem auditoria
  de substituição de arquivo.
- As somas float32 vetorizadas podem ter diferenças de arredondamento
  em relação ao dot escalar. Candidatos a até 0,001 do limiar de
  top-k são reavaliados exatamente com as operações do legado.
  Equivalência foi *observada no benchmark*, não provada para
  todos os padrões numéricos adversariais possíveis.
- Cache do experimento tem teto de 100 mil linhas e 2.048
  dimensões; bases acima do teto devem falhar, não exigir RAM
  ilimitada. Nenhuma alocação persistente é feita.

## Corpus e evidências

Relatório:
.tmp/ml315/exact-warm-100k-20261014.json

Dados totalmente sintéticos, determinísticos, criados com
scripts/benchmark_ml314_vector_index.py e SQLite da aplicação:
10 mil e 100 mil trechos, 1.024 dimensões float32,
64 centros de tópicos fictícios. Nove consultas por volume:
seis vetores existentes e três consultas aleatórias.
Cada consulta compara os IDs e sua ordem contra o próprio
LocalVectorCollection.query original no mesmo banco.
As consultas alternam a ordem de execução entre referência
e candidatos, mas os testes são locais sem concorrência de clientes.

| Vetores | Legado p50 | Stream p50 | Cache quente p50 | Cache build |
| ---: | ---: | ---: | ---: | ---: |
| 10.000 | 156,57 ms | 175,74 ms | 2,11 ms | 209,92 ms |
| 100.000 | 1.617,95 ms | 1.743,03 ms | 16,50 ms | 1.732,16 ms |

| Vetores | Legado p95* | Stream p95* | Cache p95* | Cache float32 |
| ---: | ---: | ---: | ---: | ---: |
| 10.000 | 192,02 ms | 277,86 ms | 2,84 ms | 41.000.000 bytes |
| 100.000 | 2.227,48 ms | 1.999,99 ms | 16,71 ms | 410.000.000 bytes |

*Nearest-rank calculado sobre só nove consultas, NÃO SLA/p95
estatisticamente estável.

Resultados de igualdade de ranking top-5:
- Streaming: 9/9 com 10k; 9/9 com 100k;
- Cache quente: 9/9 com 10k; 9/9 com 100k;
- Recall@5 observado de 100% para ambas as alternativas
  nesses mesmos exemplos. A segurança de arquivos gerenciados
  e a pertinência semântica de respostas reais não foram medidas.

No 100k, o cache quente foi ~98x mais rápido por consulta
na mediana **após carregado**, mas consumiu 410 MB só com
vetores/normas, além do Python/SQLite. Pico RSS amostrado
do processo principal: 1.051.893.760 bytes (~1,0 GB).
O benchmark total durou ~40,49 segundos, incluindo construção
do corpus e comparações. O corpus não inclui PDF, OCR, Qwen3,
NLI, reranker, rede ou produção multiusuário.

## Decisões

**Stream por lote:** não apresentou ganho de latência p50
e não deve substituir a busca de produção com base neste teste.
A comparação não isola apenas o custo do NumPy:
o streaming verifica todas as metadatas e os hashes dos 100k
trechos antes do ranking, enquanto a referência crua não
valida esses campos nessa etapa. Sua utilidade é demonstrar
uma política fail-closed com limite de memória.

**Cache aquecido:** mostrou aceleração expressiva em queries
repetidas, mas não está pronto para produção. É necessário
avaliar quotas de RAM por usuário, expiração, versões concorrentes
de ledger/arquivos, restauração/migração de banco, controle de
memória sob 10+ tenants e o ganho real com embeddings comerciais.
Não declarar velocidade de 16,5 ms para a experiência inteira
do usuário: esse tempo não inclui inferência, BM25, proveniência
do PDF ou geração da resposta.

## Testes e reprodução

Arquivo experimental:
scripts/benchmark_ml315_exact_batched.py

Testes:
tests/test_ml315_exact_batched.py

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml315_exact_batched.py -q --disable-warnings
    .\.venv\Scripts\python.exe scripts/benchmark_ml315_exact_batched.py --run --output .tmp/ml315/novo-benchmark.json

O script é inerte sem --run, só escreve relatórios JSON novos
dentro da pasta ignorada .tmp/ml315 e remove seus bancos
fictícios temporários. Nem os arquivos do cliente, nem
a branch main, nem o sistema RAG de produção são alterados.

## Próxima prioridade sugerida

ML.3.16 — protótipo de cache exato sob carga concorrente com
protocolo de geração/invalidação de ledger + vetores, tombstones,
limite total de RAM e contas simultâneas, e benchmarks com
fontes gerenciadas, mais queries e dimensões reais de modelo.
Somente após passar testes de propriedade de ranking,
autorização, backup/restauração, concorrência e desempenho
reavaliar uma integração gradual, com feature flag desligada
por padrão e possibilidade de rollback.

**A homologação empresarial multiusuário continua pendente.**
