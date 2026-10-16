# E7.7 — recuperação semântica real, exclusivamente offline

Data: 13/10/2026. **Escopo: benchmark local e isolado, sem aceite global da E7.**

## Execução e segurança

`scripts/benchmark_e77_offline_rag.py` só executa modelos com
`--real-embedding`, limita o ensaio a 1–3 amostras por pergunta e
grava o relatório apenas em `.tmp`. Usa doze textos de ficção sobre
estoque, agenda, faturamento, privacidade, energia, acessibilidade,
backup, logística, pagamentos, ensino, suporte e treinamento, com
doze perguntas parafraseadas e fonte esperada explícita.

- Modelo de embeddings REAL: `Qwen/Qwen3-Embedding-0.6B`, disponível no cache local, executado em **CPU**. `local_files_only=True` pela fábrica de embeddings; além disso, as variáveis Hugging Face/Transformers ficam em modo offline e chamadas de rede via `socket.connect` são bloqueadas.
- Cross-encoder de produção `cross-encoder/ms-marco-MiniLM-L-6-v2`: **não disponível em cache**; reranking real não executado e nenhum download tentado.
- Pipeline RAG real: `RAGService`, banco vetorial SQLite, busca vetorial, BM25 e fusão híbrida. A camada de decisão foi desativada somente no benchmark; não houve alterações na configuração operacional.
- Não lê documentos/cadastros reais; não armazena textos, perguntas nem respostas nos relatórios. Banco descartável com limpeza em processo; RSS reporta **memória do processo todo**, não VRAM da AMD.

## Resultado com modelo real

Em cada modo, doze perguntas × três execuções = **36 consultas**.
`Hit@1`, `Hit@3` e `MRR@3` são medidos contra a fonte específica
predefinida, não contra palavras presentes na resposta.

| Métrica | Somente denso | Híbrido BM25 + denso |
| --- | ---: | ---: |
| Hit@1 | 100% | 91,67% |
| Hit@3 | 100% | 100% |
| MRR@3 | 1,0000 | 0,9583 |
| Latência p50 | 408,826 ms | 406,768 ms |
| Latência p95 | 499,269 ms | 496,297 ms |
| Consultas | 36 | 36 |

Tempo de indexação dos 12 trechos: **6.265,512 ms**. Em uma primeira
rodada com uma amostra por pergunta, a busca densa apresentou Hit@1
100% / p95 486,996 ms; a híbrida apresentou Hit@1 91,67% /
p95 528,250 ms. Pico RSS amostrado na segunda rodada:
aproximadamente **1.781 MiB**, incluindo bibliotecas e modelo.

**Achado:** adicionar BM25 não melhorou o primeiro resultado neste
corpus; em uma das doze perguntas a fonte correta caiu para a
segunda colocação. Isso não autoriza alterar pesos em produção sem
conjunto de avaliação mais amplo e diversificado.

**Limites:** são apenas 12 textos fictícios simples, um chunk por
texto e parafrases relativamente diretas. Não mede documentos
longos, múltiplas fontes, trechos adversariais, alucinação da
resposta final, carga com usuários reais, nem qualidade do
reranker indisponível. Não mede VRAM; pico registrado é RSS CPU.
**Não extrapolar 100% em Hit@3 para qualidade real do produto.**

## Evidências e próximos gates

- Relatórios locais não versionados:
  `.tmp/enterprise-plan/E77-offline-real-rag-one.json` e
  `.tmp/enterprise-plan/E77-offline-real-rag-3.json`.
- Testes novos: `tests/test_benchmark_e77_offline_rag.py` cobrem
  gabarito, extração estrita de fontes, cálculos, ausência de
  cache, comando opt-in e parâmetros inválidos. A regressão
  dirigida E7.6–E7.7 e RAG/embeddings foi aprovada.
- Antes de alegar aceitação da E7: construir corpus maior
  sintético/consentido com várias passagens e fontes, medir
  precisão, recall, erro de fonte e tempo por etapa; validar
  reranker verdadeiro somente quando estiver **disponível
  offline**; obter métrica AMD de VRAM confiável ou manter
  `null`; validar carga concorrente e aceitar o piloto real.

Reprodução opcional, exclusivamente local:

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe scripts\benchmark_e77_offline_rag.py --real-embedding --samples 3 --output .tmp\enterprise-plan\E77-offline-real-rag-3.json
```

Não é necessário nem autorizado alterar o banco operacional ou
fazer downloads.
