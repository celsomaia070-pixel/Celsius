# Integração comercial — linha de base e critérios

Base: db5f8acce67279c83e1ea133ac1f2a0cc6914de0, branch original agent/consolida-web-seguranca. Alterações locais preexistentes preservadas fora deste worktree e em E:\Celsius-checkpoint-comercial-20261106 (arquivo e manifesto SHA-256 verificados). NCM não é parte desta missão.

## Fluxo e decisão antes da implementação

Usar o estoque existente do Celsius Web em localhost, com conta e dados fictícios isolados. Consultar saldo pelo chat, registrar entrada e saída por controles explícitos da interface, verificar saldo e histórico após recarga. Testar também o pedido de escrita por chat sem aprovação e confirmar que não houve alteração silenciosa. A leitura pode usar encaminhamento determinístico; não afirmar que usou LLM ou ferramenta quando não houver evidência. Inferência local deve ser testada separadamente e identificada.

## Aceite objetivo

- Conta e base isoladas; saldo inicial 120, entrada 20, saída 7, saldo final 133; histórico confirma ambos os movimentos; recarga preserva resultado.
- Consulta pelo chat retorna o saldo correto antes e depois; execução repetida em bases novas, duas vezes; nenhuma exceção ou erro de interface no cenário.
- Escrita pelo chat sem confirmação não altera saldo; política de aprovação e acesso permanecem ativas. Testes dirigidos devem cobrir negação e falhas de estoque.
- Latência de cada consulta de estoque até 30 s neste computador; registrar tempos e recursos, sem extrapolar para outro hardware. Modelo local, quando testado, deve responder corretamente e sem dependência externa; informar seu tempo separadamente.
- Não ativar ML.4, observador experimental ou RAG documental V1–V4. Manter operações em localhost, sem dados reais; restrições existentes de acesso continuam ativas.
- A execução usa diretório novo, sem sobrescrever dados. Reversão: manter o worktree original intacto; descartar apenas a branch/worktree comercial depois de preservar seus resultados. Restauração do estado anterior exige a cópia e conferência do manifesto, sem sobrescrever arquivos sem revisão.

Aprovação em teste, integração, demonstração e produção são decisões distintas. Se qualquer critério falhar, documentar e não declarar o fluxo pronto.

## Diagnóstico e decisão de integração

| Componente | Evidência e integração atual | Pendência e risco | Decisão |
| --- | --- | --- | --- |
| Estoque, interface web e leitura no chat | Integrados no Celsius; ensaios ui2 e ui3 abaixo, 208 testes dirigidos | Exceção intermitente no transporte e cobertura limitada | Integrável após correções específicas; candidato a demonstração supervisionada |
| Confirmação de escrita por chat | Pedido expôs confirmação e saldo permaneceu intacto em duas bases; testes de confirmação | Autorização/cancelamento da ação pelo chat não foi exercida ponta a ponta nesta campanha | Integrável após validação específica; na demonstração registrar movimentos nos controles explícitos da interface |
| LLM GGUF | Modelo Qwen3 8B real respondeu a marcador simples em GPU Vulkan; já integrado | Não valida raciocínio empresarial; consulta de estoque testada não usou modelo | Integrável no cenário de teste específico; não extrapolar qualidade |
| RAG e ML.3 documental V1–V4 | Existem protótipos e ensaios; prioridade documental registra falhas e observador desligado | Revisão humana independente, holdout e aceite V1–V4 pendentes | Bloqueado até validação; não ativar |
| ML.4 decisão e guardrails sombra | Replay e triagem offline, não autoriza execução | Gate ML.3, autorização no ponto de execução e teste independente | Restrito a ambiente experimental |
| ML.5 contrato e rollback | Metadados e ensaios sintéticos, sem promoção | Proveniência, corpus independente, artefato e rollback real ainda sem validação | Restrito a ambiente experimental |
| Voz e outras integrações | Já existem no produto | Não testadas nesta campanha; alguns provedores exigem rede | Fora do fluxo demonstrado |

O trabalho original não commitado não foi incorporado à branch comercial. Os registros mais recentes do plano original incluem ML.5.3 parcial com autoridade sintética e experimentos locais não rastreados; os critérios e bloqueios continuam os do projeto original. Para retomar a pesquisa, volte ao worktree original, leia `docs/ML_PRIORIDADE_FLUXO_DOCUMENTAL.md` e `docs/PLANO_ML_INTELLIGENCE.md` daquele diretório e confira o manifesto do checkpoint; não importe os experimentos para o produto sem seus gates. O commit da base comercial não inclui as alterações locais posteriores.

## Roteiro para demonstração local

Pré-requisitos deste computador: ambiente `E:\PythonProjectCELSIUS\.venv`, Chrome, e o GGUF `resources\qwen3-8b-instruct-q4_k_m.gguf` neste worktree. Aqui ele é um hard link ao modelo original: não editar nem apagar o conteúdo do modelo. A disponibilidade em outro computador não foi validada. Execute:

```powershell
cd E:\PythonProjectCELSIUS\Celsius-comercial-20261106
E:\PythonProjectCELSIUS\.venv\Scripts\python.exe scripts\demo_estoque_local.py
```

Abra o endereço `/app` mostrado no terminal e crie uma conta fictícia. Em Ferramentas → Estoque, cadastre `Valvula Orion Ficticia` com quantidade 120, mínimo 10 e máximo 500. Em Conversas pergunte `acesse estoque. Qual e a quantidade em estoque de Valvula Orion Ficticia?`. No Estoque registre entrada de 20 e saída de 7, confira o histórico, recarregue a página e volte a perguntar: o saldo esperado é 133. Opcionalmente peça `acesse estoque. De baixa em 7 unidades de Valvula Orion Ficticia.` e confira a solicitação de confirmação e o saldo inalterado; não envie o código de autorização nessa demonstração. Pressione Enter no terminal para encerrar. Cada inicialização cria uma base nova em `.tmp`, que permanece disponível para inspeção. Use exclusivamente dados fictícios.

A interface web real é servida somente em 127.0.0.1; o launcher ativa os controles de rede do ensaio no processo Python. Isso não é firewall do sistema nem garante isolamento de processos filhos. Ao iniciar, a detecção de IP LAN tenta conectar um socket UDP a 8.8.8.8, bloqueado pelo controle do ensaio. O histórico não demonstra que o aplicativo inteiro, sem esse bloqueio, seja livre de rede. Não habilitar voz online ou integrações externas durante o roteiro.

## Evidências e limites — 06/11/2026

- `ui2/web.json` e `ui3/web.json` em `.tmp/comercial-20261106-ui2` e `...-ui3`: os quatro casos registraram sucesso; cadastro sintético via API, mensagens digitadas no compositor web, movimentos por botões reais, saldo após recarga e histórico 120→140→133. O avaliador dessas duas execuções conferiu o resultado do job pela API; a renderização foi verificada separadamente em ui4. A confirmação foi solicitada e não alterou a base; movimentos posteriores foram feitos manualmente pelos botões da interface.
- As duas leituras de estoque levaram 2,2–2,3 s nas amostras (inclui polling de 2 s); `model_state=not_used`. A inferência independente do marcador levou 26,8 e 27,1 s com carregamento frio. Ryzen 5 5500, 32 GB RAM, Radeon RX 7600 e Vulkan; pico amostrado do conjunto de processos cerca de 6,46 GB, VRAM não medida. Não há distribuição nem SLA.
- `ui4/web.json` em `.tmp/comercial-20261106-ui4`: cenário repetido com verificação adicional de que os saldos 120 e 133 aparecem na última resposta do chat; os quatro casos e o fluxo passaram. O marcador do modelo levou 27,1 s e as consultas, 2,2–2,3 s. Essa verificação visual automatizada foi executada uma vez.
- Na execução ui2 houve `ConnectionResetError` assíncrono WinError 10054, não incluído no JSON do ensaio; o fluxo terminou, porém a causa não foi investigada. ui3 e ui4 não mostraram a mesma exceção. A intermitência ainda não foi diagnosticada, apesar das duas execuções seguintes sem essa mensagem. A primeira execução pelo compositor (ui1) falhou porque o próprio teste tentou digitar na tela de estoque; foi corrigido para navegar até Conversas. Os resultados anteriores run1/run2 enviaram consultas via API e não substituem ui2/ui3.
- Testes: 208 aprovados nas suítes `test_inventory_persistence`, `test_stock_quantity_h3`, `test_scoped_inventory_confirmation_h2`, `test_module_access`, `test_offline` e `test_agent_modes`. Contêm testes com mocks e não provam segurança geral. `pip check` não encontrou inconsistências; Ruff passou nos dois scripts alterados. O launcher foi iniciado, `/app` respondeu HTTP 200 e encerrou normalmente. Não foram executados suíte completa, auditoria de vulnerabilidades de dependências, acessibilidade, voz ou teste de instalação limpa. A especificação do projeto exige Python >=3.11, embora o README mencione 3.10.
- O script de benchmark termina com `status=measured` mesmo quando um caso ou fluxo falha; consultar obrigatoriamente os resultados individuais, histórico e logs, não apenas o código de saída. As evidências são sintéticas, não são aceite independente nem autorização de produção.

