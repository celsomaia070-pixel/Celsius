# Continuidade — Celsius web

Estado em 21/10/2026. A versão comercial prioritária é a web, com processamento local. Não houve publicação, migração, mudança de permissões ou ativação de flags experimentais.

W14 permite solicitar interrupção documental antes da persistência e distingue pedido aceito de parada efetiva. W15 acrescenta checkpoints de CPU: parada observada depois da primeira camada real do encoder caiu de 33,3 s para 233 ms; equivalência dos vetores ensaiados foi exata. W16 limita o DOM da biblioteca a 50 entradas por página, mantendo busca e contadores do catálogo completo; foram percorridas 5.000 entradas fictícias, além de tela móvel e revalidação com PDF/encoder reais.

W17 agrupou consultas simultâneas do catálogo: rajadas de vinte passaram a duas, uma por vez, e o controle no navegador caiu de aproximadamente 2,3 s para 7–9 ms no replay. Limite de espera e aborto ao sair preservam o catálogo anterior, inclusive quando o corpo JSON é interrompido. São dados fictícios, sem homologação universal.

Regressões direcionadas: W14 **291**, W15 **310**, W16 **34**, W17 **36** aprovadas. Detalhes, limites e patches estão nos relatórios ligados no [plano atualizado](PLANO_EVOLUCAO_CELSIUS_PLATFORM.md). Nenhuma fase P0–P9 foi globalmente concluída.

A última suíte geral aprovada em processo único é W14: **4.228 aprovados/3 ignorados/58 desmarcados**, cobertura de **78,65%**. A execução única W15 abortou em eventos Qt; o log foi preservado. A ocorrência é intermitente e sua causa não foi demonstrada. Uma candidata de preparação de janelas parciais também abortou em cópias isoladas; não foi incorporada.

A regressão W17 passou em dois processos: `test_ui.py` e todos os demais testes, com os mesmos filtros. UI: **71 aprovados/2 ignorados**; restante: **4.168 aprovados/1 ignorado/58 desmarcados**. Total: **4.239 aprovados/3 ignorados**, sem falhas/erros e cobertura combinada **78,66%**. A consolidação em `output/platform_web_post_catalog_requests_final_20261021/results_partitioned.json` confirmou saídas dos processos, união exata dos **4.242 selecionados**, ausência de omissões/duplicações e gate de cobertura de 50%. Essa execução não resolve a ocorrência nativa em processo único e precede os novos casos W18.

Para continuar, consultar `results_partitioned.json` e os relatórios W15–W17. Os geradores de consolidação exigem XMLs, manifests, saídas de processo confirmadas e cobertura combinada; não devem ser tratados como aprovação antecipada. A primeira regressão W17 foi interrompida para corrigir o caso adicional de corpo JSON; sua pasta não é a consolidação final.

W18 incorporado: tarefas legadas podiam continuar depois de a API aceitar cancelamento; o teste reproduziu uma segunda ferramenta fictícia e reabertura do estado. Fechamento transacional, controles do modelo e fronteiras de ferramenta passaram **260 regressões**, mypy em 175 arquivos e **20/20 controles no Chrome**. Parada cooperativa observada em 375 ms; uma chamada opaca termina a operação atual, preserva seu resultado e bloqueia a seguinte. Cancelar tarefas já concluídas preserva o registro. A simples interrupção da resposta legada continua retomável. Relatório `WEB_CANCELAMENTO_TAREFAS_20261021.md`; evidências e patch congelados em `output/platform_web_task_cancel_20261021`. A regressão geral W18 está em execução em `output/platform_web_post_task_cancel_20261021`, lançada por `.tmp/run_w18_partition.py`; backend sessão 36333, coleta 92671, UI já com saída zero. Consolidar somente após confirmar todos os processos, XMLs, escopo e cobertura. Não regenerar patches históricos a partir de fontes futuras.

Preservar a árvore de trabalho anterior e os arquivos pessoais não relacionados; não fazer reset, limpeza ou inclusão indiscriminada em commits. Patches históricos W14 e anteriores já estão congelados: não regenerá-los lendo fontes posteriores. Reversões seguem a ordem inversa quando compartilham contexto.

