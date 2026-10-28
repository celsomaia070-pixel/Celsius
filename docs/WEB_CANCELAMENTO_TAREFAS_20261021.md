# Cancelamento explícito de tarefas — P0.W18

Em 21/10/2026, a correção foi incorporada à versão web local. Cancelar uma tarefa fecha seu controle persistido, inclusive em checkpoints antigos; o executor consulta esse fechamento antes da etapa seguinte e durante respostas cooperativas. Cancelar uma tarefa concluída ou com falha preserva seu resultado.

O defeito foi reproduzido em tarefas legadas sem autorização registrada: a API aceitava o cancelamento, mas uma gravação posterior do executor reabria o estado e a segunda leitura fictícia acontecia. Tarefas novas de usuários autenticados já exigiam acesso explícito independentemente da flag de rollout. Essa distinção foi preservada.

## Alteração

`AgentTaskStore.request_cancel` lê e atualiza o checkpoint na mesma transação `BEGIN IMMEDIATE`, usando o helper SQLite existente e o escopo autorizado. O fechamento impede uma gravação atrasada de restaurar `running`. A chamada de modelo recebe o controle da sessão também no caminho legado; a checagem entre ferramentas respeita o fechamento em ambos os caminhos. O comando de cancelamento no chat usa a mesma operação.

A API acrescenta `status` e `cancel_requested`, com mensagem que distingue pedido aceito de parada efetiva. Uma chamada já iniciada pode terminar. Seu resultado fica registrado; o cancelamento impede avançar à próxima etapa. O código não mata threads nem desfaz efeitos já produzidos.

Interromper apenas a resposta continua permitindo a retomada explícita de tarefas legadas, conforme o contrato anterior. Cancelar explicitamente a tarefa fecha uma posterior tentativa de `RETOMAR`. Não houve alteração de schema, permissões, defaults ou modelos.

## Evidências

[Resultados e hashes](../output/platform_web_task_cancel_20261021/P0.W18_results.json), [patch isolado](../output/platform_web_task_cancel_20261021/P0.W18.patch), [ensaio reproduzível](../scripts/benchmark_web_task_cancel.py) e [testes](../tests/test_task_cancel_control.py).

Os 14 casos novos produziram **13 falhas e um controle aprovado** antes da correção. A candidata e a versão incorporada passaram em **260 regressões**, incluindo autorizações, retomada após interromper a resposta, escopos e tarefas. Mypy passou nos **175 arquivos**. Ruff e formatação passaram nos cinco arquivos do incremento; a verificação reversa do patch passou sem aplicar a reversão.

O Chrome local passou nas **20 verificações** finais, com HTTP real, três contextos de navegador e dados fictícios:

| Caso controlado | Antes | Depois |
| --- | --- | --- |
| Resposta cooperativa, liberação artificial após 2 s | leitura posterior executada; checkpoint `completed` | nenhuma leitura posterior; checkpoint `cancelled`; terminal observado em **375,036 ms** |
| Leitura sem checkpoint interno, liberação após 2 s | duas leituras executadas | primeira leitura preservada, segunda bloqueada; terminal observado em **2.206,901 ms** |
| Cancelar tarefa autenticada já concluída | resultado/estado alterados | registro completo preservado |

As confirmações HTTP finais levaram **20,2 ms** e **11,8 ms**. O controle de saúde em outro contexto ficou em **5,6 ms**. Os valores descrevem este ensaio, sem garantia geral de latência. Os testes também cobrem concorrência com conclusão transacional, rollback, idempotência e recusa de escopo incorreto; uma segunda conta não pôde cancelar a tarefa autenticada.

Na leitura opaca, a resposta de transporte do chat terminou como `completed`, entregando o relato de interrupção, enquanto o checkpoint de negócio permaneceu `cancelled`. Os dois estados estão registrados separadamente. Não se apresenta esse caso como unificação completa dos estados de chat e tarefa.

## Limites e regressão geral

O ensaio usou um respondedor roteirizado e ferramentas de leitura fictícias, sem inferência GGUF/encoder, dados reais ou efeitos empresariais. As fases legadas aconteceram antes de registrar contas na instância descartável, respeitando a restrição real de pareamento. A instalação comercial não teve autenticação flexibilizada.

A regressão geral W18 foi iniciada em `output/platform_web_post_task_cancel_20261021`, com UI e restante em processos separados. A aprovação depende dos XMLs, códigos de saída, união exata dos testes selecionados e cobertura combinada; consultar a consolidação quando disponível. A ocorrência nativa intermitente do Qt em processo único continua pendente.

Para reverter, revisar `git apply --reverse --check output/platform_web_task_cancel_20261021/P0.W18.patch`, retirar apenas este incremento e acompanhar os 14 casos do novo contrato. Preservar as alterações anteriores nos arquivos compartilhados. Nenhuma fase P0–P9 foi globalmente concluída.
