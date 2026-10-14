# Celsius — ML.3.17: cache multi-processo, backups e arquivos gerenciados

**Data:** 14/10/2026. **Branch:** `agent/consolida-web-seguranca`.
**Resultado:** diagnóstico sintético concluído, **integração produtiva BLOQUEADA por falha de revogação após rollback de backup**.

## Contexto

A ML.3.16 testou matrizes exatas de 100 mil vetores de 1.024 dimensões
com cache por conta e validação de origem. Ela usava `PRAGMA data_version`
para invalidação, mas essa verificação sozinha não prova que o mesmo
arquivo físico de banco continua em uso após restauração.

A ML.3.17 é um ensaio OFFLINE. Foram usados os componentes reais
`SourceLedger`, `LocalVectorCollection`, `MultiTenantCache` e
os mesmos checks de integridade da ML.3.16, **somente sobre bancos
SQLite temporários inventados** em `.tmp/ml317`.

## Correção aplicada ao protótipo experimental

No script experimental `scripts/benchmark_ml316_tenant_cache.py` foi
acrescentada a invalidação conservadora por identidade física de
arquivo, tamanho e timestamps de vector DB e ledger. Cada consulta
compara essas informações e `PRAGMA data_version` antes de acessar
e antes de devolver trechos. Ao observar modificação, o snapshot
em memória é descartado e reconstruído.

A verificação é um controle de invalidação por metadados locais,
**não** uma assinatura criptográfica ou um controle de anti-rollback:
um operador ou atacante com acesso aos backups e arquivos do host
pode restaurar uma versão antiga completa.

## Evidências do experimento

Relatório: `.tmp/ml317/resilience-final-20261014.json`

| Gate | Resultado |
| --- | --- |
| Subprocesso independente altera o arquivo original | Detectado; trecho não liberado |
| Subprocesso independente grava tombstone | Detectado; documento revogado oculto |
| Subprocesso independente exclui vetor | Detectado; trecho excluído não aparece |
| Backup restaura apenas vetores sem apagar tombstone | Documento permanece bloqueado |
| Cache nota restauração de banco e reconstrói snapshot | Passou |
| Cinco contas; no máximo duas matrizes residentes | Orçamento nominal respeitado; 3 remoções LRU |
| PDF gerenciado sintético com hash obrigatório | Alteração dos bytes bloqueada |
| **Backup anterior à revogação restaura ledger antigo** | **FALHOU: documento previamente revogado reaparece** |

**Detalhe do bloqueio:** a ML.3.11 usa tombstone no
`rag_source_ledger.sqlite3`. Se apenas os vetores são restaurados
de um backup antigo, o tombstone atual protege a fonte. Se o próprio
arquivo do ledger é restaurado de uma cópia ANTERIOR à revogação,
o tombstone some. Nesse cenário sintético, a reconstrução do
cache segue corretamente a fonte antiga, que volta a parecer válida.
Portanto, **a invalidação de cache funciona, mas a revogação
durável contra retrocesso de backup NÃO está garantida**.

Este problema não é específico da aceleração: afeta a arquitetura
de fonte/tombstone quando todos os registros de autorização são
restaurados de um snapshot antigo. Não autoriza afirmar que o
controle de revogação é suficiente para a homologação multiusuário.

## PDF e uso de memória

Um PDF sintético válido de **4.194.865 bytes**, criado localmente
sem arquivo de cliente, teve sete buscas no cache. As seis buscas
aquecidas apresentaram **p50 de 35,50 ms e p95 nearest-rank de
39,63 ms**, incluindo rehash dos bytes atuais da fonte.
Esse é o custo de uma fonte pequena e única; não inclui OCR,
extração de texto, geração LLM, BM25 ou centenas de PDFs.

Cinco contas com 1.500 vetores fictícios de 128 dimensões cada
foram usadas com no máximo duas matrizes residentes. O orçamento
nominal de matrizes foi 1.550.000 bytes; pico RSS observado
118.390.784 bytes, aumento amostrado aproximado 15,77 MB.
**A cota de matrizes não limita a RAM total de Python/NumPy/SQLite**,
e o ensaio não mede dez contas de 100 mil vetores simultaneamente.

## Etapas antes de integração com feature flag

1. Construir e homologar uma **autoridade de revogação independente
   do conjunto de backups restauráveis** (ex.: geração monotônica
   externa/autenticada ou confirmação central de revogações),
   com recuperação e trilha de auditoria. É necessário preservar
   revogações mesmo quando se restaura um backup antigo do ledger.
2. Testar restauração de arquivos, vetor e ledger em todas as
   combinações; garantir que não reative documento revogado.
3. Testar substituição física de arquivos SQLite no Windows e
   outros sistemas, snapshots ativos e falhas de energia. O
   experimento cobriu restauração via API de backup SQLite, não
   todos os mecanismos de `os.replace`.
4. Validar limitações de RAM total (RSS), maior número de
   contas e consultas concorrentes, além de fontes PDF muito
   maiores e OCR real.
5. Só depois considerar integrar o cache no `RAGService`,
   desligado por padrão, com fallback seguro ao índice tradicional
   e rollback observável. **Feature flag desligada não deve
   mascarar falha na própria fonte de revogação.**

## Segurança operacional e reprodução

Testes: `tests/test_ml317_resilience.py`.
Script: `scripts/benchmark_ml317_resilience.py`.

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml317_resilience.py -q --disable-warnings
    .\.venv\Scripts\python.exe scripts/benchmark_ml317_resilience.py --run --pdf-mb 4 --output .tmp/ml317/outro-audit.json

O comando de benchmark retorna **exit 2** quando há gate de
liberação reprovado, mas preserva o JSON com os resultados para
auditoria. Modos internos de subprocesso são restritos a
`.tmp/ml317`; sem `--run` o runner não executa o ensaio.
Nenhuma restauração tocou bancos reais, nenhuma alteração foi
feita na `main`, e nenhum modelo foi baixado.

**Decisão ML.3.17:** concluir a investigação experimental com
a pendência documentada, mas **não integrar o cache ao produto**
até eliminar o risco de rollback de tombstones.