Pendências conhecidas: falha nativa Qt; recuperação de jobs documentais após reiniciar o processo; resposta HTTP do catálogo ainda integral; custo de indexação de PDFs extensos; latência do catálogo com índice real sob concorrência e medição confiável de VRAM. Não apresentar ensaios de metadados como ingestão de milhares de PDFs ou homologação empresarial.

Diagnóstico seguinte: a queda controlada de um subprocesso exclusivamente sintético reproduziu um registro documental `Processando` com `processing=null` numa nova instância, preservando o original por SHA-256. Evidência em `output/platform_document_process_crash_20261021/probe.json`; limites e critérios em `DIAGNOSTICO_RECUPERACAO_DOCUMENTAL_20261021.md`. Nenhuma correção W19 foi aplicada. Não inferir abandono só pela ausência em `_jobs`, nem reenfileirar sem revalidar posse e acesso.

Candidata posterior, ainda isolada: `revokeWorkAutonomy` no navegador ignora o novo status retornado pela API e marca a tarefa cancelada mesmo quando a conclusão venceu a corrida. Antes: cinco falhas/um controle em seis casos de VM; candidata: seis aprovados. Funções congeladas em `output/platform_web_revoke_cancel_20261021/revoke.before.js` e `revoke.candidate.js`; harness `.tmp/revoke_candidate.test.cjs`, usar `CELSIUS_REVOKE_SOURCE` com o caminho correspondente. Logs válidos `before_fixed.log`/`candidate_fixed.log`; primeiros logs são erro de invocação do harness. Nenhuma mudança foi aplicada ao app.js. Próximo passo: integração isolada, navegador real e regressões direcionadas; não regenerar W17.

## Continuidade registrada — revogação de autonomia no navegador (21/10/2026)

Após W18, a função `revokeWorkAutonomy` em `core/web_api/static/app.js` passou a considerar o status devolvido por `POST /agents/tasks/{id}/cancel`. Antes, marcava `cancelled` mesmo se a tarefa tivesse concluído ou falhado durante a disputa. Agora preserva `completed`/`failed`, respeita `cancelled` quando informado e exibe a mensagem real da API (cancelamento solicitado não equivale a parada já efetiva). Falha de comunicação não inventa estado terminal. Sem tarefa, não anuncia interrupção de worker. A revogação local das preferências continua imediata. `index.html` recebeu versão nova no `app.js` para invalidar cache do navegador.

Regressão criada: `tests/js/work_autonomy_revoke.test.cjs`, extraindo a função da fonte real. Testes dirigidos Node com dois grupos documentais: **20/20 aprovados**. Backend: `tests/test_task_cancel_control.py`, `test_web_api.py`, `test_web_api_server.py`, `test_agent_tasks.py`, `test_web_appearance.py`: **84 aprovados, 17 desmarcados** (`-m 'not slow and not integration'`). `node --check app.js` aprovado. A bateria completa Node exibiu **90 aprovados/9 falhas** em `tests/js/agenda.test.cjs` por `ReferenceError: sessionStorage is not defined` no harness VM; esta pendência não foi corrigida nem mascarada. Não foi executado navegador real para este incremento.

A regressão particionada geral W18 anterior **não foi concluída**: backend parou no log em ~46%, sem `backend/tests.xml` nem `backend/process.json`; UI e coleta têm código zero, porém sem consolidação geral válida. Não declarar W18 globalmente homologada. Reexecutar apenas em novas pastas para preservar evidências anteriores. A recuperação após queda de processo documental segue como próxima fase estrutural, exigindo posse durável/revalidação antes de qualquer retry, conforme `DIAGNOSTICO_RECUPERACAO_DOCUMENTAL_20261021.md`. Nenhum backup, banco de usuário, modelo, flag, commit ou publicação foi alterado por esta continuação.
\n## 21/10/2026 - Continuidade testes da agenda\nO harness tests/js/agenda.test.cjs passou a simular sessionStorage.getItem/removeItem, como ja simula localStorage. Essa modificacao e apenas de teste; nao mexe na funcionalidade de agenda nem em dados. Bateria Node em output/platform_web_agenda_harness_20261021/node_tests.log; codigo de saida: 1. Investigar falhas restantes se houver; nao declarar homologacao global P0.\n