## Avaliação técnica e próximos passos

O fluxo está implementado e funcionou em dois ensaios com dados sintéticos, mas ainda não cumpre integralmente os critérios estabelecidos: a exceção intermitente de transporte precisa ser diagnosticada e a verificação da resposta renderizada foi feita apenas uma vez. Recomenda-se ensaio interno supervisionado agora; antes de demonstrações a potenciais clientes, resolver ou explicar com evidência a exceção e repetir o roteiro com a resposta visível e conferência manual. Não está pronto para produção nem para promessas de RAG documental, voz ou uso com dados reais. Depois da primeira validação controlada, priorizar instalação reproduzível, recuperação e segurança e então ampliar casos e hardware; retomar ML pelos gates existentes quando houver decisão própria.

### Retomar uma demonstração existente

O launcher aceita `--resume "<caminho-da-base>"` para reabrir uma pasta `demo-estoque-*` existente em `.tmp`, preservando conta, estoque e conversa. Encerre primeiro a instância que usa a base; o launcher sem `--resume` continua criando uma base nova. A autorização de módulo fica vinculada à conversa e é revalidada contra as permissões atuais da conta. Alterações no estoque continuam exigindo confirmação quando aplicável.

## Continuação — 09/11/2026: transporte, gráfico e cancelamento

Esta seção complementa e atualiza a avaliação anterior; não altera os gates ML nem autoriza produção.

### Transporte

O traceback histórico de ui2 apontou `asyncio.proactor_events._ProactorBasePipeTransport._call_connection_lost`, especificamente `socket.shutdown`, com WinError 10054. O código instalado do Python 3.14.4 confirma esse ponto de falha, mas o log original não identifica o loop nem o socket: não é possível concluir qual conexão fechou ou atribuir a causa ao Celsius, Chrome ou Playwright. Um ensaio sintético separado de 50 fechamentos TCP abruptos em localhost não reproduziu a exceção. O benchmark passou a registrar, sem suprimir o log padrão, exceções dos loops do servidor web e do Playwright. Nas execuções instrumentadas 02–06 não houve registro da exceção, mas essa ausência não prova correção nem exclui outras causas. A primeira tentativa instrumentada 01 falhou antes de iniciar o servidor porque a API de eventos do FastAPI instalado mudou; o ensaio foi corrigido e o relatório da falha foi preservado.

### Fluxo empresarial e gráfico

- Execuções 02 e 03, em 06/11, usaram contas e bases fictícias diferentes e confirmaram pela interface 120 → 140 → 133, histórico de entrada 20 e saída 7, recarga, consulta 120 e 133 no chat, e saldo inalterado antes da aprovação de baixa por chat. O gráfico de pizza foi exibido no chat. Com outro modelo ativo na mesma máquina, ele demorou 65,9 e 67,9 s, dos quais aproximadamente 64–65 s na seleção de ferramentas. As duas capturas foram conferidas visualmente: 133/200 = 66,5% e 67/200 = 33,5%.
- Em `ai/react.py`, pedidos simples e inequívocos de gráfico de pizza ou barras do estoque passaram a usar o gerador existente antes da seleção semântica. O caminho é restrito por correspondência integral, sem anexos, sem tarefa supervisionada e com ferramentas habilitadas no modo; `listar_estoque` e `gerar_grafico` continuam sujeitos às verificações existentes de conta, fonte e ferramenta. Solicitações compostas seguem o caminho normal. Falhas não são apresentadas como sucesso.
- Execuções 04 e 05, em 09/11, repetiram o cenário em bases novas, com a instância anterior encerrada e sem simular o modelo ou a geração do PNG. O gráfico apareceu em 2,271 e 2,268 s, respectivamente; leituras pelo chat em 2,3–2,4 s, incluindo polling. Cada relatório registrou sucesso dos quatro casos, fluxo e histórico corretos, nenhuma alteração silenciosa, sem erro JavaScript ou exceção registrada. As capturas do gráfico são idênticas à imagem inspecionada anteriormente (SHA-256 `4f331c533704333ce716f5ca4298c82c226da711ac2dd2accc12d93dbe37e34e`). Os tempos são amostras locais, não SLA nem comparação com condições de carga idênticas; parte da melhoria é comprovada pela ausência da seleção semântica na rota específica.
- Não demonstrar que a listagem de itens também lista as movimentações: o exemplo anterior do usuário evidenciou que esse pedido composto retornou apenas o saldo; não foi corrigido nesta etapa. O histórico foi conferido separadamente pela interface/API.

### Cancelamento e limites

- Em 02, com dois modelos simultâneos, o pedido de cancelamento respondeu HTTP 200, mas após 32,7 s ainda estava `cancelling`; o worker registrou `cancelled` após cerca de 73,8 s totais, com 71,9 s dentro da inferência. Isso é consistente com cancelamento cooperativo aguardando retorno de chamada nativa; o experimento não prova a causa de toda demora nem um prazo máximo. O relatório foi salvo antes do término efetivo do worker; consultar também `execucao.log`. Essa falha de responsividade impede declarar estabilidade geral.
- Em 06, sem outro modelo concorrente, cancelamento terminou em 105 ms na amostra enquanto a seleção de ferramentas/encoder estava em andamento, antes da inferência. Esse caso não valida cancelamento durante prefill nativo. As execuções 04/05 explicitamente não rodaram o ensaio de cancelamento (`skip_cancel_probe`).
- Testes: 265 aprovados cobrindo acesso, ingresso, política de estoque, ferramentas, apresentação de imagem no navegador e offline; mais três testes dirigidos aprovaram o caminho rápido e sua recusa quando ferramentas estão desabilitadas ou o modo não permite. Os testes incluem mocks; os dois ensaios de navegador usaram serviços e dados sintéticos reais. Não foi realizada auditoria de vulnerabilidades nem avaliação em outro hardware. Tentativas UDP de descoberta de LAN foram bloqueadas pelo ensaio; o bloqueio Python não é firewall do sistema.

Evidências: `.tmp/comercial-transporte-visual-{01..05}/web.json` e `execucao.log`, imagens em `...-04/stock_pie_chart.png` e `...-05/stock_pie_chart.png`; `.tmp/comercial-transporte-cancel-06/web.json` e `execucao.log`. O script de ensaio ainda usa `status=measured` para conclusão da coleta; verificar os casos individuais, histórico, exceções e logs.

Avaliação: o roteiro restrito de estoque pode ser apresentado em ensaio interno supervisionado; duas execuções demonstram o caminho e o gráfico nessa máquina, mas a exceção histórica não foi atribuída e o cancelamento durante inferência continua sem limite satisfatório. Para potenciais clientes, recomendar apenas demonstração controlada com operador, dados fictícios, roteiro limitado e explicitação das limitações; não alegar prontidão geral ou uso de produção. Próxima prioridade: teste dirigido de cancelamento durante prefill sem carga concorrente e investigação da proteção/interrupção nativa sem encerrar sessões nem comprometer persistência; não avançar pesquisa ML por causa deste bloqueio.

