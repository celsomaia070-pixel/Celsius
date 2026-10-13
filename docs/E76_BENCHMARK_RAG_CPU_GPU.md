# Celsius — E7.6: benchmark local de RAG e inferência CPU/GPU

**Data:** 12/10/2026 (America/Sao_Paulo). **Status:** baseline exploratória concluída; qualidade semântica real, telemetria VRAM e homologação E7 global ainda pendentes.

## Escopo e proteção de dados

O pacote inclui dois medidores **separados** e 18 testes novos:

- `scripts/benchmark_e76_rag.py` — roda o `ai.rag.RAGService` real com `LocalVectorCollection` SQLite, chunking, BM25, fusão híbrida e reordenação, **substituindo somente os modelos de embeddings e cross-encoder** por vetores/reordenação sintéticos determinísticos. Sem documentos do usuário e sem modelos de rede. Usa apenas diretórios temporários descartáveis em `.tmp`; os relatórios contêm contagens e tempos, não trechos ou consultas.
- `scripts/benchmark_e76_inference.py` — por padrão **não carrega modelo**. Exige `--real-model --mode cpu|gpu`, verifica que o GGUF local existe, aceita apenas 1–3 amostras, até 64 tokens gerados e 4.096 tokens de contexto; cada modo é executado em processo separado. Usa pergunta sintética fixa, sem agentes, ferramentas, Internet, arquivos do usuário ou gravação da resposta.
- `tests/test_benchmark_e76_rag_inference.py` — valida limites de CLI, segurança de paths, existência de opt-in real, embeddings sintéticos determinísticos, fontes esperadas e não carregamento dos provedores reais no teste normal.

**Hardware de medição:** CPU 6 núcleos / 12 threads, aproximadamente 32 GiB RAM; placa AMD Radeon RX 7600, 8 GiB VRAM informados pela detecção de dispositivo, API Vulkan. O `llama.cpp` informou `llama_supports_gpu_offload=True`. Modelo local configurado `qwen3-8b-q4km` com ~4.795 MiB em disco. Em CPU foram solicitadas 0 camadas de GPU; em Vulkan, `n_gpu_layers=-1`, sem fallback. O backend não fornece neste ensaio contagem verificável de camadas offloaded nem pico de VRAM por processo; portanto **não são reportados valores inventados de VRAM utilizada**.

## RAG sintético — latência e consistência de recuperação

Cada corpus contém um trecho por documento com marcador único. Para seis consultas por corpus, cinco repetições e cada um dos três modos foram executadas 30 consultas. A métrica `source_recall_at_3` só verifica que a fonte de marcador conhecido apareceu entre os três resultados; **não é acurácia ou relevância semântica do embedding real**.

| Corpus | Indexação local | Vetorial p95 | Híbrido BM25 p95 | Híbrido + rerank simulado p95 | Recall proxy @3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 32 trechos | 158,708 ms | 2,167 ms | 2,220 ms | 2,312 ms | 100% |
| 128 trechos | 557,838 ms | 3,100 ms | 3,484 ms | 2,984 ms | 100% |
| 512 trechos | 2.559,036 ms | 8,776 ms | 8,999 ms | 10,360 ms | 100% |

Snapshots RSS do processo após cada execução: aproximadamente **554 MiB (32)**, **635 MiB (128)** e **932 MiB (512)**. Incluem Python, NumPy, PyTorch/transformers importados, SQLite, índices e demais bibliotecas: **não isolam a memória do RAG nem representam pico de VRAM**. SQLite vetorial ~2,38 MB no corpus de 512. Cache aquecido e amostras pequenas: sem SLA.

## Inferência real: CPU versus GPU Vulkan

Execução sequencial de dois processos separados, mesmo GGUF, prompt sintético, `n_ctx=2048`, `n_batch=128`, `n_threads=6`, `max_tokens=32`, seed 42 e temperatura 0. A primeira rodada de **2 amostras** resultou em p95 total **3.231,551 ms CPU** e **1.401,866 ms GPU**; cold load **4.390,407 ms CPU** / **7.240,919 ms GPU**.