Complemento do harness: mocks inertes para desligamento do Jarvis/voz e sincronizacao de autonomia durante logout. Bateria final em output/platform_web_agenda_harness_20261021/node_tests_final.log, exit=0. Permanecem testes de navegador real, W18 geral e W19 de recuperacao documental pendentes.


## Fechamento do incremento P0.W19.1 — 21/10/2026

Confirmada entrega **somente de visibilidade**, sem recuperação/reprocessamento automático. O serviço acrescentou `processing_unconfirmed` para registros gerenciados persistidos como `Processando` sem job observável nesta instância. O navegador alerta sobre situação incerta, não reinicia nem oferece reindexação enquanto `Processando`, não reusa job local obsoleto e reconsulta catálogo antes de aceitar novo evento de job como confirmação. Fonte persistida e índice anterior intocados.

Bateria final em `output/platform_web_w191_visibility_20261021`: **79 testes Python aprovados** (inclui três novos: leitura em duas instâncias, registro pendente sem job e isolamento entre contas; 4.806 avisos não auditados), **102 testes Node aprovados**, Ruff, formatação, sintaxe JavaScript e diff sem erros. Prova de queda com filho exclusivamente sintético em `output/platform_document_process_crash_w191_20261021/probe.json`: original preservado, `status=Processando`, `processing=null`, `processing_unconfirmed=true`. Não encerrou processos reais.

Relatório: `docs/WEB_ESTADO_DOCUMENTO_NAO_CONFIRMADO_20261021.md`. Próximo: W19.2, **posse durável e coordenação entre processos** para distinguir abandono real de trabalho ativo antes de implementar recuperação autorizada. Faltam navegador real, regressão geral W18, CI remoto e homologação P0–P9; não afirmar essas aprovações. Nenhum commit, publicação, migração, download de modelo, mudança de ACL ou ativação de cache experimental ocorreu.

## W19.2 - Infraestrutura inicial isolada

Criado `core/document_job_ownership.py` e regressões `tests/test_document_job_ownership.py`. Metadados duraveis e lock de SO bloqueiam dupla posse entre participantes, conservam registro ativo apos queda e recusam retomada implicita. Nao acoplar a workers nem reprocessar com base em PID/tempo. Contrato e limites em `docs/W192_OWNERSHIP_INFRASTRUCTURE_20261021.md`. Nao alterar dados reais ou estado dos jobs existentes.



## Avanço incremental W19.2 — reindexação experimental protegida

Implementado em `core/documents.py` o argumento interno opt-in `durable_reindex_ownership=False`, mantendo comportamento normal desligado. Com opt-in no laboratório, o serviço obtém posse exclusiva antes da mudança de estado do job de reindexação, retém lock até o terminal, libera no cancelamento em fila e compara SHA-256 da origem admitida com bytes reais antes da extração. Disputa entre duas instâncias, stale claims e mutação da fonte são tratadas fail-closed.

Infraestrutura persistente em `core/document_job_ownership.py`; novos testes em `tests/test_document_reindex_ownership.py`. Registros em `docs/W192_REINDEX_OPTIN_20261021.md`, `docs/W192_OWNERSHIP_INFRASTRUCTURE_20261021.md` e `output/platform_w192_optin_reindex_20261021`. Rodada final: 89/89 Python, 102/102 JS; Ruff e formatação aprovados; avisos Python não auditados. Nenhuma flag de produção, upload/reindex comercial, rollout, banco real ou commit foi alterado. W19.2 e P0 permanecem em validação.

Próximo: proteger atomicamente admissão de upload/mesmo nome e importação, adicionar fencing no ponto exato de persistência do vetor, exercitar rollover/crash em dois processos, recuperação explícita autorizada e regressão real em navegador/CI antes de qualquer ativação.

## W19.2 — proteção experimental de todas as portas públicas documentais

