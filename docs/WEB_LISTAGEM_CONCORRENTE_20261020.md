# P0.W4 — listagem durante indexação web

## Problema e mudança

O encoder mantinha `RAGService._lock` durante a indexação; `document_summaries()`
esperava esse mesmo lock, inclusive quando a consulta vinha de outra conta.
No Chrome, a biblioteca não conseguia mostrar o registro em processamento.

`core/vector_store.py` agora oferece snapshot dos textos/metadados já confirmados
por conexão SQLite somente de leitura. A listagem calcula o caminho pela identidade
confiável, valida a pasta gerenciada e não consulta o ponteiro compartilhado de outra conta.
Não cria índice ausente, não lê embeddings e não altera o modo de journal do writer.

`ai/rag.py` continua conferindo propriedade, digest de cada trecho e prova atual
da fonte gerenciada. O registro de fontes é inicializado uma vez por consulta,
sem reutilizar decisões de validade entre trechos ou pedidos. `core/documents.py`
também reutiliza essa inicialização dentro da listagem, mantendo a conferência
de propriedade/revogação de cada registro. Não há cache de hashes/autorização,
migração de schema ou ativação do cache experimental ML.3.

## Reprodução controlada no Chrome

Duas sessões independentes, ambas autorizadas à biblioteca; PDF fictício idêntico
antes/depois, API HTTP real em loopback, armazenamento/extração reais. O encoder
é determinístico e espera numa barreira de 3 s; este protocolo não mede inferência.

| Consulta | Antes | Depois |
|---|---:|---:|
| Proprietário | 3130.0 ms | 63.3 ms |
| Outra conta autorizada | 3130.9 ms | 38.4 ms |
| Estado observado ainda com encoder retido | Indexado após liberar | Processando |

Resultado final: **9/9 verificações**. A conta alheia não recebeu o documento;
o proprietário viu a conclusão e a tela atualizou sem reload, sem erros JavaScript
e sem QApplication. Uma execução por versão não estabelece distribuição ou SLA.

## Modelo de embeddings real e limite remanescente

Complemento com Qwen3-Embedding-0.6B local em CPU, quatro threads, importação real
de PDF de uma página e catálogo previamente preenchido pelo ensaio W2. Sem GGUF.
A primeira versão independente do lock ainda levou 4.702,581 ms para listar.
Após reduzir inicializações por trecho, observou-se 1.031,908 ms; a versão final,
com inicialização reaproveitada também por registros, observou **710.895 ms**.

São ensaios sucessivos com catálogo crescente e tarefas concorrentes; não constituem
comparação estatística controlada entre essas três latências. Confirmam que o
documento em processamento ficou visível antes da conclusão real do encoder.
Propriedade de eventos/documentos, conclusão e tela sem reload passaram (**10/11**).
O alvo exploratório de **500 ms não foi atingido**; essa verificação permanece falsa
no JSON, e `passed=false` foi preservado. A conclusão do job foi observada em
3.963 s neste PDF pequeno; não comparar com o PDF de 12 páginas.

## Testes e evidências

- Reprodução inicial: seis casos aguardaram o encoder; leitura de conta sem índice
  também criava um banco vazio. Três contratos adicionais de snapshot/caminho
  foram acrescentados antes da implementação, e um caso cobre metadados malformados.
- Versão final: **209 aprovados**, sem falhas/erros,
  em `regressions_final.xml`. Inclui RAG, biblioteca, integridade, revogação externa,
  isolamento, permissões e invariantes offline. Os 208 da candidata são rodada
  anterior com um caso a menos, não uma contagem adicional de testes únicos.
- Ruff e formatação aprovados nos cinco arquivos; `git diff --check` aprovado.
- Bateria geral anterior à incorporação W4: **4.163 aprovados/3 ignorados/58 desmarcados**,
  cobertura de **78.39%**, gate de 50% aprovado, em
  `output/platform_web_regression_20261020`. Não representa a suíte geral pós-W4.
- Os arquivos de requisitos sincronizados e lock passaram nas verificações.
- A sonda offline bloqueou a tentativa de descoberta de IP `8.8.8.8` do helper de
  rede; não houve download nem conexão externa de documentos, RAG ou inferência.

Evidências e hashes: [P0.W4_results.json](../output/platform_web_listing_20261020/P0.W4_results.json).
Logs, relatórios de cada tentativa e imagens ficam na mesma pasta; ensaios com
alvo de latência não atingido foram preservados.

## Repetição e reversão

```powershell
.venv\Scripts\python.exe scripts/benchmark_web_document_listing.py --run --output-dir output/listing_nova_rodada
.venv\Scripts\python.exe -m pytest tests/test_document_listing_concurrency.py tests/test_documents.py tests/test_rag.py tests/test_hybrid_rag.py tests/test_ml310_rag_isolation.py tests/test_ml311_source_provenance.py tests/test_ml312_concurrency.py tests/test_ml318_revocation_authority.py tests/test_module_access_ingress.py tests/test_resource_access.py tests/test_offline.py -q -m "not slow and not integration"
git apply --reverse --check output/platform_web_listing_20261020/P0.W4.patch
```

O patch isolado contém somente o incremento nos três arquivos de produção.
A verificação de reversão passou sem aplicar a reversão. Preservar alterações
anteriores; após reverter, as regressões de concorrência devem reproduzir a espera.

## Próximo incremento

Corrigir reinício do servidor: a reprodução HTTP separada em
`output/platform_web_restart_20261020/before/restart.json` mostrou health=200
nas duas partidas, mas chat=202/completed na primeira e 409 na segunda,
porque o coordenador permanece encerrado. Preservar jobs/documentos e recusar
reabertura enquanto tarefas anteriores ainda estejam encerrando. O alvo de
latência do catálogo preenchido e o progresso/cancelamento da indexação continuam pendentes.
