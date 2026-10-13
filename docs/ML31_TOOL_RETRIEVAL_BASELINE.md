# ML.3 — avaliação inicial da recuperação de ferramentas (13/10/2026)

**Estado: ML.3.1/ML.3.2 avaliadas em laboratório; rollout bloqueado.**

## Escopo e preservação

Primeiro pacote após ML.2: **instrumentar e medir**, sem alterar a seleção
operacional, as permissões ou a configuração normal. A branch de trabalho
é `agent/consolida-web-seguranca` (base inicial `0a7a06b`); a `main`, os
dados reais, conversas e alterações não commitadas de outras frentes
permanecem fora do escopo. ML.2 não é ativada automaticamente.

Artefatos novos:
- `scripts/benchmark_ml3_tools.py`: mede catálogo, consulta e ranking sob
  configuração e pasta temporárias; isola variáveis CELSIUS, bloqueia
  conexões de rede, não executa ferramentas nem lê registros privados;
  exige `--run` e não sobrescreve relatório existente.
- `tests/test_ml3_tool_benchmark.py`: contratos de métricas,
  denominadores vazios e impossibilidade de carregar encoder no fallback lexical.
- `.tmp/ml3-tools/`: relatórios JSON gerados fora do Git, com IDs, contagens,
  tempos e hashes; sem prompts ou dados privados.

## Conjunto e estratégias

Catálogo de **42 ferramentas** e **115 casos sintéticos públicos** de
`evals/cases.py`: A=50, B=10, C=8, D=8, E=15, F=10, G=8, H=6.

- **Lexical:** `evals.harness.select_lexical_only`, regra existente.
- **Denso:** `score_tools` + `top_tools`, encoder local e piso/k atuais.
- **Híbrido atual:** `ai.react._filtrar_ferramentas` com pontuações pré-calculadas
  (mesmo comportamento de política e filtragem, sem segunda codificação).
- **Híbrido reordenado diagnóstico:** os mesmos candidatos do híbrido,
  priorizando o ranking denso; **não integrado ao produto**.

Métricas por grupo: Hit@1/3/6, Precision@1/3/6, MRR@1/3/6,
precisão de todos os candidatos e média de candidatos. Como os rótulos
podem conter mais de uma ferramenta capaz, Hit@k significa **ao menos
uma capacidade válida** no conjunto de até k. Precision@k divide
acertos por k, inclusive com menos candidatos oferecidos; a precisão
global divide acertos pelo número de candidatos efetivamente oferecidos.
Essas medidas não são acurácia da execução, aprovação de acesso, nem
sucesso do LLM. Perguntas gerais sem ferramenta são reportadas separadamente.

Tempos são de seleção isolada, não incluem fila, UI ou resposta completa.
A métrica de consulta inclui filtros/encoding/comparação; custo de carga
do modelo, primeira preparação do catálogo e catálogo em RAM aquecido
são medidos separadamente. Diferentes execuções têm variação de carga
CPU e cache: comparar somente com mesma máquina/configuração, sem
concluir ganho de performance a partir de testes sob condições distintas.

## Baseline de referência anterior — ML.0 (não substitui a nova medição)

No relatório `docs/ML0_DIAGNOSTICO_DECISAO.md`, o híbrido oferecia ao
menos uma capacidade útil em **89 de 104 casos operacionais (85,58%)**,
com precisão dos candidatos oferecidos de **25,60%** e média de
**4,77 ferramentas por pedido**; o lexical acertava **52 de 104 (50%)**.
O problema de precisão justifica avaliar o ranking sem ativá-lo.

## Critérios antes de alterar produção

1. Uma avaliação real com encoder disponível; distinguir ausência de
   modelo de desempenho lexical. Não reportar latências inexistentes.
2. Recall e precisão por k e por grupo, com casos gerais/negativos; não
   otimizar somente o recall inflando a lista de ferramentas.
3. Segurança: nenhum acesso a fontes privadas, ferramentas extras
   executadas ou mudanças em políticas de consentimento.
4. Sem ganho comprovado de qualidade/custo, manter ranking atual;
   alterações, se aprovadas, terão testes de regressão e flags controladas.
5. ML.3.3 (documentos com distratores/fontes/páginas) e ML.3.4
   (reranker opcional) seguem pendentes. O PDF real adiado não entra
   no corpus sem autorização.