Admissão por conta/nome/ID na versão opt-in, com SHA-256, claim durável e conferência antes do commit. Upload e reindexação concorrentes do mesmo arquivo agora são recusados antes de sobrescrever a origem; importação protegida reaproveita upload + aguarda fim confirmado. Queda controlada em subprocesso deixa original intacto e impede reentrada; contas distintas mantêm isolamento. Consulte `docs/W192_ADMISSION_COMMIT_20261021.md`. Sem retry automático, sem ativação comercial, sem alteração de ACL/modelos, sem publicação. Não homologar W19.2/P0 até reconciliação autorizada e testes de modelo real/ambiente completo.


**Fechamento de evidências deste incremento:** `output/platform_w192_admission_commit_20261021` contém JUnit, stdout Python/JavaScript, Ruff, format e diff checks. Resultados finais: **121 Python aprovados, 102 JavaScript aprovados**, 7.957 warnings não auditados, sem falhas dirigidas. Recuperação explícita continua NÃO implementada e W19.2 NÃO homologada; os dois claims ativos pós-queda exigem protocolo seguro de reconciliação. Nenhum commit/publicação/flag comercial alterado.

## W19.2 — reconciliação explícita auditada de claims abandonados

Implementada somente no serviço experimental, sem rota web: recuperação exige confirmação expressa, IDs e hash da origem, ambos os locks OS livres, ledger/revogação e ACL válidos, auditoria bem-sucedida antes da mudança de posse. Testes com filho encerrado de forma controlada e com processo ainda ativo confirmaram recuperação ou recusa. A revisão no commit recusa fonte revogada. Chrome real validou a apresentação de situação incerta; Qwen3 Embedding 0.6B cacheado indexou um documento fictício após recuperação (1 vetor; original intacto). Regressão dirigida: 127 Python aprovados e 102 JS aprovados; regressão geral em partições em `output/platform_w192_full_regression_20261021`. Documentação: `docs/W192_EXPLICIT_RECOVERY_20261021.md`. Continua faltando atomicidade entre persistência de vetores, catálogo e ledger; W19.2 e P0 não homologadas. Sem commit, publicação ou ativação da configuração experimental.

### Evidências finais da continuidade W19.2
8/8 partições Python aprovadas: 4.280 testes aprovados, 3 ignorados, 0 falhas; excluídos slow/integration. JS: 102/102. Chrome real: 1 teste sintético aprovado. Qwen3 Embedding 0.6B real e offline: 1 vetor gravado após recuperação, original preservado e posse encerrada no armazenamento. Arquivos: output/platform_w192_full_regression_20261021/results.json, output/platform_w192_real_encoder_20261021/probe.json e docs/W192_EXPLICIT_RECOVERY_20261021.md.
W19.2 segue em validação: falta atomicidade de catálogo, ledger e vetores em quedas no meio do commit; testes slow/integration, integração autenticada via UI/API e CI remoto. Experimental desligado, sem commit/publicação.

### W19.2 — transação conjunta do índice e proveniência

Incorporado `replace_managed_document_atomic` em `core/vector_store.py`, invocado somente pelo caminho experimental `_atomic_managed_commit=True` de `ai/rag.py` quando `DocumentLibraryService` mantém claims de worker. Vetores e `managed_passages` agora compartilham commit SQLite ATTACH com journal DELETE; WAL recusa antes de alterar o ledger. Provas sintéticas: rollback em 3 pontos de exceção, encerramento de filhos controlados em 3 etapas e crash após commit vetorial mas antes do catálogo com recuperação explícita idempotente. Teste real com Qwen3 Embedding offline continuou aprovado. Detalhes em `docs/W192_VECTOR_LEDGER_ATOMIC_20261021.md`. **Persistência do catálogo é separada**, e a W19.2 permanece sem homologação e sem ativação comercial.


Atualização posterior: consultar [continuidade de 24/10/2026](CONTINUIDADE_WEB_20261024.md) para W19.3, tipagem T2 e a execução geral atual. Os registros anteriores acima são históricos e contêm execuções interrompidas, não aprovações atuais.
