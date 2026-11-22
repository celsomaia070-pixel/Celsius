# Custo de perguntas compostas — opções para decisão

Registrado em 30/10/2026 como apoio à decisão de produto e revisão. Não altera
código, configuração, orçamento, corpus ou método. A evidência disponível é de
corpora já observados, execuções únicas, carga não controlada e sondas locais; não
é SLA, aceite, homologação ou validação independente. O holdout frota v1c não foi
executado e não deve ser usado para escolher a opção.

## Pergunta

Como tratar o custo de perguntas compostas no fluxo documental experimental sem
violar o orçamento aprovado de 2.000 ms por resposta e 100 ms por verificação,
sem degradar o fallback CPU, a responsividade da interface ou a qualidade, e sem
adaptar o método ao corpus já observado?

O orçamento aprovado vale para `cli_offline`/V1. Ele não é um SLA do chat e não
foi validado em conjunto independente.

## Evidência disponível

### Custo por threads no corpus guiado observado

| Threads | Casos acima de 2.000 ms | Máximo observado | Mediana da resposta |
| ---: | ---: | ---: | ---: |
| 2 (padrão) | 3 | 4.026,54 ms | não registrada |
| 4 | 2 | 2.543,62 ms | não registrada |
| 8 | 0 em três execuções | 1.690,28 / 1.794,21 / 1.663,18 ms | 711,16 / 825,37 / 705,43 ms |

Com 8 threads, a mediana de codificação foi 368,83 / 399,28 / 361,60 ms. Uma
execução amostrou RSS de pico de 1,70 GiB, 96,83 s de CPU e 14,67 s de duração.
A amostra é pequena e a carga da máquina não foi controlada.

### Custo no corpus composto de desenvolvimento

| Threads | Mediana de codificação | Mediana da busca composta | Maior resposta |
| ---: | ---: | ---: | ---: |
| 4 | 332,08 ms | 1.217,26 ms | 1.310,14 ms |
| 2 | 667,31 ms | 2.117,35 ms | 2.388,61 ms |
| 4 | 435,87 ms | 1.533,10 ms | 1.667,91 ms |
| 2 | 775,83 ms | 2.058,79 ms | 2.275,25 ms |

As decisões e a ordem dos documentos coincidiram nos sete casos; quatro
respondíveis foram cobertos e três negativos abstidos, sem fonte estrangeira,
citação inválida ou falha de auditoria. Os ensaios com quatro threads ficaram
abaixo do orçamento; os com dois o ultrapassaram.

### Custo no holdout frota v1c observado (03/11/2026)

Duas subconsultas, 2 threads, uma execução: os 12 casos de subconsulta única
ficaram dentro de 2.000 ms (mediana de recuperação 1.378,23 ms) e os 2 casos
compostos ficaram acima (2.937,44 e 2.183 ms; mediana de recuperação por caso
composto 2.510,17 ms). A mediana de verificação foi 25,24 ms. É a confirmação
direta do padrão que sustenta a opção A: o excedente está concentrado em
compostos, não em regressão geral de recuperação. Recibo
`.tmp/ml329/flow-answer-frota-v1c-20261103.json`, com
`budget_by_question_class`; execução única e carga não controlada.

### Responsividade e concorrência

- Interface offscreen: timer de 16 ms manteve mediana de 15,99–16,00 ms e máximo
  de 22,59 ms, sem intervalos acima de 50, 100 ou 200 ms até 8 threads. A
  codificação de 10 consultas caiu de 10.371,01 ms (2 threads) para 5.435,96 ms
  (4 threads) e 4.105,01 ms (8 threads). Não houve widgets, pintura, entrada de
  usuário, LLM, GPU ou documentos; o jitter inclui SO e GIL.
- LLM na GPU com encoder em 8 threads: vazão de 38,71 para 38,18 tokens/s (razão
  0,9863; ~1,4% menor); avaliador com mediana de 708,99 ms e máximo de 1.708,10
  ms, dentro do orçamento; qualidade 5/5, 4/4, zero citação inválida, fonte
  estrangeira ou falha de auditoria.
