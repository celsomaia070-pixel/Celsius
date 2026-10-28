# P0.W5 — reinício dos serviços web

O mesmo servidor voltava a responder `health=200` após parar/iniciar, mas o chat
retornava 409 porque seus executores permaneciam encerrados. Envio/reindexação
documental também tentava agendar no executor encerrado, após já alterar registros.

O início da aplicação agora reabre os executores internos, preservando instâncias,
conversas, jobs, propriedade e arquivos. Há serialização de início/encerramento;
reabertura aguarda a limpeza dos workers anteriores, fora do lock dos jobs.
Se houver job não terminal, o início é recusado. A indexação anterior pode terminar;
não foi criado cancelamento documental nem descarte de jobs pendentes.

Envio e reindexação conferem o estado da fila antes de alterar arquivos/registros,
sob o mesmo lock usado para encerrar a fila. Recusa posterior ao fechamento não
cria arquivo ou deixa registro indevidamente em Processando. As aprovações de
escrita, os contextos de conta e o funcionamento offline permanecem em vigor.

Uvicorn informa a recusa de startup por seu código próprio. A thread do servidor
trata somente esse SystemExit esperado, registra o diagnóstico e retorna início
malsucedido; outros códigos/erros não são convertidos em sucesso. A primeira rodada
produziu um aviso de exceção de thread nesse cenário esperado; a versão final não.

## Validação

- Reprodução HTTP anterior: primeira partida chat=202/completed; segunda partida
  health=200 e chat=409. Relatório em `before/restart.json`.
- Cinco testes novos: três ciclos HTTP com chat/documentos/históricos preservados;
  recusa durante execução de chat e isolamento de dono; recusa durante documento
  com ausência de arquivo órfão; reindexação fechada sem mutação; início real
  recusado até o worker documental anterior terminar.
- **172 regressões aprovadas**, sem avisos na rodada final. Abrange fila,
  cancelamento, contratos HTTP, eventos, permissões, fontes e invariantes offline.
- Chrome real com sessão autenticada e modelo local de embeddings: **13/13**.
  A mesma página reconectou eventos sem reload, preservou cookie, respondeu antes
  e depois do reinício e exibiu os dois PDFs. Ambos downloads conservaram hash.
  Sem erros JavaScript ou QApplication. Chat usou resposta rápida local, sem GGUF.
- Ruff/formatação aprovados. Nenhum default ou modelo foi alterado.

## Arquivos e repetição

Produção: `core/chat_service.py`, `core/documents.py`, `core/web_api/app.py`,
`core/web_api/server.py`. Regressões: `tests/test_web_service_restart.py`.
Relatório e hashes: [P0.W5_results.json](../output/platform_web_restart_20261020/P0.W5_results.json).

```powershell
.venv\Scripts\python.exe -m pytest tests/test_web_service_restart.py tests/test_chat_queue.py tests/test_chat_terminal_states.py tests/test_chat_service.py tests/test_documents.py tests/test_web_event_wiring.py tests/test_web_api.py tests/test_web_api_server.py tests/test_web_cookie_owner_scope.py tests/test_websocket_cancel_cleanup.py tests/test_document_listing_concurrency.py tests/test_resource_access.py tests/test_offline.py -q -m "not slow and not integration"
git apply --reverse --check output/platform_web_restart_20261020/P0.W5.patch
```

Reversão deve retirar somente P0.W5. O snapshot de documentos já inclui W4, e o
de app já inclui W3; não restaurar arquivos completos. Não migrar ou limpar dados.

## Limites e próximo incremento

Valida parada/início dentro do mesmo processo. Não certifica queda de energia,
reinício da máquina, encerramento forçado ou recuperação de inferência GGUF.
O alvo do catálogo preenchido abaixo de 500 ms e o cancelamento documental seguem
pendentes. A próxima correção trata a gravação síncrona do upload no laço HTTP,
com reprodução controlada e verificação do contexto da conta na thread.
