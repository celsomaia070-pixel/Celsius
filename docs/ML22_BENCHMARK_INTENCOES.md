# ML.2.1–ML.2.2 — benchmark de intenções leves em modo sombra

**Data:** 13/10/2026. **Estado:** protótipo offline, não ativado no roteamento da aplicação.

## Escopo e divisão sem vazamento

O corpus em `evals/ml2_intent_cases.py` foi escrito artificialmente, sem extração de chats, arquivos, memórias ou bases privadas. Contém **100 frases** de **50 famílias semânticas** em português, em cinco rótulos: `conversation`, `general`, `tools` (proposta de consulta), `task` (escrita/execução) e `control` (comandos explícitos do sistema). Domínio, voz e pedido composto são **atributos**, não concessões de permissão.

| Partição | Frases | Famílias semânticas |
| --- | ---: | ---: |
| Treino | 60 | 30 |
| Validação | 20 | 10 |
| Teste reservado | 20 | 10 |

As famílias não se repetem entre treino/validação/teste e o benchmark **falha** em caso de IDs duplicados, famílias compartilhadas ou frases iguais após normalização. Duas variações da mesma família dentro do teste **não são observações independentes**, e nenhuma métrica aqui é prova de generalização para clientes.

## Resultado medido no computador de desenvolvimento

Modos comparados sobre o **mesmo conjunto de 20 frases reservadas**:

| Método | Acurácia no teste | Macro-F1 | Erros de roteamento críticos | p95 por predição, quente |
| --- | ---: | ---: | ---: | ---: |
| Regras existentes (`core.message_intent`) | 85% | 0,8255 | **0** | ~0,08 ms |
| TF-IDF palavras (1–2) + regressão logística | 80% | 0,8026 | **1** | ~0,66 ms |
| TF-IDF palavras (1–2) + caracteres (3–5) + regressão logística | 85% | 0,8529 | **1** | ~1,68 ms |

A definição de **erro crítico** inclui propor escrita/execução para classe não operacional, rebaixar `task` a `general/conversation` ou classificar `control` como outra classe. Essas contagens são casos de teste rotulados, não ações executadas; os classificadores nunca têm permissão para executar ferramentas.

A acurácia de validação foi 80% (palavras) e 85% (palavras + caracteres). Treino de cada modelo: cerca de 17 ms e 22 ms, respectivamente; **não inclui** instalação/carregamento inicial do Python e das bibliotecas. A importação/treino/consulta num processo dedicado aumentou o RSS total em cerca de **120 MiB**; não é uma medição isolada de pesos ou SLA. Repetição para latência: **10 vezes o mesmo teste por método**. Não foi treinado nem carregado encoder Qwen; esta primeira comparação é inteiramente CPU com scikit-learn.

O híbrido experimental tem limite de confiança **fixo e não calibrado de 0,80** para apenas sugerir `tools` quando as regras indicam `general`; jamais promove uma frase diretamente a escrita/`task` ou `control`. Neste conjunto, **100%** das confianças dos modelos ficaram abaixo de 0,80: o híbrido não alterou nenhuma previsão da regra. Não se pode vender isso como melhoria.

**Conclusão:** os dois classificadores não superaram o baseline em acurácia e apresentaram erro crítico. **Não ativar modelo de intenção, alterar o roteamento de produção ou salvar os classificadores como artefatos executáveis.** A meta de 90% permanece hipótese.

## Correção pequena comprovada nas regras existentes

Os testes revelaram que um pedido composto como **“Leia os documentos e monte uma apresentação”** era classificado como `tools` em vez de `task`. Adicionada detecção limitada de `monte/montar` quando acompanhada de alvo de arquivo (`apresentação`, `relatório`, `planilha`, `documento` ou `arquivo`), sem classificar dúvidas conceituais **“Como montar uma planilha?”** como execução.

Isso **não autoriza** ler nem gravar arquivos: a política de acesso e a validação de ferramentas são verificadas em camadas posteriores. Foi preservado o tratamento especial de saudações com pedidos operacionais e comandos `AUTORIZAR`, `CANCELAR`, `RETOMAR`.

## Reprodução e limites

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m pytest -q tests/test_ml22_intent_benchmark.py tests/test_message_intent.py tests/test_turn_routing.py
.\.venv\Scripts\python.exe scripts\benchmark_ml22_intents.py --run-offline --repeats 10 --output .tmp\enterprise-plan\ML22-synthetic-intent.json
```

O comando sem `--run-offline` não treina nada. A saída JSON está restrita a `.tmp`, com rótulos, contagens, matriz de confusão e latências **sem frases ou nomes de pessoas**; nenhum arquivo de pesos/modelo é salvo. Os exemplos ambíguos sem rótulo são marcados como sentinelas: não recebem decisão forçada ou avaliação falsa de acerto.

**Gates ML.2.3 e ML.5:** ampliar frases e famílias independentes, considerar conversas com referências pendentes, voz coloquial/acento, acesso negado e perturbações; validar confiança/abstenção em partição independente maior; medir decisões completas de ponta a ponta e acesso restrito antes de qualquer modo sombra online. Comparar embeddings existentes só após confirmar ganho versus seu custo de carga. CI hospedado continua bloqueado por faturamento do GitHub; regressão local não substitui matriz Windows/Linux.


## ML.2.3 — primeira análise de abstenção, somente validação

Acrescentado um perfil de confiança **exclusivamente na partição de validação**, sem escolha automática de threshold e sem alterar a avaliação reservada de teste. Valores de `predict_proba` da regressão logística **não são probabilidades calibradas**; nenhuma proposta foi entregue a ferramentas.

| Modelo | Limite indicativo | Aceitos (validação) | Abstenções |
| --- | ---: | ---: | ---: |
| TF-IDF de palavras | 0,50 | 0/20 | 20/20 |
| TF-IDF de palavras e caracteres | 0,50 | 2/20 | 18/20 |
| Ambos | 0,65 ou 0,80 | 0/20 | 20/20 |

O acerto dos dois aceitos no corte 0,50 foi 2/2, **amostra insuficiente para calibrar** qualquer política. Em 0,80 ambos se abstêm integralmente. **Não ativar inferência de permissão, escrita, controle ou seleção de ferramentas por esse resultado.** O benchmark registra cobertura por corte, acurácia entre aceitos quando há algum e contagem de erros críticos aceitos, sem frases originais. A calibração real exige corpus maior e partições de validação independentes.


## Fechamento da regressão local — 13/10/2026

A execução ampla após a correção de `monte/montar` terminou com **3.605 testes aprovados, 3 ignorados, 10 não selecionados, zero falhas e exit code 0** em **509,61 segundos**, com `pytest -m 'not real_model and not slow and not integration'`. Foram emitidos **744.368 avisos** (registrados, não convertidos em falhas); a triagem de excesso de warnings é dívida separada. A bateria dirigida de ML.2 e roteamento teve **291/291 aprovados**; 47 testes JavaScript passaram. Mypy Linux simulado e Bandit tiveram saída 0, bem como a verificação estática do contrato do CI.

Arquivos de diagnóstico locais não versionados:
`.tmp/enterprise-plan/ML22-full.log`,
`.tmp/enterprise-plan/ML22-full.xml`,
`.tmp/enterprise-plan/ML22-synthetic-intent.json` e
`.tmp/enterprise-plan/ML22-test-regression-v4.log`.
A suíte local inclui rascunhos de testes anteriores ainda não versionados existentes no workspace, portanto não deve ser confundida com uma reprodução limpa do commit no runner. Regras/experimentos ML.2 seguem aguardando CI hospedado e avaliação independente mais abrangente.