- LLM na CPU com encoder em 8 threads: vazão de 5,68 para 4,88 tokens/s (razão
  0,8592; ~14,1% menor); avaliador com mediana de 1.181,93 ms e máximo de
  2.738,92 ms; dois casos acima do orçamento.
- LLM na CPU com encoder em 6 threads: vazão de 5,14 tokens/s (razão 0,9049);
  avaliador com mediana de 1.240,97 ms e máximo de 3.095,14 ms; dois casos acima
  do orçamento. Reduzir de 8 para 6 não resolveu o fallback CPU.
- VRAM do LLM na GPU: 5.444,16 MiB dedicados, 866,84 MiB compartilhados e
  6.311,0 MiB simultâneos; o adaptador dedicado subiu 5.458,89 MiB; RSS de
  5.927,75 MiB; modelo de 5,24 GiB. A VRAM foi medida em probe separado, não no
  fluxo completo, e a colocação efetiva das camadas não foi verificada.

### Codificação em lote e decomposição

O lote de até quatro subconsultas não trouxe ganho consistente no corpus composto
de desenvolvimento:

| Caso dev | Em lote | Individual |
| --- | ---: | ---: |
| dev-cal-02 | 2.807,97 ms | 2.397,28 ms |
| dev-test-02 | 2.637,53 ms | 2.389,20 ms |
| dev-test-04 (abstenção) | 1.940,80 ms | 1.977,56 ms |

Ambas as configurações excederam 2.000 ms em dois casos. A decomposição
experimental de perguntas preposicionadas cobriu 2/2 fontes, mas levou 2.163,62
ms. A medição v2 no corpus de desenvolvimento teve medianas de 747,61 ms de
codificação, 916,27 ms de busca densa e 133,47 ms de resolução de fonte, com
máximo de 2.417,09 ms.

## Leitura

1. O padrão de 2 threads não atende ao orçamento para compostos nos corpora
   observados. Quatro threads melhoram, mas ainda estouraram em casos observados.
2. A única configuração de threads que passou no orçamento nos ensaios
   observados foi 8 threads. Com o LLM na GPU, ela também passou na sonda de
   concorrência; no fallback CPU, 6 e 8 threads estouraram o orçamento.
3. `torch.set_num_threads` é global ao processo. Ativá-lo no produto pode
   competir com o LLM, a interface e outras tarefas; não há ensaio representativo
   de chat, pintura, entrada do usuário e VRAM no fluxo completo.
4. O lote de codificação não deve ser promovido ao produto com esta evidência.
5. A qualidade se manteve nas sondas, mas a amostra é pequena, os corpora são
   observados e não há revisão independente. Isso reduz o risco de regressão
   grosseira, não o elimina.

## Opções

### A. Manter 2 threads e aceitar exceções de orçamento para compostos

- Prós: nenhuma mudança de produto; preserva fallback CPU, previsibilidade e
  responsividade; menor risco.
- Contras: não cumpre o orçamento de 2.000 ms em casos compostos; a experiência
  pode ficar mais lenta.
- Requisitos: registrar a exceção no protocolo e no recibo; não chamar de SLA;
  reportar compostos separadamente.

### B. Usar 8 threads somente quando o LLM estiver na GPU

- Prós: passou no orçamento e preservou a vazão do LLM na GPU nas sondas.
- Contras: configuração global; exige detecção confiável de GPU/offload e
  fallback para 2 threads; o fallback CPU continua falhando; falta ensaio real de
  chat/pintura/VRAM; risco de regressão e de competição com outras tarefas.
- Requisitos: detecção de cenário, limite por cenário, testes de fallback,
  medição de VRAM no fluxo completo e revisão de produto. Não ativar agora.

### C. Serializar ou limitar o fluxo documental enquanto o LLM gera na CPU

- Prós: protege a vazão do LLM e a interface no fallback CPU; mantém 2 threads.
- Contras: adiciona fila, latência e cancelamento; não cumpre 2.000 ms para
  compostos; exige desenho de UX e de prioridade.
- Requisitos: política de fila/backpressure, cancelamento, testes de chat real e
  medição de latência ponta a ponta.

### D. Reescopar o orçamento para compostos

- Prós: honesto com a evidência; nenhuma mudança de código; permite manter 2
  threads e o fallback CPU.
