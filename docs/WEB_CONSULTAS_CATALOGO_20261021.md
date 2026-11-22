# Consultas concorrentes do catálogo — P0.W17

A biblioteca web mantém uma consulta ao catálogo em andamento e agrupa novas solicitações explícitas em uma atualização posterior. O polling periódico apenas acompanha a consulta pendente. Isso evita ocupar as conexões do navegador com cópias simultâneas da mesma leitura.

Estado: **incorporado e aprovado nos ensaios direcionados finais e na regressão do escopo geral por processos separados**. Essa execução não resolve a ocorrência nativa intermitente de Qt em processo único.

## Problema reproduzido e medidas iniciais

Chrome real, duas contas, mil entradas fictícias e snapshot de leitura retido por dois segundos. Foram ensaiadas duas rajadas: vinte cliques de atualização e uma atualização seguida de dezenove eventos WebSocket privados de alteração documental. A segunda conta consultou seu próprio catálogo durante a retenção.

| Medição por rajada | Antes | Candidata |
| --- | ---: | ---: |
| Consultas abertas pelo navegador | 20 | 2 |
| Pico de consultas pendentes no navegador | 20 | 1 |
| Pico de leituras observadas no servidor | 6 | 1 |
| Requisição de controle no mesmo navegador — cliques | 2.225,7 ms | 9,6 ms |
| Requisição de controle no mesmo navegador — eventos | 2.337,4 ms | 6,4 ms |

O gargalo medido aqui é a ocupação das conexões HTTP do próprio navegador. A consulta da outra conta continuou disponível e isolada, em aproximadamente 14–42 ms. Isso não é demonstração de bloqueio do ciclo de eventos do servidor. Na primeira repetição incorporada, as duas rajadas também fizeram duas consultas, com controle em 7,0/6,2 ms e **16/16 verificações**.

O snapshot inicial foi capturado antes de acrescentar uma nova entrada fictícia. A atualização posterior precisou encontrar essa entrada, conferindo que o agrupamento conserva a necessidade de uma leitura atualizada. Eventos privados não chegaram à outra conta. Trocar de conta abortou a busca anterior no navegador e não exibiu seus documentos na conta seguinte.

## Limite de espera e resposta incompleta

Cada consulta tem limite nominal de **30 segundos**. Sair da conta aborta sua requisição e invalida a atualização pendente. Uma falha libera a consulta para nova tentativa; respostas antigas não limpam o controle de uma sessão nova. Se o módulo deixa de estar visível, a resposta pendente não é renderizada.

Foi encontrado e corrigido um caso adicional durante a validação: o helper genérico de API pode converter uma falha ao interpretar JSON em um objeto vazio. Se o limite expira depois de receber os cabeçalhos HTTP, isso podia apagar visualmente o catálogo sem informar o erro. A leitura documental verifica seu próprio limite também depois do retorno desse helper, mantém os documentos anteriores e mostra uma mensagem para tentar novamente.

O caso falhou antes da proteção e passou depois, tanto no teste JavaScript quanto em Chrome. No ensaio de navegador, o servidor enviou cabeçalhos 200 e um primeiro byte, retendo o restante por um segundo. **Somente no laboratório**, o relógio de 30 segundos foi acelerado para 200 ms; não foi uma medição real de espera de 30 segundos. O aborto do corpo JSON foi observado e o conjunto anterior de documentos permaneceu igual. A candidata completa passou **19/19** verificações.

A primeira regressão geral deste incremento foi interrompida intencionalmente para incorporar esse caso; não foi aprovada e seu registro foi preservado em `output/platform_web_post_catalog_requests_20261021/run_status.json`. A versão refinada usa a nova pasta `output/platform_web_post_catalog_requests_final_20261021`.

## Repetição final na árvore principal

