# Celsius Web — concorrência documental e atualizações em tempo real

Data: 20/10/2026. Incrementos P0.W2/P0.W3. Produto comercial prioritário: web.

## Ensaio e ambiente

Duas contas fictícias em contextos independentes do Chrome, servidor HTTP em loopback,
GGUF Qwen3 8B Q4_K_M real e encoder Qwen3-Embedding-0.6B real em CPU com quatro threads.
Contexto 16.384 e limite configurado de saída 8.192, iguais às configurações lidas da instalação;
o orçamento normal do produto escolheu 1.536 tokens para o resumo e 3.072 para a análise longa.
JEV/KEV e aprendizagem de memória ficaram desligados apenas no laboratório; cache ML.3 desligado.
Sem alterar dados, preferências ou permissões da instalação. Não houve downloads.
O bloqueio de rede também barrou a tentativa auxiliar de descobrir IP LAN via 8.8.8.8;
essa tentativa vem de `get_lan_ip`, não da inferência. A conexão não foi autorizada.

Um PDF de 12 páginas foi indexado enquanto Alpha resumia um anexo e Beta usava o chat,
tentava acessos cruzados e cancelava seu pedido em fila. Em seguida Alpha iniciou uma análise
longa e pediu parada após receber texto. Os arquivos e parâmetros principais foram iguais
nas duas rodadas; os hashes foram conferidos. São duas contas na mesma instalação,
não duas empresas/tenants independentes.

## P0.W2 — rota de análise de anexos

O resumo simples já usava a rota de leitura. O pedido “Produza uma análise longa do PDF
anexado...” entrava no catálogo de ferramentas, disputando o encoder com a indexação.
Antes do patch, o limite de 180 segundos do ensaio encerrou a espera sem receber texto.
As métricas registraram 129.263 s em espera de lock e
180.099 s na seleção de ferramentas.
O job foi cancelado na limpeza do laboratório; isso não foi uma resposta concluída.

A mudança em `ai/engine.py` reconhece análise com referência explícita a PDF/anexo/documento/arquivo.
Mantém os bloqueios existentes para imagem, tarefa explícita, múltiplos agentes, concessões
de módulos e comandos operacionais. Consultar, comparar, registrar, exportar, salvar ou executar
continuam fora desse atalho. A resposta usa o mesmo tratamento de texto parcial e fonte não confiável.

| Indicador | Resultado após a correção |
|---|---:|
| Primeiro texto emitido pelo servidor na análise longa | 1.044 s |
| Resposta HTTP ao botão de parada durante inferência | 35.542 ms |
| Estado cancelado observado pelo cliente | 1867.640 ms |
| Resposta HTTP ao cancelar pedido Beta em fila | 137.392 ms |
| Estado cancelado do pedido em fila observado | 204.933 ms |
| Resumo do anexo com os dois fatos corretos | 5.710 s |

O estado terminal é consultado a cada 1.800 ms; esse número inclui amostragem e não é uma
medição exata do instante em que a GPU parou. O primeiro texto é métrica do servidor;
o recebimento dos respectivos eventos no navegador foi verificado separadamente.
Não se calcula aceleração percentual com uma baseline interrompida por limite.

## Concorrência, fonte e isolamento

- **14/14 verificações** no Chrome: resumo factual, duas contas, cancelamentos, eventos próprios,
  ausência dos eventos de conversa alheia, recuperação da fila, ausência de erro JS e de QApplication.
- **9/9 verificações complementares** de biblioteca/RAG persistido. Mesmo autorizando as duas
  contas a abrir a biblioteca, Beta não listou nem baixou o documento de Alpha; pesquisa retornou
  zero fontes para Beta e três para Alpha, incluindo o código da última página.
- Foram confirmados **48 trechos com fonte verificada nas 12 páginas** e hash do arquivo original.
  O catálogo registra 12.152 caracteres da prévia extraída. A soma dos trechos, com sobreposição,
  é 30084; essas contagens medem coisas diferentes.
- A rodada corrigida observou o índice concluído em **275.489 s**,
  por consulta com intervalo de até 5 s. Este é o gargalo predominante que permanece.

| Disponibilidade HTTP durante indexação | Amostras | Mediana | p95 observado | Máximo |
|---|---:|---:|---:|---:|
| Alpha | 69 | 6.4 ms | 11.2 ms | 30.3 ms |
| Beta | 69 | 6.4 ms | 11.5 ms | 590.4 ms |