Rodada subsequente de **3 amostras por modo**:

| Métrica | CPU (0 camadas de GPU) | GPU (Vulkan solicitado) |
| --- | ---: | ---: |
| Cold load | 9.120,472 ms | 8.625,391 ms |
| Resposta total p95 | 3.695,351 ms | 565,298 ms |
| Primeiro conteúdo p95 | 2.703,659 ms | 163,270 ms |
| Velocidade nativa média de geração | **5,94 tokens/s** | **46,76 tokens/s** |
| Pico RSS amostrado do processo | ~5.085 MiB | ~5.184 MiB |
| Pico VRAM da GPU | Não disponível | Não disponível |
| Tokens efetivamente gerados nas três chamadas | 6 / 7 / 7 | 18 / 19 / 19 |

**Interpretação:** a taxa nativa de geração foi aproximadamente **7,9× maior** com o pedido de offload Vulkan nesta execução, mas as respostas produziram **números diferentes de tokens**. Consequentemente, p95 total e tempo até o primeiro conteúdo **não são comparações de saídas equivalentes**, e o tempo de carregamento varia entre rodadas conforme o cache. O valor `configured_gpu_layers=-1` comprova o pedido de offload com backend suportado e sem fallback identificado, **não comprova a quantidade de camadas ou a ocupação real de VRAM**. Nenhum conteúdo textual da resposta foi gravado ou avaliado; **qualidade do modelo não foi medida**.

Os resultados não demonstram desempenho de consultas longas, modelo multimodal, RAG com embedding real ou multiusuário. O RSS amostrado é memória do processo inteiro, não RAM exclusiva do GGUF.

## Como reproduzir com segurança

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe scripts\benchmark_e76_rag.py --rows 128 --samples 5
# Opcional: somente com o modelo GGUF já instalado, sem downloads.
# Executar modos sequencialmente, não em paralelo:
.\.venv\Scripts\python.exe scripts\benchmark_e76_inference.py --real-model --mode gpu --samples 3 --context 2048 --max-tokens 32 --output .tmp\enterprise-plan\E76-inference-gpu-3.json
.\.venv\Scripts\python.exe scripts\benchmark_e76_inference.py --real-model --mode cpu --samples 3 --context 2048 --max-tokens 32 --output .tmp\enterprise-plan\E76-inference-cpu-3.json
```

Relatórios locais NÃO versionados: `.tmp/enterprise-plan/E76-rag-{32,128,512}.json`, `E76-inference-{cpu,gpu}.json` e `E76-inference-{cpu,gpu}-3.json`. Logs locais de modelo contêm apenas informações nativas de startup; nunca enviar esses logs junto com código/dados de clientes. Para qualidade real, usar corpus consentido ou totalmente sintético com gabarito auditável, mantendo `local_files_only=True`.

## Testes e próximos gates

**194/194 testes Python dirigidos aprovados**, incluindo RAG, híbrido, embedding, roteamento, hardware, saúde de modelo e novos testes E7.6; **47/47 testes JavaScript** aprovados. Ruff lint/formato aprovados. A suíte Python completa não foi reexecutada neste pacote porque nenhum módulo operacional foi modificado: somente scripts, testes e documentação. Os avisos de bibliotecas seguem pendentes de triagem.

**E7.7 sugerida:** gabarito de recuperação *real* com modelo de embedding/reranker carregado **estritamente offline** (somente se disponível no cache) e checagem de fontes, latência e memória; instrumentação confiável de VRAM Vulkan/AMD ou registro explícito de ausência; maior número de amostras e comparação de inferência em saídas de tamanho controlado. E7 global também depende de aceite operacional. Os gates E7.4/E7.5 de migração de índices reais, WhatsApp E6 e o PDF E5 adiado permanecem inalterados.