- Contras: altera critério de aceite; precisa de decisão de produto; não pode ser
  calibrado depois de ver o holdout.
- Requisitos: pré-registrar o novo limite por classe de pergunta antes da
  execução do holdout e reportar a taxa de casos acima do limite.

### E. Otimizar recuperação/codificação

- Prós: pode reduzir custo sem depender de threads globais.
- Contras: lote não ajudou; cache e paralelismo adicionam complexidade; encoder
  menor/GPU não foi avaliado; qualidade e VRAM são desconhecidas.
- Requisitos: corpus de desenvolvimento separado, gates de qualidade e custo,
  medição de VRAM e revisão antes de qualquer promoção. Não promover agora.

### F. Responder só à primeira subconsulta e pedir acompanhamento

- Prós: reduz custo.
- Contras: muda a UX e pode perder informação; não atende à pergunta composta.
- Requisitos: decisão de produto e testes de compreensão; não recomendado como
  solução padrão.

## Recomendação

Para o estado atual, **manter 2 threads no produto e não ativar
`torch.set_num_threads` globalmente**. O CLI experimental mantém o orçamento de
2.000/100 ms para `cli_offline`/V1 e reporta compostos separadamente; a decisão
sobre aceitar exceções (opção A) ou reescopar o limite (opção D) é de produto e
deve ser registrada antes do holdout.

Se o produto exigir 2.000 ms para compostos, a única opção com evidência
favorável é a B, e apenas no caminho com LLM na GPU. Ela não está pronta: exige
detecção de cenário, fallback CPU, ensaio real de chat/pintura/VRAM e revisão.
Se o fallback CPU for requisito e o orçamento não puder mudar, a opção C é a mais
defensável; ela troca latência por previsibilidade e precisa de desenho de fila.

O lote de codificação (opção E) não deve ser promovido com os dados atuais.

Em 03/11/2026 o avaliador CLI passou a registrar `budget_by_question_class`, com
casos, casos acima do limite e taxa por classe (`single_subquery`, `compound`) e
`unclassified_cases`. Isso atende ao requisito de relatório das opções A e D e
pode ser pré-registrado antes do holdout. A instrumentação não escolhe opção,
não altera o orçamento e não muda busca, verificação ou produto.

A opção A foi pré-registrada no protocolo do holdout em
`docs/ML_PROTOCOLO_FROTA_V1C.md`: limites mantidos, exceção de compostos
registrada por classe e nenhum caso reclassificado. Confirmar A como decisão de
produto ainda depende de decisão humana; escolher D exigiria novo pré-registro
antes da execução, nunca depois de ver o resultado.

## Critérios para decidir

- O fallback CPU é requisito rígido? Se sim, B não basta sozinha.
- O orçamento de 2.000/100 ms é gate experimental ou promessa de produto?
- A GPU está garantida nos cenários suportados? A colocação das camadas foi
  verificada?
- Qual degradação é aceitável para compostos: mais latência, fila ou resposta
  parcial?
- Há ensaio representativo de chat, pintura, entrada e VRAM no fluxo completo?
- A decisão pode ser registrada antes de ver o holdout, sem ajustar o método?

## Próximos experimentos propostos

Todos em corpus de desenvolvimento separado, com condições pré-registradas e sem
usar o holdout frota v1c:

1. Chat/pintura real com LLM na GPU e na CPU, 2/4/8 threads, medindo intervalos
   do event loop, primeiro conteúdo, resposta completa, RSS e VRAM.
2. Detecção de offload e política de threads por cenário, incluindo fallback CPU
   e recuperação após erro.
3. Fila/serialização do fluxo documental com LLM na CPU, medindo latência de
   compostos, vazão do LLM e cancelamento.
4. Somente se necessário, encoder menor ou GPU, com gates de qualidade, VRAM e
   custo em corpus novo.

## Limitações

- Evidência de corpora observados, execuções únicas e carga não controlada.
- Sondas de UI sem widgets, pintura, entrada ou chat real.
- VRAM medida em probe separado; colocação de camadas não verificada.
- LLM e encoder em processos separados; não é o fluxo completo do produto.
- Sem revisão independente, holdout congelado ou aceite.
- Este memo não altera código, configuração, orçamento ou método.