Não houve erro nas consultas de disponibilidade. O pico de 590,4 ms em Beta deve continuar
visível no diagnóstico. Uma rodada não sustenta SLA; heartbeat de navegador, resposta HTTP
e término de inferência são indicadores distintos.

Pico amostrado de RSS da árvore de processos: **8.47 GiB**
(páginas compartilhadas podem ser contadas mais de uma vez). CPU média do processo Python:
**3.672 núcleos equivalentes**, ou
30.6% dos 12 processadores lógicos.
VRAM não foi medida com confiabilidade. A indexação continua custosa mesmo com o HTTP responsivo.

## P0.W3 — eventos dos serviços padrão

A conclusão do índice ficou disponível por consulta, mas seu evento não chegou ao navegador.
Foi confirmado que `create_app` só ligava o hub quando o serviço era injetado, deixando
documentos, cadastros e operações sem hub no caminho dos getters padrão.
A correção troca três `elif` por verificações independentes após resolver os serviços.
Hubs explicitamente configurados são preservados; nenhum evento passou a ser público/global.

Regressões: P0.W2 tinha **3 falhas/9 aprovados** antes e **147 aprovados** após o patch.
P0.W3 tinha **3 falhas/9 aprovados** antes e **106 aprovados** após o patch.
Os grupos não substituem a suíte geral nem a cobertura do estado final.

No Chrome, uma nova importação de PDF com encoder real passou em **9/9 verificações**:
eventos de processamento/conclusão/alteração recebidos pelo dono, atualização da lista sem
recarregar, ausência desses eventos e do documento na outra conta (também autorizada a ler
biblioteca), nenhum erro JS e nenhuma QApplication. A conclusão foi observada em 8,931 s
para esse PDF de uma página; não é comparação com o PDF de 12 páginas. A tentativa inicial
do runner esbarrou no descarte do corpo HTTP pelo inspector do Chrome; a verificação passou
a consultar o registro persistido e os eventos reais, sem alterar o produto para contornar isso.

## Evidências, reprodução e reversão

Relatórios em `output/platform_web_concurrency_20261020`:
`before_3/concurrency.json`, `after/concurrency.json`, `ownership.json`,
`P0.W2_W3_results.json`, XMLs de regressão e logs completos das rodadas.
As tentativas iniciais `before`/`before_2` corrigiram preparação do runner antes do ensaio
(setter de configuração e espera incompatível com CSP); não entram como resultado de produto.
A proteção CSP foi mantida. A inspeção inicial de metadados fora do contexto do proprietário
retornou índice vazio; a inspeção foi corrigida para vincular a conta autorizada, sem mudar o RAG.

```powershell
.venv\Scripts\python.exe scripts/benchmark_web_document_concurrency.py --run --output-dir output/concurrency_nova_rodada
.venv\Scripts\python.exe -m pytest tests/test_direct_attached_summary_web.py tests/test_general_response.py tests/test_attachment_document_access.py tests/test_module_access_ingress.py tests/test_chat_terminal_states.py tests/test_web_cancel_responsiveness.py tests/test_offline.py -q -m "not slow and not integration"
.venv\Scripts\python.exe -m pytest tests/test_web_event_wiring.py tests/test_documents.py tests/test_web_api.py tests/test_relationship_http_pages.py tests/test_web_cookie_owner_scope.py tests/test_websocket_cancel_cleanup.py tests/test_resource_access.py -q -m "not slow and not integration"
```

Os patches `P0.W2.patch` e `P0.W3.patch` isolam apenas estes incrementos. Validar com
`git apply --reverse --check` antes de qualquer reversão. Não restaurar arquivos inteiros:
há alterações anteriores que precisam ser preservadas. Nenhum schema ou dado real foi migrado.

## Pendências

Reduzir espera e melhorar progresso/cancelamento da indexação; investigar o pico HTTP;
medir outras quantidades de páginas e sessões, limites de fila, VRAM e recuperação após reinício.
Validar o comportamento no navegador e com fontes reais antes de ampliar qualquer padrão.
Não há liberação de implantação pública, ML.2, cache ML.3 ou separação multiempresa nesta entrega.
