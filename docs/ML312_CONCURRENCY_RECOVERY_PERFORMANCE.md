# ML.3.12 — concorrência, falhas e desempenho

Data: 14/10/2026. Status: ensaio sintético aprovado; produção não homologada.

## Correções

- core/vector_store.py e core/rag_source_provenance.py: conexões SQLite agora são fechadas explicitamente, com commit/rollback.
- ai/rag.py: BM25 sem fontes elegíveis não constrói um índice vazio que causaria divisão por zero.

## Gates

- Seis threads, três contas, 18/18 fontes autenticadas e nenhuma exposição cruzada.
- Dois processos independentes gravaram 10/10 chunks no mesmo índice com proveniência verificada.
- Dois encerramentos inesperados de processos-filhos deixaram um vetor órfão cada, mas nenhum trecho foi liberado.

## Desempenho observado

| Chunks artificiais | Inserção bulk | Consulta cosseno mediana (3 chamadas) | Primeira busca híbrida |
| ---: | ---: | ---: | ---: |
| 100 | 4,28 ms | 1,13 ms | 3,41 ms |
| 1.000 | 15,59 ms | 7,51 ms | 17,06 ms |
| 5.000 | 98,40 ms | 40,74 ms | 78,65 ms |

Arquivo SQLite com 5.000 chunks: 2.387.968 bytes. Pico RSS amostrado
do processo principal: 534.986.752 bytes; não inclui necessariamente
todos os processos filhos. Duração total do ensaio: 42,84 segundos,
incluindo inicialização dos processos-filhos.

Os dados vêm de vetores simulados de 4 dimensões e textos inventados,
sem custo de embeddings, PDF, OCR, NLI ou geração de respostas. Três
buscas por volume não estabelecem p95 nem SLA; não extrapolar para 100k.
A busca vetorial atual percorre todos os registros (custo aproximadamente
linear em número de chunks). A primeira busca híbrida monta BM25.

## Evidência e reprodução

Relatório local ignorado pelo Git:
.tmp/ml312/concurrency-final-20261014.json.

    cd E:\PythonProjectCELSIUS
    .\.venv\Scripts\python.exe -m pytest tests/test_ml312_concurrency.py -q
    .\.venv\Scripts\python.exe scripts/benchmark_ml312_concurrency.py --run --output .tmp/ml312/outra-medicao.json

O runner fica inativo sem --run, não aceita sobrescrever relatório JSON
e exige saída dentro de .tmp/ml312. Seus processos auxiliares também
exigem bancos sob essa pasta. Nenhum dado privado de usuário foi usado.
## Limites de segurança e recomendações

A proveniência e o índice vetorial usam dois SQLite diferentes, sem
transação global atômica. Os testes demonstraram que dois pontos de
interrupção deixam os registros órfãos indisponíveis ao RAG, mas
os vetores podem continuar ocupando espaço até reconciliação.

A execução cobriu três contas em seis threads e dois processos
gravando dados da mesma conta. Ainda faltam ensaios prolongados de
concorrência entre revisões do MESMO documento, interrupção durante
backup, múltiplos nós, contenção em rede e recuperação após queda elétrica.

Não foi provada integração completa dos mecanismos de revogação a
caches externos, arquivos exportados, históricos e outras ferramentas.
O plano de migração das fontes antigas permanece conservador, sem
atribuição automática de titularidade.

Não homologar a solução multiusuário empresarial com base apenas neste
ensaio. A recomendação para ML.3.13 é fazer inicialmente uma auditoria
somente-leitura de registros órfãos e revisões concorrentes, seguida
de carga realista com 10 mil e 100 mil chunks, vetores com dimensão
verdadeira, testes de p50/p95 e backup/restauração. Verificar também
ACLs e o impacto do rehashing de PDFs gerenciados.

A ML.3.12 não habilita NLI, ML.2, reranker, modelos remotos,
nem migra bases de clientes ou faz push ao GitHub.
