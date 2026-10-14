# Celsius — ML.3.14: índice vetorial aproximado e reconciliação segura

**Data:** 14/10/2026.
**Branch:** agent/consolida-web-seguranca.
**Status:** laboratório offline concluído; **indexador ANN NÃO aprovado para produção**.

## Problema e hipótese

O método atual em core/vector_store.py (LocalVectorCollection.query)
carrega todas as linhas da coleção e compara cada vetor por cosseno
em um loop Python. A ML.3.13 mediu custo elevado com 100.000 chunks.
FAISS e hnswlib não estavam instalados no equipamento e não foram
instalados/downloadados nesta etapa.

Para comparar sem substituir o código de produção, a ML.3.14 implementou
um índice de buckets experimentais, baseado em oito hiperplanos
aleatórios (LSH). O índice fica em uma tabela adicional, SOMENTE
no SQLite sintético temporário, e é consultado usando:
- raio 0: bucket da consulta (1 de 256);
- raio 1: bucket mais vizinhos que diferem em 1 bit (9 de 256);
- raio 2: acrescenta vizinhos que diferem em 2 bits (37 de 256).

Os candidatos retornados são reranqueados pelo cosseno real, apenas
DENTRO dos buckets selecionados. O índice não é exato; aumentar
o raio melhora a recuperação mas aumenta o custo.

## Dados, segurança e metodologia

- 10.000 e 100.000 embeddings fictícios, normalizados, de
  **1.024 dimensões float32**, divididos em 64 tópicos artificiais,
  com ruído determinístico. Seis consultas por vetor presente
  no corpus e uma consulta fora da distribuição.
- Ground truth: LocalVectorCollection.query real, exata, top 5.
  Recall@5: fração média dos top-5 exatos também achados no ANN.
  Top1 hit rate: quanto o melhor resultado da consulta exata
  aparece entre os cinco resultados ANN.
- Os resultados mostram o custo de construir buckets, de buscar
  e de validar o escopo e SHA do texto sintético antes do ranking.
  Os buckets nunca são escolhidos de todos os tenants conjuntamente:
  query usa o Principal atual como owner_id, assim como a
  geração da tabela lateral; metadados com owner divergente
  são rejeitados **antes** do ranking.
- Contas legadas local são recusadas neste protótipo.
  Fontes managed são rejeitadas por padrão: não existe
  integração do protótipo com o ledger de proveniência da produção.
  A implementação real de RAG não foi modificada.
- Sete queries por cenário são amostra exploratória para comparação,
  NÃO p95 estatisticamente robusto nem SLA.
- O corpus de vetores de tópicos artificiais não representa
  as diferentes áreas/idiomas/documentos de clientes.
  Testes de falsificação de documento/metadados e isolamento
  entre principais são feitos com bancos temporários.

## Medições corrigidas em 100 mil vetores

| Método | p50 | p95 nearest-rank (7 queries) | Recall@5 | Top1 hit rate |
| --- | ---: | ---: | ---: | ---: |
| Linear exato do Celsius | 1.649,48 ms | 2.190,98 ms | 100% | 100% |
| LSH raio 0 | 13,49 ms | 24,33 ms | 17,14% | 85,71% |
| LSH raio 1 | 113,76 ms | 138,67 ms | 37,14% | 85,71% |
| LSH raio 2 | 443,63 ms | 505,64 ms | 62,86% | 85,71% |

| Método | p50 exato | p50 LSH raio 0 | p50 raio 1 | p50 raio 2 |
| --- | ---: | ---: | ---: | ---: |
| 10 mil chunks | 152,55 ms | 2,68 ms | 10,52 ms | 33,85 ms |
| 100 mil chunks | 1.649,48 ms | 13,49 ms | 113,76 ms | 443,63 ms |

