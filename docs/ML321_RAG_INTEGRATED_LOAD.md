# ML.3.21 — carga integrada do cache RAG experimental (20/10/2026)

**Situação:** gates SINTÉTICOS aprovados; ML.3 e homologação empresarial continuam
**PENDENTES**. Nenhum recurso foi ativado na instalação normal. Nenhum dado de
cliente, documento real ou modelo de produção foi usado.

## Implementação

- Novo `scripts/benchmark_ml321_integration_load.py` (executa apenas com `--run`).
- Novos `tests/test_ml321_integration_load.py`.
- Reutiliza `RAGService._dense_search`, `LocalVectorCollection`,
  `MultiTenantCache`, `SourceLedger` e a autoridade externa existentes.
- Armazenamento SQLite com contas distintas e conteúdo inventado, encoder
  determinístico de 64 dimensões, rede bloqueada, diretório descartável.
- Cada requisição verifica o top-5 contra o percurso exato antigo e detecta
  IDs de outras contas. O opt-in ocorre somente em objeto de Settings criado
  pelo ensaio; a flag instalada segue **false**.
- Gates de orçamento em bytes, LRU, limite de contas residentes, cancelamento
  no meio da varredura, revogação de documento na fronteira de entrega,
  revogação de permissão de leitura durante consulta, restauração do ledger
  anterior ao tombstone externo, ausência de fallback sob PermissionError,
  liberação de recursos e fallback não utilizado antes das falhas injetadas.
- RSS da aplicação amostrado via psutil (se disponível) ou Windows PSAPI.
  **Não** confundir com teto de RSS/medição contínua.

## Evidência executada

Ambiente: dispositivo CelsoMaia, Windows, Python 3.14.4, 20/10/2026.
Arquivo principal: `.tmp/ml321/integration-100k-access-20261020.json`.
Run inicial de tamanho intermediário: `.tmp/ml321/integration-load-20261020.json`.
Run anterior à inclusão da revogação de permissões:
`.tmp/ml321/integration-100k-20261020.json`.

| Métrica | 20 mil vetores (4 x 5 mil) | 100 mil vetores (4 x 25 mil) |
| --- | ---: | ---: |
| Pares de consultas / rankings idênticos | 16 / 16 | 12 / 12 |
| Dimensões | 64 | 64 |
| Original p50 / p95 (ms) | 45,95 / 101,73 | 235,09 / 301,25 |
| Cache 1ª consulta por conta p50 / p95 (ms) | 134,84 / 136,20 | 325,68 / 336,39 |
| Cache quente p50 / p95 (ms) | 23,39 / 23,69 | 25,78 / 27,34 |
| LRU: expulsões | 2 | 3 |
| Contas residentes no pico | 2 | 1 |
| Máximo de matrizes contabilizado | 2.600.000 bytes | 6.500.000 bytes |
| Orçamento de matrizes | 8 MiB | 8 MiB |

Na execução final com 100 mil vetores: RSS amostrado de 464.359.424 bytes
no início e até 544.739.328 bytes no período observado; não é o pico
contínuo nem a memória incremental exclusiva do cache. O orçamento de 8 MiB
forçou uma conta residente por vez, embora o limite lógico fosse duas.
Revogação de fonte, restauração e revogação de ACL durante entrega passaram.
A mudança de ledger injetada gerou aviso de snapshot obsoleto e fallback
seguro, comportamento esperado; PermissionError não ativou fallback.
`fallbacks_before_fault_injections == 0`.

Regressões específicas após a alteração final:
`python -m pytest -q tests/test_ml321_integration_load.py tests/test_ml320_cache_cancellation.py tests/test_ml319_rollout_cache.py --disable-warnings --maxfail=1`:
**24 passaram** (1.212 warnings do ambiente / dependências, não analisados).

Reprodução (em nova saída JSON, nunca sobrescrever medição anterior):

```powershell
cd E:\PythonProjectCELSIUS
python scripts/benchmark_ml321_integration_load.py --run --accounts 4 --rows-per-account 25000 --queries 3 --budget-mb 8 --max-cached-accounts 2 --output .tmp/ml321/integration-100k-nova.json
```

## Leitura dos resultados e gates ainda abertos

O p50 quente ficou cerca de 89% abaixo do p50 da busca original na pequena
amostra de 100 mil vetores; **a primeira busca por conta foi mais lenta**.
Medições são exploratórias, seriadas, cache quente versus original, diferentes
históricos de preparação e sem SLO. Os percentis têm 8/12/4 amostras,
conforme grupo, e **não** comprovam p95 em concorrência.

**Não demonstrado:** concorrência real de várias sessões/instâncias/processos;
carga mista com indexação e mudanças de ACL ao mesmo tempo; varredura de RSS
com amostragem contínua e pressão externa; modelos de embedding reais;
recuperação de PDFs reais autorizados, fontes longas e qualidade semântica;
desempenho com múltiplas dimensões, limites de 100 mil por conta; backup da
autoridade externa, ACL Windows e restauração completa; CI hospedado;
canais web/janela/celular/voz/WhatsApp; piloto e instalação limpa.

Controles empresariais de ML.3.19 permanecem obrigatórios: conciliar
tombstones legados somente sob aprovação, validar volume externo independente
e sua proteção/backup, homologar ACLs e observar rollback antes de qualquer
opt-in fora do laboratório. **Nenhuma ativação, migração ou homologação foi
feita neste recorte.** As etapas ML.0–ML.2 e ML.4–ML.11 não foram encerradas.