### Ensaio adicional de cancelamento antes do primeiro trecho — 09/11

O ensaio `.tmp/comercial-cancel-prefill-07-script.py` iniciou o Qwen3 8B GGUF real em processo isolado, com dados fictícios e rede externa bloqueada. Solicitou cancelamento um segundo após entrar na primeira leitura do stream, antes de qualquer trecho observado. O retorno `cancelled` demorou **18,16 s** após o pedido e liberou o lock de inferência; carregamento frio 7,26 s. A medição é direta ao backend, não pelo chat web, e não distingue exatamente prefill de geração anterior ao primeiro trecho. Confirma que o cancelamento cooperativo pode esperar o retorno nativo mesmo sem outra instância do modelo. É uma amostra, não um limite superior; não houve correção da interrupção nativa. Relatório em `.tmp/comercial-cancel-prefill-07/report.json`.

## Continuação — 09/11/2026: itens e movimentações na mesma consulta

Esta seção supera a limitação registrada acima para a frase específica `acesse estoque e liste os itens suas movimentações e quantidades`. A entrada reconhece a solicitação completa, verifica acesso ao estoque, e consulta `listar_estoque` e `historico_movimentacoes` pelas políticas existentes. A execução rápida exige que ambas as ferramentas sejam permitidas no modo ativo e não substitui uma tarefa explicitamente supervisionada. Pedidos com ações adicionais não entram no atalho. Emissão em parágrafos distintos preserva a legibilidade no chat. O histórico existente mostra até 30 movimentos mais recentes e, agora, informa claramente quando há mais registros. A consulta não altera o estoque.

Duas execuções independentes com dados fictícios em `.tmp/comercial-historico-10` e `...-11` verificaram, no Celsius Web real, a consulta de saldo, pedido de baixa sem autorização e sem mudança silenciosa, entrada e saída pelos botões, saldo 133 e histórico após recarga, a frase composta pelo campo de chat e o gráfico de pizza visível. Os cinco casos em cada execução foram registrados como corretos, sem erro de JavaScript ou exceção assíncrona capturada. A resposta com histórico levou 2,234 e 2,217 s, incluindo polling; gráficos levaram 2,300 e 2,278 s. A captura `...-10/stock_with_history.png` foi inspecionada: item, saldo, entrada 20 e saída 7 aparecem em linhas separadas. O relatório completo e o log estão em cada pasta. O teste de cancelamento foi explicitamente omitido dessas duas execuções.

Repetição anterior 08/09 comprovou os dados, mas a captura 08 mostrou linhas agrupadas na renderização; a apresentação foi corrigida antes das execuções 10/11. A regressão ampliada concluiu **487 testes aprovados**, cobrindo roteamento, acesso, estoque, confirmação, persistência, ferramentas e offline. O teste dirigido adicional confirmou que uma ação extra não é descartada e que o modo de pesquisa não libera as duas ferramentas; outro exercício com 32 movimentos confirmou o aviso de limite. Testes antigos de roteamento foram atualizados para refletir a autorização por conversa solicitada pelo usuário, mantendo a exigência de recusa em outra conversa. Ruff e `git diff --check` passaram. A suíte completa não foi executada.

Investigação de cancelamento: a instalação local de `llama-cpp-python` expõe `llama_set_abort_callback`, mas os comentários da estrutura instalada descrevem o callback de abort como funcional apenas em execução CPU; não se dispõe de evidência de que interrompa a GPU Vulkan usada aqui. O uso envolveria ciclo de vida de callback nativo, concorrência e recuperação do contexto após interrupção. Não foi habilitado nem apresentado como correção. A demora antes do primeiro trecho, descrita na seção anterior, continua sendo limitação conhecida. A exceção histórica de transporte segue sem origem comprovada.

Ponto de recuperação antes desta continuação: `E:\Celsius-checkpoint-comercial-20261109\manifesto.json` e `alteracoes.zip`, 13 arquivos verificados por SHA-256. Não houve modificação do projeto NCM ou envio externo. A versão comercial deve ser reiniciada para carregar alterações; `--resume` preserva a base de demonstração existente. A aptidão continua restrita a demonstrações controladas com dados fictícios, sem autorização de produção.


## Continuação — 09/11/2026: recuperação de conta e compatibilidade de instalação

Retomada pelo Remote Desktop Commander após a interrupção do Codex por limite de uso. Todos os trabalhos desta continuação ocorreram apenas em `E:\Celsius-comercial-20261106`, branch `codex/integracao-comercial-20261106`, sem mesclar a árvore original nem tocar em NCM ou nos gates ML. O ponto de partida era um teste novo ainda sem resultado final registrado: `tests/test_commercial_security_recovery.py`.

- O teste de recuperação passou (1/1). Com `TestClient`, contas sintéticas e cópia isolada da pasta de dados, confirmou que o proprietário consegue reabrir conversa e imagem; outra conta recebe 404 para ambas; a revogação de acesso ao estoque continua eficaz mesmo após reconstruir a aplicação apontando para a cópia; gravação posterior na cópia não altera o inventário original. É um teste de componente com respostas controladas e armazenamento fictício, **não** uma restauração integral da instalação comercial nem um teste com modelo real.
- Regressão conjunta posterior: **116/116 testes aprovados** em `test_commercial_security_recovery.py`, `test_account_permissions_v1.py`, `test_resource_access.py`, `test_inventory_persistence.py`, `test_module_access_resume.py` e `test_chat_inline_images_browser.py`. Não somar o ensaio unitário individual ao total de 116.
- Corrigido o mínimo de Python no preparador do Windows para **3.11**, alinhado ao `requires-python = ">=3.11"` de `pyproject.toml`. Guias `README.md`, `docs/INSTALAR_OUTRO_PC.md` e `docs/BUILD.md` atualizados. Novo teste compara o piso do script com o metadado do pacote; verificação `-CheckOnly` continua não invasiva. `tests/test_windows_setup.py`: **2/2 testes aprovados** com Python 3.14.4; Ruff lint e formatação aprovados para o arquivo. Isso **não prova** instalação limpa em Python 3.11 nem um instalador binário aprovado. A matriz de CI existente já declara 3.11, 3.12 e 3.14.
- `git diff --check` aprovado na revisão da árvore comercial. Avisos LF/CRLF do Git não indicaram erro de whitespace. Nenhum commit, push, merge, deploy, alteração de cliente, instalação de dependência ou migração de dados nesta continuação.

**Decisão:** o fluxo de estoque permanece candidato apenas a demonstração local, supervisionada, com dados fictícios e limitações comunicadas. O cancelamento durante execução nativa Vulkan tem amostra de 18,16 s antes do primeiro trecho e não está resolvido; WinError 10054 histórico continua sem atribuição; não houve nesta retomada novo ensaio ponta a ponta com GGUF ou restauração integral. Próximas tarefas proporcionais: verificar instalação limpa em ambiente descartável suportado, roteiro assistido de browser/estoque com confirmação e recuperação, e auditoria do runtime destinado à distribuição. Não ampliar Plano ML, NCM ou ativar experimentos para cumprir o roteiro.

## Continuação — 12/11/2026: instalação isolada e diagnóstico WebSocket

A cópia comercial foi encontrada em `E:\PythonProjectCELSIUS\Celsius-comercial-20261106`, movida do antigo caminho `E:\Celsius-comercial-20261106`. Os caminhos absolutos antigos nas seções históricas descrevem o local na época; as pastas de evidência e checkpoints correspondentes foram movidas para dentro de `E:\PythonProjectCELSIUS`. O registro Git foi reparado somente para a worktree comercial. Antes das mudanças desta continuação foi criado `E:\PythonProjectCELSIUS\Celsius-checkpoint-comercial-20261112-retomada`, com 24 arquivos verificados por SHA-256.

### Instalação e execução