Com 100k, o índice secundário foi construído em ~4.399 ms
(após a construção do corpus, ~não incluindo embeddings de modelo).
Tamanho final do arquivo SQLite ~472,35 MB, incluindo vetores e buckets.
Pico RSS amostrado do processo: ~719 MB. O modo raio 2 examinou,
em média, 15.029 candidatos por consulta com 100k.
Os tempos do primeiro ensaio foram descartados para métricas de
recall porque as seis consultas tinham o mesmo rótulo, criando
comparações incorretas. A instrumentação foi corrigida, a bateria
repetida e testes garantem que a cobertura por raio não diminua.

**Decisão: NÃO integrar LSH à produção.** A redução de custo não
compensa perder ~37% dos cinco melhores resultados no modo
mais abrangente. A presença do top 1 em 6/7 consultas é
insuficiente para garantir recall robusto. A consulta fora da
distribuição perdeu seu melhor candidato nesse pequeno ensaio.

Além da precisão, o protótipo exigiria sincronizar o sidecar após
inclusões, revisões, exclusões e mudanças de identidade; falhar nisso
pode provocar falsos negativos. O protótipo, portanto, não implementa
rollout, troca de motor do RAG, NLI nem migração automática.

## Reconciliação operacional — dry-run, sem aplicação

Script: scripts/benchmark_ml314_reconciliation.py
Relatório: .tmp/ml314/reconciliation-20261014.json

O auditor constrói um manifesto com os contadores existentes de
ML.3.13, sem copiar trechos, títulos, caminhos ou IDs para o relatório.
Antes e depois da leitura, calcula SHA-256 dos dois bancos SQLite
e dos arquivos originais do laboratório para detectar qualquer
alteração durante o inventário. Quando um operador for avaliar o
diagnóstico, validate_still_current recalcula o estado e bloqueia
um plano desatualizado.

O conjunto sintético contém quatro inconsistências: metadados
de titularidade divergentes, trecho sem comprovante de origem,
fonte managed ausente e texto legado sem atestado. O dry-run
identificou as quatro, sem editar vetores ou ledger durante a
auditoria. A inclusão posterior de arquivo ou vetor invalidou
o manifesto, como esperado.

Não existe modo --apply nem método que remova ou mova dados:
as flags can_delete_vectors, can_repair_ledger,
can_change_owners e can_auto_migrate são todas falsas.
O relatório inclui operator_approval_collected=false.
Não foi solicitada aprovação nem realizada operação em
dados do usuário. Uma futura reconciliação real exigiria
autorização expressa do operador, backup, quarentena,
preflight e revisão de corrida entre transações.

## Reprodução (apenas arquivos fictícios, sem baixar modelos)

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml314_vector_index.py tests/test_ml314_reconciliation.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml314_vector_index.py --run --output .tmp/ml314/novo-index.json
    .\.venv\Scripts\python.exe scripts/benchmark_ml314_reconciliation.py --run --output .tmp/ml314/novo-dryrun.json

Ambos os runners são inertes sem --run e produzem somente
relatórios JSON novos, restritos à pasta ignorada .tmp/ml314.
Nenhum arquivo de cliente, senha, vetor real ou modelo remoto
foi acessado ou exportado.

## Próximos gates antes de recomendar um motor alternativo

1. Comparar uma busca EXATA vetorizada em lotes, preservando
   100% de recall e a mesma segregação por conta.
2. Avaliar um motor ANN robusto (ex. HNSW/FAISS) somente se o
   ambiente/instalação permitir, com corpus representativo em
   português e testes de recall muito maiores.
3. Atualizações transacionais do índice secundário, remoções
   e tombstones, revalidação de permissões e provedores de
   páginas originais — indispensáveis para ativar alternativa.
4. Medir P50/P95 com centenas de queries, cargas concorrentes,
   dimensão real dos embeddings e dados de pré-produção
   previamente autorizados.
5. Para reconciliação real, construir um workflow separado com
   consentimento, revisão humana, dry-run repetido, backup
   verificável, quórum de aprovação e trilha de auditoria;
   não transformar esta rotina experimental em ferramenta
   destrutiva.

**ML.3.14 não homologa o Celsius para multiusuário empresarial.
O RAG linear de produção permanece inalterado.**
