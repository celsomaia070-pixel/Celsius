# ML.2.3 — corpus adversarial, abstenção e encoder real (offline)

**Execução:** 13/10/2026. **Status:** comparação offline concluída; **não aprovado para ativação de classificador de intenção no Celsius**.

## Corpus separado e objetivos

Adicionado `evals/ml23_stress_cases.py` com **60 frases fictícias rotuladas** (12 por classe), incluindo abreviações, negações, instruções conceituais, consultas locais, criação de artefatos, voz, comandos compostos e controle. Há **12 referências ambíguas sem rótulo**: são sentinelas que pedem esclarecimento; não são tratadas como erro/acerto forçado.

Os 60 casos foram mantidos fora de treino, validação e teste anterior, sem frases normalizadas duplicadas. **Essa separação de texto não prova independência de famílias semânticas**; podem existir temas e estruturas próximos entre conjuntos. Na comparação, os modelos continuaram treinando **somente com as 60 frases** da partição original; validação 20, teste reservado 20 e stress 60 foram consultados depois, sem atualizar pesos. Fonte dos dados: redação sintética manual, não logs, chats, clientes ou documentos do usuário.

## Comparação com o mesmo treino e o mesmo conjunto adversarial

| Método | Teste original (20) | Stress (60) | Macro-F1 stress | Erros críticos stress |
| --- | ---: | ---: | ---: | ---: |
| `core.message_intent` (regras) | 85% | 65,0% | 0,5981 | **3** |
| TF-IDF palavras + regressão logística | 80% | 78,3% | 0,7704 | 8 |
| TF-IDF palavras e caracteres + regressão logística | 85% | 83,3% | 0,8265 | 5 |
| **Qwen3-Embedding-0.6B local + regressão logística** | **90%** | **86,7%** | **0,8648** | **4** |

O encoder real alcançou **90% na validação (20)**, **90% no teste original (20)** e **86,7% no stress (60)**; ainda apresentou **1 erro crítico no teste original e 4 no stress**. Assim, a meta indicativa de 90% no conjunto de 20 exemplos **não é um gate de segurança aprovado**. Os demais classificadores também têm erros críticos.

A matriz de confusão por classe e os resultados por desafio (sem texto) estão nos relatórios locais, não commitados, sob `.tmp/enterprise-plan`. O principal sinal de risco é o tratamento de **negações e pedidos conceituais**: classificar `não cadastre, apenas explique` como escrita/executor seria inaceitável. O baseline também apresenta problemas de cobertura coloquial/social (12/12 falas da classe de conversa foram classificadas como perguntas gerais nesse stress), mas isso não equivale a executar algo indevido.

## Latência, recursos e autenticidade da medição

- **CPU somente**, backend `sentence-transformers` já instalado; modelo público resolvido `Qwen/Qwen3-Embedding-0.6B`; **pesos pré-cached e `local_files_only=True`**. Sem downloads; `HF_HUB_OFFLINE=1`, `TRANSFORMERS_OFFLINE=1`, `HF_DATASETS_OFFLINE=1`. Máximo de 4 threads PyTorch, `max_seq_length` limitado a 128 tokens **apenas neste processo de benchmark**, sem mudar a configuração do Celsius.
- Vetores reais de **1024 dimensões**, mantidos em RAM. Codificação de treino+validação+teste (100 frases): **37.137,33 ms**; codificação do stress (60): **26.847,92 ms**; custo médio amortizado por frase nos lotes **399,91 ms**. Essa média de lote **não** é latência de um pedido isolado, p95 da aplicação ou tempo de resposta do LLM.
- O construtor do encoder medido após importações demorou **1.264,82 ms**; execução isolada total observada aproximadamente **75,77 s**, incluindo inicialização Python, bibliotecas, embeddings e classificador. Não chamar o construtor isolado de custo frio total.
- Treinamento da regressão logística sobre embeddings: **44,49 ms**, excluindo carregamento, importações e codificação. Aumento de **~1.250,6 MiB no RSS do processo**, que inclui dependências e modelo; não representa memória do modelo isolada nem VRAM.
- Perfil de abstenção na validação: com cortes **0,50 / 0,65 / 0,80** o modelo denso aceitou **0/20** em todos; valores de `predict_proba` não foram calibrados. Nenhuma alegação de probabilidade verdadeira ou seleção segura.
- Revisão/licença do snapshot específico e integridade criptográfica dos pesos **não foram certificadas** por este teste. O experimento não emitiu pesos, prompts, documentos nem nomes de usuários.

## Mudanças implementadas

- `evals/ml23_stress_cases.py`: corpus independente, atributos de desafio e sentinelas sem rótulo.
- `scripts/benchmark_ml22_intents.py`: avaliação stress somente leitura, matrizes de confusão, métricas e cortes de confiança sem texto.
- `scripts/benchmark_ml23_encoder.py`: execução explicitamente habilitada por `--offline-local-encoder`, só cache local e CPU; falha de cache/RAM insuficiente vira `skipped`, sem baixar nem escrever modelos. Só cria JSON agregado dentro de `.tmp`.
- `tests/test_ml22_intent_benchmark.py` e `tests/test_ml23_encoder.py`: isolamento, ausência de vazamento no relatório, não ativação por padrão, não descarga de dados externos, limite de RAM, cenários sintéticos com encoder falso e rejeição de paths inseguros.

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m pytest -q tests/test_ml22_intent_benchmark.py tests/test_ml23_encoder.py
.\.venv\Scripts\python.exe scripts\benchmark_ml22_intents.py --run-offline --repeats 6 --output .tmp\enterprise-plan\ML23-stress.json
# Opcional, pesado, somente com modelo já disponível:
.\.venv\Scripts\python.exe scripts\benchmark_ml23_encoder.py --offline-local-encoder --output .tmp\enterprise-plan\ML23-local-embedding-intent.json
```

**Decisão:** **não substituir as regras por um classificador ML, não ativar fallback por probabilidade, não gerar aprovação/acesso por predição e não salvar pesos treinados.** Priorizar mais dados independentes (separação por usuário/template), regras de negação/abstenção comprovadas antes de qualquer efeito, desempenho por hardware e avaliação de conversas com contexto. A integração online ML.4 continua bloqueada. O CI hospedado já estava bloqueado externamente por cobrança/limite GitHub Actions; testes locais não substituem a matriz Windows/Linux.