- `scripts/setup-windows.ps1 -CheckOnly` passou com Python 3.11.15 e 3.12.13, ambos 64 bits. Isso não instala dependências nem prova execução nessas versões.
- Em Python 3.14.4, uma tentativa de `pip install --no-index --only-binary=:all: -r requirements.txt` em venv nova falhou porque o repositório local de wheels não contém `docker`. A falha está em `.tmp/instalacao-offline-20261112/instalacao.log`; não foram baixados pacotes nem modificado o ambiente principal. Outros pacotes ausentes podem existir: o resolvedor parou na primeira falta.
- Um conjunto de avaliação separado, derivado das dependências base e do extra web do `pyproject.toml`, mais `matplotlib`, `Pillow` e `pypdf` para o roteiro, foi instalado na venv isolada com wheels locais e `--no-index`; `pip check` e importações passaram. O `pypdf` foi acrescentado separadamente para os fixtures do benchmark. **Esse conjunto não é a instalação completa nem foi aprovado como pacote de distribuição.**
- No ambiente isolado, o roteiro real com GGUF e dados fictícios registrou os seis casos corretos, incluindo saldo 120→140→133, histórico, confirmação sem escrita silenciosa e imagem no chat. Entretanto, sem biblioteca WebSocket, o servidor emitiu avisos de upgrade não suportado e cinco `ConnectionResetError` no loop `web_server`; o navegador continuou pela consulta periódica. O sucesso dos casos não elimina a falha de transporte.

### Comparação do transporte

Nos ensaios idênticos `sem-websocket-1` e `sem-websocket-2`, cada navegador tentou três WebSockets e recebeu 404; houve respectivamente uma e duas exceções WinError 10054. Em `com-websocket-1` e `com-websocket-2`, uma cópia de `websockets 16.0` da venv já existente foi disponibilizada **apenas via PYTHONPATH no processo de teste**: um WebSocket abriu, recebeu respectivamente oito e sete quadros e não houve exceção ou erro de handshake. No roteiro completo `roteiro-com-websocket`, foram observados dois WebSockets, 45 quadros, seis casos corretos e nenhuma exceção registrada. A captura `stock_with_history.png` foi inspecionada. Essa comparação indica fortemente que a ausência do backend WebSocket causa as falhas reproduzidas no ambiente limpo; não prova a origem exata da ocorrência histórica de ui2.

`uvicorn` no extra web está declarado sem `websockets` ou `wsproto` em `pyproject.toml`, e o lock atual não inclui um backend. A cópia de teste não é wheel de distribuição e não fornece cadeia de origem ou lock de release. Não foi promovida nem copiada para a instalação do usuário. O wheelhouse local também não contém wheel `websockets` para Python 3.14; tentativa de resolver o conjunto completo com `uv --offline` falhou por dependências ausentes no cache. A correção sustentável exige declarar uma implementação compatível na fonte de verdade, sincronizar requisitos, gerar/verificar `pylock.toml` com artefatos de origem confiável e repetir instalação limpa. Isso não pode ser concluído usando somente os pacotes locais observados; nenhuma rede foi usada para preencher a lacuna. `sync_requirements.py --check` e `lock_requirements.py --check` permanecem aprovados para os manifestos **atuais**, sem alegar que incluam o backend ausente.

### Atalhos e recuperação

Os atalhos `Celsius.bat` e `Celsius Web.bat` da cópia comercial deixaram de apontar para a pasta principal: usam a própria pasta e exigem `.venv` nela, falhando com mensagem caso não exista. O atalho web usa localhost por padrão, permite LAN apenas com `--lan` e recusa abrir automaticamente qualquer serviço que já ocupe a porta 8790. Cinco testes Windows passaram, incluindo ausência de `.venv` e porta ocupada. A venv de avaliação sob `.tmp` não é instalada como `.venv` da distribuição. Para o demonstrador neste computador, use o comando da seção de roteiro com o Python explicitamente indicado; para retomar uma base, forneça o caminho atual da pasta `demo-estoque-*` com `--resume` após encerrar a instância que a usa.

O teste `test_commercial_security_recovery.py` e a regressão conjunta de 116 testes da etapa anterior verificaram isolamento entre duas contas, revogação e recuperação de uma cópia de dados sintéticos após encerramento do serviço. Isso não é um procedimento de backup durante gravações nem uma restauração integral de produção. Não houve instalação limpa de todo o produto, instalação em outro computador, auditoria de vulnerabilidades de dependências, correção do cancelamento nativo ou autorização de produção. Manter o fluxo restrito a demonstração supervisionada com dados fictícios. Próximo passo: obter os wheels necessários de forma autorizada, atualizar os manifestos e o lock por seus geradores e testar uma instalação limpa completa, incluindo WebSocket e GPU, antes de liberar um pacote.


## Continuação — 12/11/2026: backend WebSocket verificável na instalação comercial

Retomada via Desktop Commander na **worktree comercial isolada**
`E:\PythonProjectCELSIUS\Celsius-comercial-20261106`, branch
`codex/integracao-comercial-20261106`, sem mesclar na árvore principal.
A falha de transporte da instalação isolada já estava documentada: ausência
de um backend WebSocket na declaração das dependências do servidor Uvicorn.
Esta etapa corrige o **contrato de distribuição**, não a inferência do modelo.

- `pyproject.toml` passou a declarar `websockets>=16.0,<17.0` nos
  extras `web` e `all`. Os geradores atualizaram `requirements.in`,
  `requirements.txt` e `requirements-web.in`; o modo `--check` passou.
- `pylock.toml` foi regenerado com `pip lock` usando restrições
  construídas das versões anteriores: **148 versões preservadas, um único pacote
  novo**, `websockets 16.1.1`. A resolução irrestrita inicial tentaria
  atualizar 35 outros pacotes; **não foi promovida**. O lock final contém
  o hash SHA-256 do wheel oficial e o digest atualizado de `requirements.in`.
  `tools/lock_requirements.py --check` passou.
- O wheel `websockets-16.1.1-cp314-cp314-win_amd64.whl` foi obtido
  explicitamente do índice PyPI oficial; o SHA-256 baixado coincidiu
  com o do lock. A instalação ocorreu **somente** na venv de avaliação
  `.tmp/instalacao-offline-20261112/venv`, via wheelhouse local e
  `--no-index --no-deps`. `pip check` passou. O ambiente principal do
  Celsius não recebeu nenhuma instalação.
- `scripts/verify_websocket_backend.py` cria uma aplicação ASGI
  **inteiramente fictícia**, escutando apenas em `127.0.0.1` numa
  porta temporária. Na venv isolada, Uvicorn 0.54.0 com
  `websockets 16.1.1` completou o handshake e enviou a mensagem esperada:
  `WEBSOCKET_UPGRADE_OK backend=16.1.1 host=127.0.0.1`.
  O script encerra o processo temporário ao final e não consulta
  dados empresariais, modelo ou credenciais.
- `tests/test_websocket_backend_distribution.py` protege o manifesto,
  a presença do wheel com hash no lock e um handshake local verdadeiro.
  A bateria conjunta com `tests/test_windows_setup.py` concluiu
  **8/8 testes aprovados**, sem falhas. Não equivale a homologação
  do servidor completo nem a teste de cliente físico.

**Pendente / não aprovado:** a instalação integral e estritamente offline
de `requirements.txt` ainda exige wheels adicionais (a tentativa anterior
parou em `docker`). O lock gerado neste Windows/Python 3.14 contém um
wheel WebSocket para `cp314-win_amd64`; sua portabilidade para Python
3.11/3.12 e outras plataformas **não foi demonstrada**. Também não foram
repetidos nesta etapa os seis casos do roteiro comercial com GGUF, nem
validada a interrupção nativa Vulkan, o instalador para outro PC ou a
assinatura/publicação. Não houve commit, push, reinício da instalação
principal, alteração de banco de cliente, Plano ML ou NCM.

**Próximo gate:** concluir um wheelhouse íntegro e reproduzível para o
conjunto de distribuição, ensaiar instalação completa em venv descartável
incluindo WebSocket e backend nativo/GPU, repetir o roteiro comercial e
documentar as limitações de cancelamento. Aceite permanece restrito a
demonstração supervisionada com dados fictícios.