- **36 regressões direcionadas aprovadas/17 desmarcadas**, incluindo os dez cenários novos e os controles anteriores de etapas, fila, interrupção, paginação, API, aparência e cadastros. Ruff, formatação dos novos arquivos Python, sintaxe JavaScript e verificações reversas aprovados.
- Chrome final: **19/19 verificações**. Vinte chamadas viraram duas consultas, pico de uma, tanto para cliques quanto para eventos. Requisição de controle no mesmo navegador em **9,1/7,2 ms**, com o snapshot retido por dois segundos. A outra conta continuou isolada; a atualização posterior encontrou a entrada incluída durante a retenção.
- A proteção do corpo incompleto preservou todos os identificadores do catálogo anterior, informou o limite de espera e permitiu continuar na mesma página. Logout abortou o fetch anterior, e a conta seguinte carregou sua própria biblioteca antes de terminar a leitura antiga no servidor.
- O fluxo normal com PDF/encoder reais, depois da incorporação inicial do agrupamento e antes do refinamento específico do corpo incompleto, passou **12/12**: parada observada em **309,191 ms**, zero vetores persistidos na interrupção e reindexação posterior concluída com oito trechos. Não é comparação de desempenho do encoder entre rodadas.
- A coleta geral de W17 contém **4.242 selecionados/58 desmarcados**, anterior aos novos casos de W18. UI: **71 aprovados/2 ignorados**; restante: **4.168 aprovados/1 ignorado**. Total **4.239 aprovados/3 ignorados**, sem falhas/erros, cobertura combinada **78,66%** e gate de 50% aprovado. União exata dos identificadores, ausência de omissões/duplicações e saídas dos processos conferidas em [results_partitioned.json](../output/platform_web_post_catalog_requests_final_20261021/results_partitioned.json).

## Testes e limites

- Baseline inicial de nove cenários JavaScript: **seis falham e três controles passam**. A candidata inicial passou nos nove. O caso adicional de aborto do corpo produziu uma falha em dez cenários e passou após a proteção. Versão final: **dez aprovados**, também exercitados pelos wrappers e API.
- O teste anterior de respostas antigas foi ajustado à consulta sequencial: continua verificando que um snapshot antigo não restaura um estado anterior e que a atualização final é renderizada uma única vez. O snapshot anterior do teste está preservado.
- Uma consulta pendente e uma atualização subsequente são os limites simultâneos. Uma sequência contínua de alterações explícitas pode agendar outras leituras sequenciais e adiar o snapshot final; não há promessa de apenas duas consultas para um fluxo infinito de eventos.
- Abortar o fetch não encerra uma leitura nativa já iniciada no servidor. A consulta pode terminar do lado do servidor após o navegador parar de aguardar.
- O endpoint continua devolvendo todos os metadados. Não houve ingestão de mil PDFs, inferência, mudança de API, autorização, prova de fonte, defaults ou exposição de rede nesse ensaio. A ocorrência nativa intermitente de Qt em execução única continua aberta.

## Evidência e reprodução

[Resultados e hashes](../output/platform_web_catalog_requests_20261021/P0.W17_results.json). Evidências anteriores, incluindo o caso que falhou durante a validação, permanecem na mesma pasta. A regressão geral final confere o escopo exato por processos separados; não interpretar os arquivos da execução interrompida como aprovação.

```powershell
.\.venv\Scripts\python.exe scripts/benchmark_web_catalog_requests.py --run --body-timeout --output-dir output/reensaio_consultas_novo
```

O destino deve ser novo, dentro de `output/` ou `.tmp/`. Sem `--run`, o ensaio não começa. `--body-timeout` ativa a retenção do corpo e a aceleração de relógio somente na instância fictícia do laboratório.

Produção: `P0.W17.patch`, restrito a `app.js` e à versão da URL do script em `index.html`. Contrato de teste: `P0.W17_support.patch`. As verificações `git apply --reverse --check` foram aprovadas sem aplicar a reversão. Preservar os incrementos anteriores de paginação, etapas e interrupção, revertendo na ordem inversa quando necessário.
