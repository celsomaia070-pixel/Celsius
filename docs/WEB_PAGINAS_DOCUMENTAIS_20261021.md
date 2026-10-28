# Catálogo documental por páginas — P0.W16

Estado: **incorporada e aprovada nos ensaios direcionados e no Chrome**. A regressão do escopo geral passou em processos separados, com cobertura e união dos casos conferidas. A prioridade comercial continua sendo a web.

A biblioteca monta até **50 linhas por página**, mostra a faixa e o total filtrado, e oferece Anterior/Próxima. A busca continua considerando todo o catálogo carregado. Alterar busca ou status retorna à primeira página; atualizar o estado de um job conserva a página atual e remover a última entrada ajusta a página disponível. Contadores gerais continuam indicando todos os documentos.

O incremento altera apenas `core/web_api/static/app.js` e `index.html`, incluindo uma versão nova da URL do script. Usa os estilos e o comportamento responsivo dos controles de navegação existentes. Não muda contratos HTTP, permissões, fontes ou indexação.

## Medições da candidata

Chrome local, metadados e vetores determinísticos fictícios; sem ingestão de milhares de PDFs, carregamento do encoder, inferência GGUF ou QApplication.

| Medição — 1.000 entradas, 1.365 px | Antes | Candidata |
| --- | ---: | ---: |
| Linhas montadas inicialmente | 1.000 | 50 |
| Clique até observar primeiras linhas | 391,485 ms | 208,402 ms |
| Busca até observar a última entrada | 38,785 ms | 19,916 ms |
| Maior tarefa longa observada | 148 ms | nenhuma ≥ 50 ms |
| Verificações do roteiro inicial | 8/11 | 11/11 |

Com **5.000 entradas**, a candidata passou **11/11**, percorreu todas as 100 páginas sem duplicação ou omissão, e manteve a busca da última entrada. Primeiras linhas em **211,156 ms**, busca em **30,700 ms**; nenhuma tarefa ≥ 50 ms observada. Não é medição de ingestão, busca semântica, tráfego de rede ou SLA.

Tela de **390 px**, mil entradas: **12/12**, incluindo os dois controles dentro da área visível; todas as páginas e busca verificadas, sem reload ou erros JavaScript. Screenshot inspecionado. A primeira tentativa móvel falhou no roteiro por não abrir o menu lateral; foi preservada e o roteiro passou a abrir o menu existente, sem mudança de produto para contornar o teste.

Seis testes JavaScript do novo contrato falham antes e passam na candidata: quantidade limitada de linhas, navegação completa, busca a partir de outra página, status, atualização/remoção na última página e limpeza da conta. Quatro wrappers pytest também passaram, executando os testes novos e os controles anteriores de etapas, fila e interrupção.

## Repetição na versão incorporada

- **34 regressões aprovadas/17 desmarcadas** no recorte solicitado, incluindo os seis cenários novos, controles anteriores de documentos, API e aparência. Sintaxe JavaScript, Ruff, formatação e verificação reversa aprovados.
- **12/12 verificações em cada um dos três ensaios**: mil entradas/1.365 px, cinco mil/1.365 px e mil/390 px. O roteiro final comparou o conjunto completo de títulos com a fixture esperada, verificou os controles dentro da tela e não observou tarefas de pelo menos 50 ms.
- Mil entradas: primeiras linhas em **266,951 ms**, busca da última em **24,723 ms**. Cinco mil: **592,739 ms** e **37,954 ms**. Móvel: **508,897 ms** e **20,981 ms**. Estes ensaios compartilharam recursos com outros testes; não usar a diferença entre rodadas como garantia de throughput ou SLA.
- Contagem total preservada, 50 linhas por página, todas as entradas alcançadas exatamente uma vez, retorno à primeira página ao limpar busca, estado vazio correto, sem reload, erros JavaScript ou inicialização do motor de IA para o catálogo.
- Revalidação com PDF/encoder reais depois de incorporar: **12/12**, parada depois de iniciar o cálculo em **236,923 ms**, zero vetores persistidos na interrupção, hash preservado e reindexação posterior completa com oito trechos. Evidência em `active_cancel_revalidation/encoder_midforward_cancel.json`.

[Resultados e hashes](../output/platform_web_document_pages_20261021/P0.W16_results.json). A regressão em `output/platform_web_post_document_pages_20261021` separou `test_ui.py` do restante, após o abort nativo da execução única W15. UI: **71 aprovados/2 ignorados**; restante: **4.167 aprovados/1 ignorado/58 desmarcados**. Total: **4.238 aprovados/3 ignorados**, sem falhas/erros, cobertura combinada **78,65%**, gate de 50% aprovado. A união exata dos **4.241 casos selecionados** foi conferida, sem omissões ou duplicações, junto aos resultados dos processos e de todas as fases dos testes. [Consolidação verificável](../output/platform_web_post_document_pages_20261021/results_partitioned.json). Essa aprovação em processos separados não resolve a ocorrência nativa em processo único.

Investigação isolada de Qt: inicializar os objetos nativos das janelas parciais em cópias dos testes também sofreu violação de acesso; o controle dessa rodada passou 96/2. Essa candidata **não foi incorporada** e não demonstra correção. Resultados em `output/platform_qt_fixture_diagnosis_20261021`, sem alteração dos testes originais ou do código Qt de produção.

## Limitações

A paginação limita o DOM; o endpoint ainda devolve o catálogo inteiro e os filtros percorrem os metadados em memória. Não é paginação no banco, virtualização, ingestão de 5.000 documentos nem certificação para qualquer quantidade de empresas. O custo do índice real sob concorrência de CPU continua sendo medido separadamente.

Ausência de tarefas longas significa que o observador não registrou tarefas de pelo menos 50 ms durante o roteiro; não significa renderização instantânea. As medidas incluem interação e observação do navegador e variam com a máquina. A coordenação de jobs e os limites de cancelamento W14/W15 continuam valendo.

## Evidência e reprodução

Evidências sintéticas e screenshots em `output/platform_web_document_pages_20261021`; baseline preservada em `browser_before`, candidatas em `browser_candidate`, `browser_candidate_5000` e `browser_candidate_mobile_second`. O último roteiro acrescenta a checagem de posição dos controles e compara o conjunto completo de títulos com a fixture esperada.

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_document_pages.py --run --count 1000 --output-dir output/reensaio_paginas_novo
.\.venv\Scripts\python.exe scripts/benchmark_web_document_pages.py --run --count 5000 --width 390 --output-dir output/reensaio_paginas_movel_novo
```

Cada destino precisa ser novo e permanecer dentro de `output/` ou `.tmp/`. O roteiro limita a quantidade a 51–10.000 entradas e a largura a 360–1.920 px. Sem `--run` não inicia o ensaio. Nenhum dado real é usado.

Snapshots anteriores e patch isolado ficam na pasta de evidências. `git apply --reverse --check output/platform_web_document_pages_20261021/P0.W16.patch` foi aprovado sem aplicar a reversão; preservar os incrementos anteriores de progresso, fila e interrupção durante qualquer reversão efetiva. A suíte geral W15 abortou em eventos Qt e precede esta incorporação; não apresentá-la como aprovada nem como validação de W16.
