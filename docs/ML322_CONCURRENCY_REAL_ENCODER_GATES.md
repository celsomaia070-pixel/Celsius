# ML.3.22 — Concorrência interprocessos, RSS, encoder real e restauração sintética

Data: 20/10/2026. Branch: agent/consolida-web-seguranca.
**Situação: controles sintéticos aprovados, ML.3 em avaliação, sem homologação empresarial.**
Cache permanece desligado na instalação normal. Nenhuma ativação, migração, commit, push ou dado de cliente.

## Entregas

- scripts/benchmark_ml322_concurrent_rag.py — processos Python independentes, contas isoladas, SQLite real temporário e autoridade externa de revogação. Barreira sincronizada, revogação na etapa de entrega, restauração do ledger anterior sem restaurar a autoridade externa.
- scripts/benchmark_ml322_real_encoder.py — teste offline com Qwen3-Embedding-0.6B pré-cached em CPU; local_files_only=True e flags HF_HUB_OFFLINE / TRANSFORMERS_OFFLINE. Real gera os embeddings das consultas; dados indexados ainda são inventados e aleatórios.
- tests/test_ml322_concurrent_rag.py — subprocessos, revogação, restore, opt-in, limites, mock de encoder e RAM insuficiente.
- Resultados agregados JSON em .tmp/ml322; sem textos de usuários, documentos, modelos ou IDs de contas reais.

## Evidência — processo concorrente + backup antigo

Relatório final: .tmp/ml322/concurrent-15k-restore-20261020.json.

| Indicador | Resultado |
| --- | ---: |
| Contas / processos independentes | 3 / 3 |
| Vetores sintéticos (64 dimensões) | 15.000 |
| Mesmos rankings top-5 vs caminho original | 15/15 |
| Janelas de consultas sobrepostas | Sim |
| Resultados cruzados de contas | Nenhum |
| Revogação durante entrega | Bloqueada |
| Restauração do ledger anterior ao tombstone | Fonte continua bloqueada |
| Revogações locais não presentes na autoridade | 0 |
| Fallbacks por processo | 1 / 0 / 0 |
| p50 original por processo (ms) | 62,46 / 78,23 / 61,18 |
| p50 cache por processo (ms) | 26,67 / 27,51 / 26,89 |
| Amostras de RSS | 136 (intervalo alvo 50 ms) |
| RSS somado máximo amostrado | 1.447.604.224 bytes |
| RSS individual máximo amostrado | 482.705.408 / 482.689.024 / 482.394.112 bytes |
| Saídas dos 3 processos | 0 / 0 / 0 |
| Backup e ACL de cliente aprovados | NÃO |

O aviso Ledger changed foi esperado após a revogação na fronteira de entrega. O cache caiu com segurança no caminho original em um processo. O ensaio não mede o pico contínuo de memória, consumo total da máquina, throughput sob muitos clientes, latência do LLM nem SLO.

**Restauração:** somente o SQLite local temporário foi restaurado de uma cópia anterior. A autoridade externa temporária foi deixada intacta, e um serviço novo confirmou que a fonte revogada permaneceu inacessível nas duas buscas. Este cenário NÃO comprova independência do volume externo real nem política de backup Windows.

## Evidência — encoder real, CPU e offline

Relatório: .tmp/ml322/real-encoder-offline-20261020.json.

- Modelo: Qwen3-Embedding-0.6B instalado anteriormente, 1.024 dimensões reais.
- Duas contas sintéticas, 4/4 rankings idênticos entre serviço original e cache.
- Inicialização após imports: 1.568,40 ms. Codificação de duas consultas: 331,00 ms.
- RSS inicial do processo 462.630.912 bytes; após encoder 2.909.810.688 bytes. Inclui dependências e pesos.
- p50 original 1,32 ms; p50 cache 24,26 ms em corpus pequeno. Não existe vantagem garantida do cache em cargas pequenas.
- Uma tentativa anterior falhou com RuntimeError causado pelo bloqueio geral de sockets durante inicialização do PyTorch. O teste corrigido carrega com flags offline e local_files_only=True, depois bloqueia rede durante buscas. Passou sem downloads.
- O corpus usa vetores sintéticos aleatórios indexados, portanto a avaliação NÃO mede qualidade de recuperação ou fonte semântica correta.

## Regressões

Após implementar a restauração, regressões dirigidas de ML.3.19 até ML.3.22:
28 testes passaram, 1.442 warnings não auditados.
Comando: python -m pytest -q tests/test_ml322_concurrent_rag.py tests/test_ml321_integration_load.py tests/test_ml320_cache_cancellation.py tests/test_ml319_rollout_cache.py --disable-warnings --maxfail=1

Para reproduzir, sempre criar nomes JSON novos e usar --run:
python scripts/benchmark_ml322_concurrent_rag.py --run --accounts 3 --rows 5000 --queries 5 --output .tmp/ml322/novo-multiprocessos.json
python scripts/benchmark_ml322_real_encoder.py --run --output .tmp/ml322/novo-encoder-real.json

## Gates pendentes

1. Carga com leituras, escritas e alterações de ACL concorrentes em maior escala, múltiplos processos na MESMA conta, pressão RAM e limites por perfil.
2. Embeddings reais para os documentos, corpus autorizado com ground truth, Recall@k, Precision@k, custo fim-a-fim e qualidade de evidências; não prometer SLA com amostra pequena.
3. Operador precisa auditar permissões/ACLs do Windows, política de backups, independência de volume externo, reconciliação de revogações históricas, restauração da autoridade e recuperação de desastre na instalação real. Preflight read-only segue blocked_for_operator_review.
4. ML.0–ML.1 (CI, recursos), ML.2 (erros críticos e calibração), ML.4 (sombra sem efeito) e ML.8–ML.11 não homologados.

**Decisão:** manter o cache desligado e não ativar classificador ML.2 nem autorizar liberação empresarial.