## Reprodução

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe -m pytest tests/test_ml3_tool_benchmark.py tests/test_tool_retrieval.py -q
.\.venv\Scripts\python.exe scripts/benchmark_ml3_tools.py --run --lexical-only --output .tmp/ml3-tools/lexical-repro.json
.\.venv\Scripts\python.exe scripts/benchmark_ml3_tools.py --run --output .tmp/ml3-tools/real-repro.json --catalog-cache .tmp/ml3-tools/catalog-cache-a
```

Não executar vários ensaios com o encoder ao mesmo tempo. O custo de
preparação frio requer CPU/RAM e pode levar minutos.

## Resultado do ensaio real — ML.3.1/ML.3.2

Relatório `.tmp/ml3-tools/real-baseline-20261013a.json`, estado
`measured` (115 casos; encoder Qwen3 Embedding 0.6B, CPU). Executado
em isolamento, sem chamadas de ferramentas, acesso a fontes privadas ou
alterações de produção. Não é SLA nem teste de conclusão do assistente.

| Medida | Lexical | Denso | Híbrido atual | Reordenado diagnóstico |
| --- | ---: | ---: | ---: | ---: |
| Hit@1 | 42,31% | 62,50% | 30,77% | 64,42% |
| Hit@3 | 48,08% | 87,50% | 57,69% | 85,58% |
| Hit@6 | 50,00% | 91,35% | 86,54% | 87,50% |
| Hit sem limite na lista oferecida | 50,00% | 91,35% | 87,50% | 87,50% |
| Precisão global dos candidatos | 57,80% | 21,33% | 25,10% | 25,10% |
| Média de candidatos por pedido operacional | 1,048 | 5,769 | 4,865 | 4,865 |
| Sem candidatos, dentre 104 casos rotulados | 39 | 4 | 4 | 4 |
| Falsos positivos em perguntas gerais rotuladas | 1 | 0 | 0 | 0 |

Nas 15 paráfrases da categoria E, Hit@3: lexical 26,67%,
denso 86,67%, híbrido atual 66,67% e reordenado 80,00%.
O reranking **não aumenta cobertura geral nem precisão total**: só
melhora as primeiras posições do conjunto já oferecido. Não aprovar
produção sem verificar regressões de política, domínios críticos,
ordem deliberada de regras e casos independentes.

**Custo medido (um processo, CPU e carga local desta rodada):**
- Carregar encoder: **8.960,309 ms**.
- Preparar os **42 vetores do catálogo**: **140.023,114 ms**
  (11 chamadas estáticas em lotes; mediana 12.294,121 ms por chamada).
- Catálogo reutilizado em RAM: **2,941 ms**. Isto **não** equivale
  a cache persistente entre processos, que requer medição separada.
- 115 consultas: **100 codificações reais** (as outras não passaram
  pelo gate operacional); seleção semântica p50 **852,290 ms** e
  p95 **1.044,664 ms**, já incluindo filtro e comparação.
- Política de seleção com escores pré-calculados: p50 **2,934 ms**,
  p95 **3,439 ms**; **não somar** esses números a outras fases como
  se fossem independentes da consulta completa.
- RSS observado do processo: início ~85 MiB, pico amostrado
  ~1.895 MiB, final ~1.750 MiB; memória da execução isolada,
  não do Celsius inteiro com LLM/voz.
- Cache persistente reconheceu identidade verificável do encoder.
  O catálogo tem **42 descrições e schemas**, sem texto semântico vazio
  ou duplicado, mas **nenhuma ferramenta apresenta campo explícito
  de versão**. A identidade persistente considera revisão/configuração
  do modelo e hash do texto que contém nome, descrição e schema,
  não um identificador formal de versão da ferramenta.

**Decisão:** manter implementação produtiva atual; **ML.3 não é
liberada** por esta medição. Próximo pacote: auditar contratos
de versão do registro e cache, testar cache persistente entre processos,
comparar k/piso e segurança do reranking em sombra, depois ampliar
o corpus documental sintético (ML.3.3) sem tocar no PDF real adiado.
ML.2 continua sem ativação automática.

## Continuação: cache persistente e seleção em sombra

**Cache interprocessos medido em execução real:** após a execução inicial
(`real-baseline-20261013a.json`: primeira preparação 140.023,114 ms),
um **processo novo** utilizou exatamente o mesmo cache sintético
(`catalog-reuse-process-b.json`): carregamento de encoder 8.819,514 ms,
preparação do catálogo em disco **47,059 ms**, reuso posterior na
mesma RAM 2,349 ms, **42/42 vetores**, zero chamadas de codificação
estática e zero consultas. Comparação do tempo de catálogo
140.023/47,059 ≈ **2.976x**; não equivale a acelerar toda a resposta.
Identidade verificável do encoder e hash de conteúdo do catálogo
coincidiram. A execução de sombra posterior confirmou também o mesmo
hash dos vetores (`b46bd565f2d1b7df6489704c7d50cd8850c390b886ab10f744b2bd7a893e44a9`).
O cache permanece **restrito a descrições públicas e estáticas**.

**Experimento em sombra** (`.tmp/ml3-tools/shadow-parameter-grid-20261013.json`):
115 casos sintéticos, 100 consultas com encoder real; cada pergunta
é codificada uma única vez e a mesma pontuação é reutilizada para
12 simulações de `top-k` 2/3/4/6 e limiar 0,38/0,50/0,60, sempre
através da filtragem real de candidatos, **sem executar ferramentas**.
Os ajustes são temporários, com restauração validada em teste.

| Política candidata | Hit@1 | Hit@3 | Hit (qualquer posição) | Precisão dos oferecidos | Média candidatos |
| --- | ---: | ---: | ---: | ---: | ---: |
| Atual: k=6, piso=0,38 | 30,77% | 57,69% | 87,50% | 25,10% | 4,865 |
| Sombra: k=3, piso=0,38 | 41,35% | 83,65% | 85,58% | 40,68% | 2,837 |
| Sombra: k=2, piso=0,38 | 48,08% | 78,85% | 80,77% | 48,26% | 2,212 |
| Sombra: k=3, piso=0,60 | 44,23% | 82,69% | 84,62% | 45,53% | 2,471 |
| Sombra: k=6, piso=0,60 | 39,42% | 73,08% | 86,54% | 33,42% | 3,567 |

Em `k=3, piso=0,38`, dois dos 104 pedidos rotulados deixam de
receber uma ferramenta capaz que estava presente com `k=6`.
Apesar do ganho de precisão, **não atende ao objetivo de Recall ≥90%**
e não deve ser ativado automaticamente. As 11 perguntas gerais
não tiveram ferramenta indevida no híbrido e nos candidatos de sombra
desta rodada. Reranking apenas da ordem do conjunto completo, medido
anteriormente, tem maior potencial sem perda de cobertura, mas
precisa de casos de segurança/contratos e teste independente.

A seleção em sombra não altera a configuração normal, a política de
autorização nem a ordem enviada ao LLM. **A ML.2 segue sem ativação
automática**. Os 115 casos repetem as famílias do Golden Set e
**não são conjunto independente de generalização**. Resultados
não são taxa de sucesso de tarefas, prova de segurança ou qualidade
de leitura privada. O custo por query segue na ordem de ~1 segundo
no CPU deste teste, mais eventual carga de encoder.

**Próximo pacote, antes de qualquer rollout:** ML.3.3 deve criar
corpus documental sintético independente com documentos longos,
distratores, revisões de fonte e avaliações Hit@k/MRR por passagem/página.
ML.3.4 só considera reranker opcional se ganho superar latência, RAM
e risco medidos. Segurança (dois usuários, revogação, modo, escrita
e idempotência) precisa de contratos/ponta a ponta separados.
O PDF real adiado permanece fora do experimento.

### Reprodução adicional

```powershell
cd E:\PythonProjectCELSIUS
.\.venv\Scripts\python.exe scripts/benchmark_ml3_tools.py --run --catalog-only --output .tmp/ml3-tools/catalog-reuse-outro-processo.json --catalog-cache .tmp/ml3-tools/catalog-cache-a
.\.venv\Scripts\python.exe scripts/benchmark_ml3_tools.py --run --output .tmp/ml3-tools/sweep-outro.json --catalog-cache .tmp/ml3-tools/catalog-cache-a
```

Não reutilizar nomes de relatórios existentes, nem comparar latências
sob cargas simultâneas como se representassem o mesmo ambiente.