Evidências locais, manifestos anteriores e wheelhouse verificado:
`.tmp/websocket-dependency-20261112/`.

## Continuação — 12/11/2026: ensaio offline de 148 wheels e bloqueio nativo GPU

Execução retomada via Desktop Commander **somente** na worktree
`E:\PythonProjectCELSIUS\Celsius-comercial-20261106`, na branch
`codex/integracao-comercial-20261106`. São testes de distribuição,
sem alteração da instalação principal, de cadastros reais, de ML ou de NCM.

### Repetição do fluxo comercial com o backend WebSocket instalado

Na venv **isolada anterior** `.tmp/instalacao-offline-20261112/venv`,
agora com `websockets 16.1.1` instalado do wheel oficial com SHA-256
verificado, o mesmo benchmark de 6 casos foi repetido sem overlay
temporário de `PYTHONPATH`:

- 6/6 corretos: `model_cold`, `stock_read`,
  `stock_write_confirmation`, `stock_read_after_movement`,
  `stock_read_with_history` e `stock_pie_chart`.
- `demo_workflow=True`, `skip_cancel_probe=True`, dados fictícios,
  interface Chrome automatizada, backend GGUF real na Radeon RX 7600.
- Model cold ~27,166 s; consultas de estoque ~2,26–2,28 s;
  gráfico ~2,295 s, com polling de navegador incluído nos tempos.
  WebSocket: 2 conexões abertas, 46 quadros recebidos, 0 erros de socket;
  0 erros JS capturados. Execução terminou com código zero e
  `status=measured`; verificação individual confirmou os 6 casos.
  `status=measured` sozinho **não** é critério de sucesso.
- Evidência: `.tmp/instalacao-offline-20261112/roteiro-dependencia-fix-01/web.json`,
  `stock_with_history.png`, `demo_inventory_final.png` e log em
  `.tmp/websocket-dependency-20261112/roteiro-dependencia-fix-01.log`.

### Download e verificação offline, Windows/Python 3.14

Foi criado `scripts/audit_distribution_wheels.py`, que seleciona
wheels compatíveis com o Python/Windows atuais, confere SHA-256
streaming e **reprova** pacotes faltantes, adulterados ou sem
wheel compatível. A auditoria original do lock identificou 149
pacotes: **146 wheels verificados** do índice PyPI oficial
(812.710.240 bytes) e 3 sem wheel bloqueados:
`llama-cpp-python 0.3.36`, `odfpy 1.4.1`,
`openai-whisper 20250625`.

Os códigos-fonte (`sdist`) de `odfpy` e `openai-whisper` foram
baixados com SHA-256 idêntico ao lock e seus wheels locais
construídos com `pip wheel --no-deps --no-build-isolation`.
Esses dois wheels têm recibo de SHA-256 e proveniência de fonte em
`.tmp/websocket-dependency-20261112/local-built-provenance.json`,
mas **não** têm reprodução binária independente, portanto não
foram falsamente classificados como wheels oficiais do lock.

Uma nova venv Python 3.14.4 foi criada de zero em
`.tmp/websocket-dependency-20261112/clean-venv`; nela os **148
wheels** foram instalados de `wheelhouse` com `--no-index`,
`--no-deps`, `--require-hashes` e versões exatas no manifesto
`locked-148-wheels.txt`. Instalação código zero, **148/148
versões idênticas**, `pip check` sem requisitos quebrados.
Importações de `uvicorn`, `websockets 16.1.1`, `torch 2.14.1+cpu`,
`openpyxl 3.1.5`, `whisper`, `pypdf`, `odf` aprovadas.
`scripts/verify_websocket_backend.py` também aprovou upgrade e
resposta WebSocket real em localhost **nessa venv nova**.

**A venv nova não é uma instalação completa:** o pacote nativo
`llama-cpp-python` foi intencionalmente excluído.
O fato de `pip check` passar antes de instalar o projeto não
satisfaz o requisito de inferência GPU; `torch +cpu` também
não comprova Vulkan para GGUF.

### Gate nativo e limites

`scripts/check_commercial_gpu_binding.py` confronta a versão
instalada com o lock e verifica `llama_supports_gpu_offload()`.
Não declara aceite de modelo real nem liberação de produção.
Resultado comprovado:
- Venv nova: `blocked: llama_cpp_not_installed`.
- Ambiente principal consultado **somente para leitura**:
  `llama-cpp-python 0.3.35`, GPU offload verdadeiro e dispositivo
  Vulkan Radeon RX 7600 identificado; o **lock comercial exige
  0.3.36**, logo gate reprovado por `binding_version_mismatch`.
- `vswhere` encontrou Visual Studio Build Tools 18, mas **sem**
  `Microsoft.VisualStudio.Component.VC.Tools.x86.x64`; não há
  pasta MSVC, `cl.exe` nem `cmake.exe` no PATH observado.
  `VULKAN_SDK` ausente e nenhuma pasta do SDK encontrada nos
  locais usuais examinados. **Não** foi instalado compilador/SDK
  global nem compilado um novo binário nativo.

`tests/test_distribution_wheel_audit.py` (2 casos sintéticos) e
`tests/test_commercial_gpu_binding.py` (4 casos) protegem hashes,
pacote faltante, versão divergente e offload; os testes próprios
de WebSocket e preparação Windows continuam. Bateria desses quatro
arquivos: **14/14 aprovados**; a regressão mais ampla será registrada
separadamente. Os testes de componente não constituem aceite físico.

### Próximo gate seguro

1. Obter/buildar um `llama-cpp-python 0.3.36` compatível com
   Windows/Python 3.14 e Vulkan **em laboratório**, com cadeia de
   compilação/SDK confiável, hash, proveniência e rollback.
   Alternativamente, rever o pin somente com medição e
   justificativa documentadas; não copiar às cegas o binário atual.
2. Repetir instalação **completa** em venv descartável, testar
   versão + offload, carga GGUF, inferência real e o roteiro
   web com seis casos. Ensaiar interrupção/cancelamento nativo.
3. Verificar wheels para Python 3.11/3.12 e outro hardware,
   segurança da supply chain, instalador e assinatura.
   Ainda **não** liberar para cliente ou produção.

Arquivos, logs e checksums desta etapa:
`.tmp/websocket-dependency-20261112/`. Nenhum commit,
push, merge, reinício da instalação principal ou migração de
dados foi realizado nesta etapa.


**Regressão final desta continuação:** o conjunto de 7 arquivos
(`test_distribution_wheel_audit`, `test_commercial_gpu_binding`,
`test_websocket_backend_distribution`, `test_windows_setup`,
`test_module_access_ingress`, `test_turn_routing` e
`test_commercial_security_recovery`) concluiu em 12/11/2026 com
**272 testes aprovados, zero falhas, 3.960 avisos, 47,84 s**,
código de saída zero. Ruff lint/format para os seis arquivos de
script/testes novos, `sync_requirements.py --check`,
`lock_requirements.py --check` e `git diff --check` passaram.
Registro bruto: `.tmp/websocket-dependency-20261112/final_regression.log`.
Os 272 testes e o benchmark 6/6 são execuções distintas, não
somar suas contagens para alegar suíte completa.

## Continuação — 12/11/2026: wheel oficial Vulkan 0.3.36 e prova de inferência

O bloqueio anterior do binding nativo foi superado **no laboratório, não no
Celsius principal**. O projeto upstream oficial `abetlen/llama-cpp-python`
publicou em 01/10/2026 o release `v0.3.36-vulkan`, incluindo o wheel
`llama_cpp_python-0.3.36-py3-none-win_amd64.whl`, obtido pela URL
`https://github.com/abetlen/llama-cpp-python/releases/download/v0.3.36-vulkan/llama_cpp_python-0.3.36-py3-none-win_amd64.whl`.
A API oficial do GitHub forneceu SHA-256
`b3d58d70e9fa6216f3d1919bb6141a98eb22eb889e14a44d080dd250e969fab4`.
O hash do arquivo baixado (42.052.135 bytes) coincidiu exatamente.
A fonte PyPI `pylock.toml` continua intacta como lock de versão/sdist;
o wheel oficial Vulkan é fixado em
`tools/windows_vulkan_wheel.json` (sobreposição de distribuição Windows),
sem reescrever automaticamente o lock gerado pelo pip.

