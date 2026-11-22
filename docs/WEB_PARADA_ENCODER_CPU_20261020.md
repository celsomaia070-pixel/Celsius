# Parada cooperativa dentro do encoder em CPU — P0.W15

W14 separou o pedido de interrupção da parada efetiva, mas um lote nativo do encoder ainda segurava o worker por aproximadamente 32 segundos. W15 acrescenta verificações entre chamadas de módulos PyTorch em CPU, dentro do bloqueio já usado pelos helpers de embeddings. Não altera pesos, textos, tamanho de lote, prompts, normalização ou vetores.

Estado: **incorporada e aprovada nos ensaios direcionados finais**. A regressão geral posterior abortou no processamento nativo de eventos Qt, no mesmo ponto já registrado em W14; não foi aprovada. O histórico W14 fica separado e não deve ser regenerado a partir dos arquivos posteriores. Ensaios iniciados em 20/10 e repetição final concluída em 21/10, horário de São Paulo.

## Medições

Chrome real, web local, PDF fictício de duas páginas/oito trechos, Qwen3-Embedding-0.6B CPU/quatro threads. O marcador de observação foi instalado somente durante o ensaio e sinalizou **depois de concluir a primeira camada do encoder**; retirou-se antes de solicitar a interrupção. Não é apenas uma parada antes de iniciar o cálculo.

| Medição desde o clique | Antes | Candidata | Versão incorporada |
| --- | ---: | ---: | ---: |
| Pedido observado | 66,378 ms | 64,347 ms | 52,788 ms |
| Parada terminal observada | 33.277,108 ms | 246,374 ms | 232,832 ms |
| Saúde HTTP independente durante parada | 16,435 ms | 15,980 ms | 14,992 ms |

Os três ensaios passaram **12/12 verificações**, não persistiram vetores interrompidos, preservaram o hash do original e concluíram a reindexação posterior com oito trechos e prova da fonte. Sem reload, erros JavaScript, GGUF ou aplicação Qt. As execuções compartilharam a máquina; seus tempos de reindexação não fundamentam uma comparação de throughput.

Comparação matemática separada: quatro descrições fictícias e uma consulta, com e sem controle vinculado. **6/6 verificações**, diferença absoluta máxima **0,0** tanto nos vetores de índice quanto no vetor de consulta; ordenação preservada. Foram observados 429 checkpoints nas chamadas controladas e nenhum remanescente após o cálculo. Os tempos de uma única repetição não certificam custo de desempenho ou qualidade em outro corpus.

## Limites e isolamento

O mecanismo só é instalado quando há controle de operação vinculado, o modelo é PyTorch em CPU e o caminho permite execução normal de módulos. Os wrappers de compilação/offload reconhecidos, ScriptModule, tracing ativo e hooks preexistentes conservam a interrupção entre lotes. Os testes não certificam todas as formas possíveis de compilação ou módulos de terceiros. Outros dispositivos conservam o comportamento anterior; não houve validação em GPU.

Cada checkpoint consulta o contexto da thread que está executando, sem capturar o sinal ou a identidade de outro usuário. Os handles temporários são retirados inclusive após cancelamento e erro. Testes exercitam duas chamadas concorrentes no mesmo modelo, recuperação depois da parada, hooks externos e caminhos opacos. Não há encerramento forçado de thread nem interrupção no meio de uma operação nativa: um operador, tokenizer ou carregamento ainda pode demorar a devolver o controle. Não existe garantia universal de 250 ms.

A fronteira W14 continua impedindo interrupção depois de começar a persistência. Não muda permissões, prova da origem, flags experimentais ou configurações dos modelos.

## Evidências e reprodução

Evidências sintéticas em `output/platform_web_encoder_stop_20261020`: baseline de nove testes novos (**dois falham/sete passam**); candidata final e versão incorporada com **310 aprovados cada**, incluindo nove casos de checkpoints e os controles anteriores de web, documentos, origem, permissões e execução offline. Mypy final zero erros em 175 arquivos; Ruff e formatação aprovados. A equivalência final repetiu **6/6** e diferença máxima **0,0**. [Resultados e hashes](../output/platform_web_encoder_stop_20261020/P0.W15_results.json). O log geral que abortou fica em `output/platform_web_post_encoder_stop_20261021`; a última aprovação geral em processo único é W14, com 4.228 aprovados e cobertura de 78,65%. O incremento seguinte W16 valida o escopo em partições separadas e conferidas, mantendo essa ocorrência explícita. Logs de ensaios iniciais continuam preservados.

Ensaios opt-in; cada comando exige uma pasta nova. O encoder deve estar instalado localmente:

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_encoder_midforward_cancel.py --run --real-encoder --output-dir output/reensaio_parada_cpu_novo
.\.venv\Scripts\python.exe scripts/benchmark_encoder_forward_control.py --run --output-dir output/reensaio_equivalencia_cpu_novo
```

O primeiro observa o encoder Qwen3 depois da primeira camada; não é um harness genérico para outras arquiteturas. O segundo compara descrições e consulta, verificando ativação e remoção dos checkpoints. Sem os argumentos explícitos não se inicia o ensaio.

A falha nativa de Qt observada na suíte geral W14 é uma ocorrência separada: a execução ordenada de testes de UI e reinício reproduziu a violação de acesso. Não se declara aprovação geral enquanto não houver resultado completo. A reprodução menor está registrada em `output/platform_web_document_active_cancel_20261020/qt_ordered.log`.

## Reversão

O incremento de produção limita-se a `core/embeddings.py` e `core/operation_control.py`. Os snapshots anteriores em `output/platform_web_encoder_stop_20261020` preservam W14. A reversão deve retirar apenas W15 e acompanhar seus testes; não restaurar arquivos integrais nem apagar alterações anteriores. `git apply --reverse --check output/platform_web_encoder_stop_20261020/P0.W15.patch` foi aprovado sem aplicar a reversão.
