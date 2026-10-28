# P0.W19.2 — Commit atômico de vetores e recibos de origem

Data: 21/10/2026. Escopo: experimento local **desativado por padrão**. Não houve migração, ativação de feature flag, publicação ou commit.

## Motivação

O fluxo anterior escrevia primeiro os vetores no SQLite local, depois os recibos de trechos no banco `rag_source_ledger.sqlite3` e, por fim, eliminava os IDs vetoriais obsoletos. Esses três passos eram operações duráveis separadas. Uma falha entre eles poderia deixar inconsistência transiente, ainda que a leitura protegida pelo ledger negasse trechos sem comprovante.

## Contrato implementado

Foi acrescentado `LocalVectorCollection.replace_managed_document_atomic`, invocado por `RAGService.index_document(..., _atomic_managed_commit=True)` **apenas** quando `DocumentLibraryService` recebe `durable_reindex_ownership=True` e processa um job protegido.

Essa operação usa **SQLite ATTACH + uma única transação BEGIN IMMEDIATE**, com journals `DELETE`, `synchronous=FULL` e arquivo de origem e ledger conferidos. A validação exige igualdade de proprietário, registro, SHA-256, revisão, nome de origem e metadados dos trechos. Antes da escrita há nova validação de ACL/escopo e da versão do ledger sob transação.

A transação grava os vetores atualizados, substitui os comprovantes `managed_passages` e exclui os vetores obsoletos, tudo antes de um **único commit entre os dois bancos anexados**. Falhas antes do commit deixam ambos os bancos no estado anterior, sem recuperação por reexecução automática. Bancos em modo WAL são recusados para esse caminho, pois não oferecem o mesmo contrato de atomicidade entre arquivos.

A atualização final do cadastro de documentos em `business_records` continua separada. Caso o processo caia entre o commit conjunto e a mudança do status do cadastro, a execução permanece `Processando` e os claims continuam ativos; `recover_document_explicit` revalida origem, ledger, autorizações e exclusividade antes de reindexar idempotentemente, sem duplicar IDs de trecho. A recuperação segue **interna**, explicitamente autorizada e apenas experimental.

## Testes de falha

- `tests/test_managed_atomic_commit.py`: substituição conjunta correta de vetores/recibos, rollback após exceções nos três estágios (`after_vectors`, `after_passages`, `before_commit`), encerramento controlado de subprocessos fictícios nesses estágios, proteção de revogação e recusa fail-closed de banco WAL.
- `tests/test_document_atomic_crash_recovery.py`: subprocesso fictício encerrado após commit conjunto e antes do catálogo; novo processo valida os vetores/recibos já duráveis, confirma `Processando`, exige recuperação explícita e conclui `Indexado` com 1 vetor, recibo válido e origem original preservada.
- Prova com modelo `Qwen/Qwen3-Embedding-0.6B` real, carregado offline do cache, reexecutada em `output/platform_w192_real_atomic_commit_20261021/probe.json`: indexação e encerramento durável confirmados, 1 vetor, arquivo original intacto.
- Regressão dirigida do Python/JS e linters: consultar `output/platform_w192_atomic_commit_20261021` para códigos de saída consolidados.

## Limites e riscos

A atomicidade aqui abrange **vetores e recibos no SQLite local**, não transaciona em conjunto o catálogo de negócios, a auditoria externa, nem revogações em autoridade externa. A gravação no catálogo continua sendo uma etapa posterior, recuperável, mas não um commit atômico de três bancos. Regras de arquivos por conta/nome e locks duráveis só coordenam processos participantes. É necessário homologar concorrência com processos legados, recuperação de uploads parcialmente admitidos, eventual rollback do catálogo, falhas reais do sistema operacional/durabilidade física, e end-to-end autenticado na interface/API antes de habilitar comercialmente.

Não usar esse resultado como prova de atomicidade distribuída ou de homologação de toda a P0. Todos os ensaios criam dados temporários fictícios. Nenhum processo real do usuário foi encerrado.