A instalação na venv anteriormente limpa
`.tmp/websocket-dependency-20261112/clean-venv` aprovou:
`llama-cpp-python==0.3.36`, `llama_supports_gpu_offload()==True`,
identificação `ggml_vulkan` da **AMD Radeon RX 7600**, gate
`scripts/check_commercial_gpu_binding.py` aprovado e
`pip check` sem dependências quebradas. Não foi instalado compilador,
Vulkan SDK nem qualquer componente novo na venv principal.

### GGUF real, dados fictícios, interface real

`scripts/benchmark_enterprise_firetest.py --stage web --run
--demo-workflow --skip-cancel-probe`, com os seis casos originais,
foi executado **na venv de 149 pacotes com o backend 0.3.36**.
O Qwen3 8B GGUF real foi carregado com `n_gpu_layers=-1`; os seis
casos foram individualmente corretos (6/6): modelo frio, leitura de
Estoque, confirmação sem mutação silenciosa, movimentação, histórico e
gráfico de pizza visível no chat. Duas conexões WebSocket, 46 quadros
recebidos, nenhum erro de WebSocket ou JavaScript capturado.
`status=measured` e código de saída zero; dados empresariais e conta
do navegador eram fictícios. Evidências:
`.tmp/websocket-dependency-20261112/roteiro-native-0336-clean/web.json`,
`stock_with_history.png` e `demo_inventory_final.png`.

### Roteiros de cancelamento separados

O primeiro ensaio web de cancelamento foi **inválido** por corrida de
inicialização do formulário de registro, antes de chegar a qualquer
requisição do modelo; reportou `runner_error`. O harness
`scripts/benchmark_enterprise_firetest.py` passou a aguardar a
resposta inicial a `/auth/me` e duas animações do navegador antes
de abrir o formulário. Na repetição o pedido de cancelamento HTTP 200
resultou em `cancelled` após **123,342 ms**, mas a telemetria mostrou
`tool_selection` em andamento e **nenhuma inferência nativa**.
Isso não demonstra interrupção Vulkan.

O protocolo direto anterior de cancelamento pré-primeiro-trecho foi
reexecutado no mesmo GGUF real, agora com `llama-cpp-python 0.3.36`,
apenas com texto sintético. Com cancelamento solicitado um segundo
após entrar na primeira leitura do stream, a execução retornou
`OperationCancelled` em **2.120,59 ms** desde a solicitação, sem
ter emitido primeiro trecho e com trava de inferência liberada.
A venv anterior (0.3.35) havia medido 18,16 s em outra execução;
são **amostras não equivalentes e não um SLA**. O ensaio não
distingue exatamente prefill de geração antes do primeiro trecho.
Evidência: `.tmp/comercial-cancel-prefill-0336/report.json` e
`.tmp/websocket-dependency-20261112/cancel-native-direct-0336.log`.
Não foi alterado o callback nativo ou a política de cancelamento.

### Manifesto de distribuição verificável

`scripts/prepare_commercial_wheel_manifest.py` gera em laboratório
`locked-149-wheels.txt` e `full-wheel-provenance.json`, verificando
os conteúdos de todos os 149 arquivos com SHA-256 antes de produzir
o manifesto offline: **146 wheels registrados no lock PyPI**,
**1 wheel Vulkan oficial fixado pelo hash de release** e
**2 wheels construídos localmente** (`odfpy`, `openai-whisper`)
com fontes sdist verificadas por hash e recibos de build.
A reprodução binária independente dos dois builds **não foi
demonstrada**. O script recusa URL/digest do wheel Vulkan divergentes,
arquivo adulterado, versão errada, fonte não verificada ou wheel ausente.
`tests/test_commercial_wheel_manifest.py` cobre a origem fixada,
adulteração e incompatibilidade; a bateria inicial de 9 testes
envolvendo o novo manifesto e gates existentes passou.

A matriz simulada de tags do conjunto de 149 wheels **já disponível**
para Windows é: Python 3.14 **149/149** compatíveis;
Python 3.12 **115/149** (34 faltando); Python 3.11 **114/149**
(35 faltando). Isso **não** indica impossibilidade de suportar
3.11/3.12 no futuro; faltam os artefatos correspondentes.
O manifesto de distribuição é para Windows x64/Python 3.14 e
não substitui auditoria de supply chain, testes em outro PC,
instalador assinado ou medição representativa de cancelamento.

A segunda instalação limpa a partir de **um único comando offline
com `--require-hashes` e os 149 wheels** foi iniciada em
`.tmp/websocket-dependency-20261112/release-candidate-venv`.
O resultado final deve ser registrado separadamente.


### Fechamento da etapa — segunda instalação integral offline confirmada

Uma **segunda venv vazia**, criada de zero sob
`.tmp/websocket-dependency-20261112/release-candidate-venv`,
recebeu os **149 pacotes em uma única invocação**:

`pip install --no-index --no-deps --only-binary=:all: --require-hashes
--find-links wheelhouse -r locked-149-wheels.txt`.

A instalação terminou com código zero, sem acessar índices externos.
O confronto das distribuições instaladas com `pylock.toml`,
normalizando nomes segundo PEP 503 (inclusive `pdfminer.six`),
confirmou **149/149 versões idênticas**. `pip check` não apontou
requisitos quebrados. `scripts/check_commercial_gpu_binding.py`
aprovou versão 0.3.36 + Vulkan na Radeon RX 7600 e
`scripts/verify_websocket_backend.py` aprovou WebSocket 16.1.1.
O primeiro confronto de nomes falhou **somente** por tratar
`pdfminer.six` e `pdfminer-six` como distintos; o teste
correto com `canonicalize_name` passou 149/149, sem reinstalar.

A **prova final de seis casos** foi repetida no Celsius Web
usando **essa segunda venv instalada em uma única operação**,
GGUF Qwen3 8B real com `n_gpu_layers=-1`, Chrome automatizado
e cadastro/Estoque fictícios. `web.json` confirmou:
`status=measured`, `cases_passed=6`, `cases_total=6`,
todos os casos individuais corretos, 2 conexões WebSocket,
45 quadros, zero erros de socket/JavaScript capturados,
`model_or_encoder_mocked=False`,
`production_data_modified=False` e
`same_inventory_before_human_approval=True`.
Saída do processo de benchmark: **0**.
Relatório: `.tmp/websocket-dependency-20261112/roteiro-one-shot-offline-149/web.json`.

A regressão integrada com os testes novos do manifesto e os testes
de roteamento, permissões, recuperação, Windows e WebSocket concluiu
**275 testes aprovados, zero falhas e 4.181 avisos**.
Ruff `check` e `format --check` passaram; verificação do
manifesto oficial de dependências e da fonte de lock segue aprovada.
Logs: `.tmp/websocket-dependency-20261112/full_149_regression.log` e
`release-candidate-install.log`.

**Estado:** o gate de instalação completa offline + backend Vulkan
+ roteiro empresarial sintético no Windows 11/Python 3.14 foi
aprovado neste único computador. Isto **não constitui homologação
comercial em outros PCs**: dependências 3.11/3.12 continuam
incompletas; os dois wheels construídos localmente não passaram
por reprodução binária independente; faltam auditoria de
vulnerabilidades, assinatura do instalador, política de atualização
e backup de produção; cancelamento nativo tem apenas amostra direta
2,12 s e permanece sem limite máximo certificado. Não alterar
`llama-cpp-python` da instalação principal com base neste ensaio,
nem liberar cliente sem os gates restantes.


## Continuação de segurança — 12/11/2026: pypdf e PRs

A auditoria pip-audit da instalação comercial reportou inicialmente 13 ocorrências de vulnerabilidades em 3 pacotes: pypdf 6.21.3 (3 CVEs, correção indicada em 6.21.4), pip 26.0.1 (8 ocorrências, incluindo duplicatas) e diskcache 5.6.3 (2 ocorrências duplicadas, sem versão corrigida indicada).

A dependência pypdf passou a exigir >=6.21.4,<7.0 nos extras de documentos e completos. requirements.in, requirements.txt, requirements-web.in e pylock.toml foram regenerados; 148 versões anteriores foram preservadas e somente pypdf subiu de 6.21.3 para 6.21.4. O wheel oficial pypdf-6.21.4-py3-none-any.whl foi obtido do PyPI e o SHA-256 33e4fb41ca352810eb4e9838aa0d82d6888a5f8bf682f43e99cce5faa666255c coincidiu com o lock. O manifesto offline foi regenerado após verificação dos 149 artefatos.

Na venv comercial descartável, pypdf foi atualizado offline com hashes fixos; 149/149 versões correspondem ao lock, pip check passou, a geração e leitura de PDF sintético por PdfWriter/PdfReader funcionou, e o backend Vulkan 0.3.36 continuou detectando a Radeon RX 7600. A regressão selecionada aprovou 276 testes sem falhas; Ruff, sync_requirements.py --check e lock_requirements.py --check passaram. A regressão foi executada na venv de desenvolvimento; o smoke test PDF usou efetivamente pypdf 6.21.4 na venv isolada.

A auditoria pip-audit posterior encontrou 10 ocorrências em 2 pacotes: pip 26.0.1 (8) e diskcache 5.6.3 (2), com entradas duplicadas. Não reportou pypdf vulnerável. Estes 10 registros não são 10 CVEs distintos. O pip exige revisão da política de atualização da ferramenta de instalação; diskcache não possui versão corrigida indicada na auditoria. O gate de produção continua BLOQUEADO até análise desses riscos e das demais exigências de distribuição.

PRs de integração: segurança Pillow #17, branch fix/security-pillow-13 (4 arquivos, 146 versões preservadas); comercial em rascunho #18, baseado em agent/consolida-web-seguranca (#16) para evitar merge direto de centenas de arquivos na main. A main permanece inalterada.

Evidências: .tmp/websocket-dependency-20261112/pypdf-security/.
Sem alteração nos dados reais, na instalação principal, no Plano ML ou no NCM.


## Continuação — 12/11/2026: bootstrap seguro de pip e risco residual diskcache

Após atualizar pypdf 6.21.4, a auditoria do ambiente isolado indicava
10 ocorrências em dois pacotes, incluindo duplicatas: pip 26.0.1
(8 ocorrências) e diskcache 5.6.3 (2 ocorrências do mesmo advisory).

Foi obtido o wheel oficial pip-26.3-py3-none-any.whl no PyPI e confirmado
o SHA-256 contra os metadados publicados do próprio PyPI:
f3b60b20ffaadd4415ed7957212a38ac63fa4c5fa375bd0f4a797777940fad13.
O arquivo foi adicionado SOMENTE ao wheelhouse isolado e aplicado na
release-candidate-venv com --no-index, --no-deps, --only-binary=:all: e
--require-hashes. pip 26.3 instalado; pip check sem requisitos quebrados;
149/149 versões das bibliotecas continuam idênticas ao pylock.toml.

tools/windows_pip_bootstrap.json fixa versão, hash e URL oficial;
scripts/prepare_commercial_wheel_manifest.py agora verifica a presença
e o conteúdo SHA-256 do wheel pip e gera separadamente:
- bootstrap-pip-hashed.txt: uma única dependência, pip==26.3, com hash;
- locked-149-wheels.txt: as 149 bibliotecas existentes;
- full-wheel-provenance.json: recibo de ambos, distinguindo bootstrap
  do runtime, sem promover a distribuição a produção.

Ordem de instalação em laboratório novo, apontando para o wheelhouse
local (sem internet):
1. python -m pip install --no-index --no-deps --only-binary=:all:
   --require-hashes --find-links wheelhouse -r bootstrap-pip-hashed.txt
2. python -m pip install --no-index --no-deps --only-binary=:all:
   --require-hashes --find-links wheelhouse -r locked-149-wheels.txt
3. python -m pip check; scripts/check_commercial_gpu_binding.py;
   scripts/verify_websocket_backend.py e roteiro empresarial com dados
   fictícios, após validar hardware e plataforma.
A execução do bootstrap do passo 1 foi efetivamente aprovada na venv
isolada já instalada; um terceiro teste de instalação integral de
zero com essa ordem não foi realizado nesta etapa.

Na repetição do pip-audit, restaram apenas duas entradas de
PYSEC-2026-2447 para diskcache 5.6.3. O aviso alerta para o uso
de pickle em cache controlado por atacante. diskcache é dependência
de llama-cpp-python 0.3.36 e aparece no código upstream de
LlamaDiskCache, mas não foram identificadas chamadas diretas a
diskcache, LlamaDiskCache ou set_cache no código próprio
ai/, core/ e workers/. Isso reduz a superfície observada, não
constitui prova de ausência de exploração em todas as execuções:
a biblioteca permanece instalada e sem versão corrigida indicada.
O bloqueio de segurança de produção segue aberto até haver mitigação
verificável (isolamento de diretório, revisão de acessos, possível
substituição/correção upstream, testes adversariais e decisão registrada).

tests/test_commercial_pip_bootstrap.py verifica metadata fixa,
adulteração e artefato ausente; testes de distribuição, backend e Windows:
21/21 aprovados. O bootstrap, a instalação de 149 pacotes e a
auditoria de risco não alteraram a venv principal, os dados de
clientes, Plano ML ou NCM. A distribuição segue NÃO HOMOLOGADA.


## Continuação de segurança — prevenção de novos usos de diskcache

Em 12/11/2026 o audit offline de pip 26.3 e as 149 dependências da
release-candidate-venv apontou somente o advisory PYSEC-2026-2447 /
CVE-2025-69872 de diskcache 5.6.3, duplicado no relatório. Não há
versão corrigida indicada. O vetor descrito exige que um atacante
tenha acesso de escrita ao diretório de cache que será lido por
deserialização via pickle; não implica execução arbitrária só por
importar a biblioteca.

A dependência permanece instalada por llama-cpp-python 0.3.36, cuja
implementação opcional LlamaDiskCache utiliza diskcache.Cache.
O código próprio examinado nos pacotes ai/, core/ e workers/ não
chama set_cache(), não referencia LlamaDiskCache e não importa
diskcache. O teste tests/test_diskcache_security_boundary.py
passou e registra essa restrição de maneira verificável por AST;
o segundo caso de teste demonstrou que novos imports, referências
e chamadas de set_cache() seriam detectados.

Esse teste é controle preventivo limitado sobre a árvore de código
próprio, não scanner geral de execução dinâmica nem correção da
biblioteca de terceiro. Não aceitar o risco para produção sem
isolar diretórios e permissões, revisar eventuais plugins e
alternativas de cache, acompanhar correção upstream e executar
testes de segurança apropriados. O gate de release continua
BLOQUEADO e nenhuma configuração de cache, peso GGUF,
dado empresarial, Plano ML ou NCM foi alterada nesta etapa.


## Continuação — 12/11/2026: terceira instalação do zero com pip 26.3

Uma terceira venv DESCARTAVEL foi criada do zero em:
.tmp/websocket-dependency-20261112/clean-bootstrap263-venv
usando Python 3.14.4 no Windows. Nenhum dos ambientes de execucao
do Celsius principal, Plano ML ou NCM foi alterado.

Passos executados, sem indice de pacotes e apenas com artefatos ja
presentes no wheelhouse local:
1. python -m venv em um caminho novo e anteriormente inexistente;
2. instalar bootstrap-pip-hashed.txt com --no-index --no-deps,
   --only-binary=:all:, --require-hashes e --find-links wheelhouse.
   Resultado: pip 26.3, wheel e SHA-256 verificados.
3. instalar locked-149-wheels.txt com as mesmas restricoes offline;
4. comparar as 149 versoes efetivamente instaladas com pylock.toml.
   Resultado: 149/149 versoes exatas, nenhuma divergencia.
5. pip check: "No broken requirements found".
6. check_commercial_gpu_binding.py: status candidate_gpu_capable,
   backend llama-cpp-python 0.3.36, AMD Radeon RX 7600 detectada.
   Isto verifica a capacidade de offload, NAO inferencia real nessa venv.
7. verify_websocket_backend.py: WEBSOCKET_UPGRADE_OK (16.1.1,
   host loopback 127.0.0.1).
8. pypdf 6.21.4 PdfWriter/PdfReader: roundtrip sintetico aprovado.

Uma auditoria independente sobre o site-packages dessa venv
identificou somente diskcache 5.6.3, PYSEC-2026-2447,
repetido duas vezes no relatorio. pip 26.3 e pypdf 6.21.4
nao foram sinalizados. O controle de risco residual continua
ABERTO e bloqueia release em producao.

Evidencias locais (nao incluir binarios ou dados em Git):
.tmp/websocket-dependency-20261112/bootstrap263-proof/install-pip.log
.tmp/websocket-dependency-20261112/bootstrap263-proof/install-runtime.log
.tmp/websocket-dependency-20261112/bootstrap263-proof/gpu.log
.tmp/websocket-dependency-20261112/bootstrap263-proof/websocket.log
.tmp/websocket-dependency-20261112/bootstrap263-proof/fresh_security_audit.json

### CI complementar de fonte comercial

.github/workflows/commercial-source-gates.yml testa a branch
codex/integracao-comercial-20261106 em Windows e Linux usando Python
3.11, 3.12 e 3.14. Nao instala bibliotecas do Celsius, pesos ou
modelos. Usa apenas unittest/stdlib para verificar lock, SHA-256,
pinos de seguranca, provenance/metadata e ausencia de ativacao de
diskcache em ai/core/workers, alem dos validadores de requisitos e
compilacao da arvore Python. Na maquina local, os quatro testes de
fonte, sync, lock e compilacao passaram nas tres versoes de Python
citadas (12 verificacoes unittest aprovadas ao todo). A execucao em
GitHub Actions e evidencia separada: so declarar runners aprovados
quando os jobs remotos terminarem. Este CI NAO substitui a suite
principal, ensaios Vulkan reais, validacao das 149 wheels em outras
versoes de Python ou auditoria de dependencias. Sem homologacao.


### Lacunas de wheels para Windows Python 3.11/3.12

Foi criada a ferramenta somente-leitura
scripts/audit_commercial_wheel_matrix.py, com tres testes
sinteticos de tags e rejeicao de links simbolicos. A ferramenta
cruza as 149 versoes do pylock.toml com os filenames e tags PEP
427 dos wheels presentes e emite JSON. Esta analise NAO valida
SHA-256, compatibilidade de bibliotecas instaladas, roda modelos
ou homologa o funcionamento de outros Python.

Comando de reproducao (na copia comercial, Python com packaging):
python scripts/audit_commercial_wheel_matrix.py --wheelhouse
.tmp/websocket-dependency-20261112/wheelhouse --output
.tmp/websocket-dependency-20261112/bootstrap263-proof/windows-python-wheel-matrix.json

Resultado observado no Windows AMD64 (12/11/2026):
- Python 3.11: 114/149 wheels com tags compativeis, 35 faltantes;
- Python 3.12: 115/149 wheels com tags compativeis, 34 faltantes;
- Python 3.14: 149/149 com tags compativeis, 0 faltantes.

Os gaps 3.11 e 3.12 concentram bibliotecas compiladas (torch,
numpy, scipy, pydantic-core, onnxruntime e outras). A comparacao
nao autoriza instalar os 149 wheels cp314 em outras versoes de
Python, nem garante a validade dos hashes das alternativas
ainda nao fornecidas. A distribuicao para Python 3.11/3.12
permanece BLOQUEADA ate obtencao de wheels por plataforma,
manifestos separados com SHA-256 e reproducao offline do zero
nos interpretes alvo, seguida de ensaios reais com hardware.


## Continuação — 12/11/2026: bloqueio de cache inesperado no carregamento Llama

A revisão do binding Vulkan 0.3.36, instalado apenas na venv comercial
descartável, confirmou que o construtor oficial da classe Llama inicializa
cache=None. O cache de conclusão opcional LlamaDiskCache usa diskcache;
a dependência diskcache 5.6.3 segue sinalizada por PYSEC-2026-2447,
sem versão corrigida indicada pelo relatório local.

Além do teste estático existente tests/test_diskcache_security_boundary.py,
o módulo core/llama_cpp.py passou a exigir, em _start_unlocked, que
a instância nativa recém-construída não tenha cache de inferência
ativado. A checagem ocorre depois da tentativa de inicialização GPU
e de qualquer fallback CPU, antes de expor o modelo a solicitações.
Se houver cache, o carregamento falha explicitamente, tenta liberar
o recurso nativo e não marca a instância como pronta. A falha de
liberação também não autoriza a inferência. Não foram criados
diretórios de cache, carregados arquivos serializados nem usados
dados empresariais reais.

Novos testes em tests/test_llama_warmup.py verificam:
- Aceitação de instâncias com cache=None ou sem atributo cache;
- Recusa de cache inesperado com chamada de close();
- Recusa mesmo quando close() falha;
- Recusa no caminho integrado do LlamaManager antes da inferência,
  com modelo sintético e verificação de estado _llm=None/_started=False.

Limite de segurança: é um guard em tempo de carregamento e uma
restrição estática ao uso de cache pelo código próprio, NÃO uma
correção do diskcache upstream nem uma política contra alterações
externas após o carregamento. A distribuição continua BLOQUEADA.
A prova funcional com GGUF/Vulkan nesta atualização deve ser
registrada separadamente quando houver recursos isolados seguros.


## Continuação — 12/11/2026: bloqueio de cache adicionado após o carregamento

O controle anterior em `_start_unlocked` detectava somente um cache de
inferência já anexado durante a construção do backend. O novo método
`LlamaManager._ensure_uncached_before_inference_unlocked` verifica, sob
o lock de inferência, que o backend ainda não possui cache proibido
antes de cada chamada de chat, conclusão textual e contagem de tokens.
O aquecimento assíncrono também passa pelo mesmo gate.

Ao encontrar um cache inesperado, o controle existente tenta fechar
a instância nativa e lança uma falha explícita. O gerente invalida
suas referências e o estado de modelo carregado, sem tentar fechar
a mesma instância duas vezes, inclusive se `close()` lançar exceção.
Nenhuma resposta deve ser produzida pelo caminho de inferência após
essa detecção. A leitura do modelo e os dados reais não foram
alterados por essa implementação.

Regressões sintéticas adicionais simulam cache anexado *após*
o carregamento, fechamento normal e com exceção, três pontos de
entrada (chat, conclusão textual, contagem de tokens) e warm-up
assíncrono. A suíte dirigida de segurança/cache passou com
**41 testes**; Ruff e formatação passaram.

**Limites:** a checagem protege os pontos de entrada do Celsius, não
impede mutação concorrente fora do lock por extensões não confiáveis,
não remove a dependência vulnerável `diskcache 5.6.3`, não corrige
a CVE-2025-69872 e não comprova proteção completa de cache de terceiros.
A distribuição comercial segue BLOQUEADA. A falha de inicialização
dos jobs de GitHub Actions por faturamento/limite não deve ser
interpretada como resultado de testes; o CI do commit deverá ser
avaliado após a liberação da conta. O gate de segurança permanece
aberto até revisão da dependência e validação independente.


### Gate de fonte complementar (sem dependências de inferência)

O contrato `commercial_ci/test_source_contracts.py` passou a examinar a
AST de `core/llama_cpp.py` e exigir o gate de cache nas quatro rotas
de trabalho (chat, texto, tokens e warm-up), antes da primeira chamada
nativa, além de confirmar a invalidação do estado após rejeição.
Foram **5/5 contratos de fonte aprovados localmente**, incluindo esse
novo verificador, com Ruff e compilação aprovados. O teste é estático:
não substitui a regressão de runtime, não executa GGUF e não prova
segurança de uma dependência de terceiros. A nova rodada no GitHub
Actions ainda depende de liberação do serviço de CI da conta.
